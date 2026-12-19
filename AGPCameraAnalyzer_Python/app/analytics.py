import json
import logging
import threading
import time
from collections import defaultdict, deque
from datetime import datetime
from typing import Optional

import cv2
import numpy as np

from app.yolo_inference import release_camera_tracker, track_frame




# from app.face import update_best_person, extract_person_crop
logger = logging.getLogger(__name__)


class AnalyticsEngine:

    def __init__(self, camera_config: dict, event_store=None):
        self.camera_config = dict(camera_config)
        self.camera_id = int(self.camera_config["CameraID"])
        self.event_store = event_store

        self.lock = threading.RLock()

        self.last_persons = []
        self.last_person_count = 0
        self.last_detection_time = None

        self.previous_line_positions = {}
        self.track_positions = defaultdict(lambda: deque(maxlen=150))
        self.line_crossing_cooldowns = {}
        # self.zone_presence = set()
     
       
        
        self.zone_dwell_tracking = {}
        self.zone_restricted_tracking = set()


        self.zone_count_alerts = {}

        self.last_track_seen = {}
        # self.event_cooldowns = {}

   
        logger.info( "Analytics engine initialized for CameraID=%s", self.camera_id)

    def update_config(self, new_config: dict):
        with self.lock:
            self.camera_config.update(new_config)
            logger.info(
                "Analytics configuration updated for CameraID=%s",
                self.camera_id
            )

    def _get_config(self, key: str, default=None):
        return self.camera_config.get(key, default)

    @staticmethod
    def _parse_json(value, default=None):
        if value is None:
            return default

        if isinstance(value, (dict, list)):
            return value

        if isinstance(value, str):
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                logger.warning("Invalid JSON analytics configuration")
                return default

        return default



    # MAIN FRAME PROCESSING
    def process_frame(self, frame: np.ndarray):
       
        if frame is None or frame.size == 0:
            return frame, {
                "CameraID": self.camera_id,
                "PersonCount": 0,
                "Persons": [],
                "ZonePersonCounts": [],
                "PrivatePersonIDs": [],
                "Skipped": False
            }

        with self.lock:

            if not self._get_config("IsEnabled", True):
                return frame, {
                    "CameraID": self.camera_id,
                    "PersonCount": 0,
                    "Persons": [],
                    "ZonePersonCounts": [],
                    "PrivatePersonIDs": [],
                    "Skipped": False
                }

            line_enabled = bool(
                self._get_config("EnableLineCrossing", False)
            )
            zones_enabled = bool(
                self._get_config("EnableRestrictedZone", False)
            )

            try:
                inference_started = time.perf_counter()

                # Draw configured lines/zones on the analytics frame.
                line_zone_frame = frame.copy()

                if line_enabled:
                    self._draw_line(line_zone_frame)

                if zones_enabled:
                    self._draw_zones(line_zone_frame)

                # line_zone_frame.copy()

                result = track_frame(self.camera_id, frame)
                boxes = result.boxes if result is not None else None

                persons = []
                analytics_persons = []
                zone_person_counts = []
                private_person_ids = set()

                # No detections: retain dwell/presence state through short
                # detector gaps. Expired tracks are removed after 30 seconds.
                if boxes is None or len(boxes) == 0:
                    self._cleanup_tracking_state(set())

                    self.last_persons = []
                    self.last_person_count = 0
                    self.last_detection_time = datetime.now()

                    return line_zone_frame, {
                        "CameraID": self.camera_id,
                        "PersonCount": 0,
                        "Persons": [],
                        "ZonePersonCounts": [],
                        "PrivatePersonIDs": [],
                        "Skipped": False
                    }

                xyxy = boxes.xyxy.cpu().numpy()
                confidences = boxes.conf.cpu().numpy()

                track_ids = None
                if boxes.id is not None:
                    track_ids = boxes.id.int().cpu().tolist()

                active_track_ids = set()

                # Collect all detections.
                for index, box in enumerate(xyxy):
                    x1, y1, x2, y2 = map(int, box)
                    confidence = float(confidences[index])

                    track_id = (
                        int(track_ids[index])
                        if track_ids is not None
                        else None
                    )

                    if track_id is not None:
                        active_track_ids.add(track_id)

                    center_x = int((x1 + x2) / 2)
                    center_y = int(y2)

                    persons.append({
                        "TrackID": track_id,
                        "X1": x1,
                        "Y1": y1,
                        "X2": x2,
                        "Y2": y2,
                        "Confidence": confidence,
                        "CenterX": center_x,
                        "CenterY": center_y
                    })

                # Calculate zone counts and identify private-zone tracks.
                if zones_enabled:
                    ( zone_person_counts, private_person_ids) = self._get_zone_person_counts(persons, line_zone_frame)


                # Keep only persons NOT inside private zones.
                analytics_persons = [person for person in persons if person["TrackID"] not in private_person_ids]
                
                if line_enabled:
                    self._check_lines_crossing(analytics_persons, line_zone_frame.copy())

                if zones_enabled:
                    self._check_zones_rules(analytics_persons, line_zone_frame.copy())


                self._draw_person_movement(analytics_persons, line_zone_frame, update_position=True)
                
                # Cleanup expired track state.
                self._cleanup_tracking_state(active_track_ids)

                person_count = len(analytics_persons)

                self.last_persons = list(analytics_persons)
                self.last_person_count = person_count
                self.last_detection_time = datetime.now()

                inference_ms = (time.perf_counter() - inference_started) * 1000
                
                # print(f"inference={inference_ms:.2f} ms | ")

                return line_zone_frame, {
                    "CameraID": self.camera_id,
                    "PersonCount": person_count,
                    "Persons": analytics_persons,
                    "ZonePersonCounts": zone_person_counts,
                    "PrivatePersonIDs": list(private_person_ids),
                    "Skipped": False
                }

            except Exception:
                logger.exception("Analytics processing failed for CameraID=%s", self.camera_id)

                return frame, {
                    "CameraID": self.camera_id,
                    "PersonCount": self.last_person_count,
                    "Persons": self.last_persons,
                    "ZonePersonCounts": [],
                    "PrivatePersonIDs": [],
                    "Skipped": False
                }



    # MULTIPLE LINE CONFIGURATION
    def _get_line_config(self):

        line_config = self._parse_json(
            self._get_config("LineConfig"),
            {}
        )

        if not isinstance(line_config, dict):
            return None

        lines = line_config.get("lines", [])
        if not isinstance(lines, list) or not lines:
            return None

        positive_direction = str(
            line_config.get("positive_direction", "REGION_1")
        ).upper()

        if positive_direction not in ("REGION_1", "REGION_2"):
            positive_direction = "REGION_1"

        valid_lines = []

        for index, line in enumerate(lines):
            if not isinstance(line, dict):
                continue

            try:
                x1 = float(line["x1"])
                y1 = float(line["y1"])
                x2 = float(line["x2"])
                y2 = float(line["y2"])
            except (KeyError, TypeError, ValueError, OverflowError):
                continue

            if not all(np.isfinite(v) for v in (x1, y1, x2, y2)):
                continue

            if np.hypot(x2 - x1, y2 - y1) < 1e-6:
                continue

            event_type = str(
                line.get("event_type", "Both")
            ).capitalize()

            if event_type not in ("Entry", "Exit", "Both"):
                event_type = "Both"

            entry_direction = str(
                line.get("entry_direction", "Side1ToSide2")
            )
            if entry_direction not in (
                "Side1ToSide2",
                "Side2ToSide1"
            ):
                entry_direction = "Side1ToSide2"

            exit_direction = str(
                line.get("exit_direction", "Side2ToSide1")
            )
            if exit_direction not in (
                "Side1ToSide2",
                "Side2ToSide1"
            ):
                exit_direction = "Side2ToSide1"

            valid_lines.append({
                "line_id": str(line.get("line_id", f"L{index + 1}")),
                "x1": x1,
                "y1": y1,
                "x2": x2,
                "y2": y2,
                "region_1": str(
                    line.get("region_1", "POSITIVE")
                ).upper(),
                "region_2": str(
                    line.get("region_2", "NEGATIVE")
                ).upper(),
                "event_type": event_type,
                "entry_direction": entry_direction,
                "exit_direction": exit_direction
            })

        if not valid_lines:
            return None

        return {
            "line_count": len(valid_lines),
            "positive_direction": positive_direction,
            "lines": valid_lines
        }

    def _draw_line(self, frame):

        line_config = self._get_line_config()
        if not line_config:
            return

        for line in line_config.get("lines", []):

            x1 = int(line["x1"])
            y1 = int(line["y1"])
            x2 = int(line["x2"])
            y2 = int(line["y2"])

            event_type = line.get("event_type", "Both")
            entry_direction = line.get(
                "entry_direction",
                "Side1ToSide2"
            )
            exit_direction = line.get(
                "exit_direction",
                "Side2ToSide1"
            )

            cv2.line(
                frame,
                (x1, y1),
                (x2, y2),
                (255, 0, 0),
                3,
                cv2.LINE_AA
            )

            mid_x = (x1 + x2) // 2
            mid_y = (y1 + y2) // 2

            dx = x2 - x1
            dy = y2 - y1
            length = np.hypot(dx, dy)

            if length < 1e-6:
                continue

            normal_x = -dy / length
            normal_y = dx / length
            arrow_length = 50

            def draw_direction(direction, color, offset=-5):
                if direction == "Side1ToSide2":
                    start = (
                        int(mid_x + normal_x * offset),
                        int(mid_y + normal_y * offset)
                    )
                    end = (
                        int(mid_x - normal_x * arrow_length),
                        int(mid_y - normal_y * arrow_length)
                    )
                else:
                    start = (
                        int(mid_x - normal_x * offset),
                        int(mid_y - normal_y * offset)
                    )
                    end = (
                        int(mid_x + normal_x * arrow_length),
                        int(mid_y + normal_y * arrow_length)
                    )

                cv2.arrowedLine(
                    frame,
                    start,
                    end,
                    color,
                    3,
                    cv2.LINE_AA,
                    tipLength=0.3
                )

            if event_type == "Entry":
                draw_direction(entry_direction, (0, 255, 0))
            elif event_type == "Exit":
                draw_direction(exit_direction, (0, 0, 255))
            else:
                draw_direction(exit_direction, (0, 0, 255))
                draw_direction(entry_direction, (0, 255, 0))

    def _check_lines_crossing(
            self,
            persons: list,
            frame: np.ndarray
        ):

        line_config = self._get_line_config()
        if not line_config:
            return

        lines = line_config.get("lines", [])
        if not lines or not persons:
            return

        epsilon = 4.0
        now = time.time()
        cooldown_seconds = 30

        for line in lines:

            line_id = line.get("line_id", "L1")

            x1 = float(line["x1"])
            y1 = float(line["y1"])
            x2 = float(line["x2"])
            y2 = float(line["y2"])

            line_dx = x2 - x1
            line_dy = y2 - y1
            line_length = np.hypot(line_dx, line_dy)

            if line_length < 1e-9:
                continue

            event_type = line.get("event_type", "Both")
            entry_direction = line.get("entry_direction", "Side1ToSide2")
            exit_direction = line.get("exit_direction", "Side2ToSide1")

            for person in persons:

                track_id = person.get("TrackID")

                if track_id is None:
                    continue

                current_x = float(person["CenterX"])
                current_y = float(person["CenterY"])

                current_side = (
                    line_dx * (current_y - y1)
                    - line_dy * (current_x - x1)
                ) / line_length

                if abs(current_side) <= epsilon:
                    continue

                position_key = (track_id, line_id)

                previous = self.previous_line_positions.get(position_key)

                self.previous_line_positions[position_key] = (
                    current_x,
                    current_y
                )

                if previous is None:
                    continue

                previous_x, previous_y = previous

                previous_side = (
                    line_dx * (previous_y - y1)
                    - line_dy * (previous_x - x1)
                ) / line_length

                if previous_side * current_side >= 0:
                    continue

                movement_dx = current_x - previous_x
                movement_dy = current_y - previous_y

                denominator = (
                    movement_dx * line_dy
                    - movement_dy * line_dx
                )

                if abs(denominator) < 1e-9:
                    continue

                offset_x = x1 - previous_x
                offset_y = y1 - previous_y

                t = (
                    offset_x * line_dy
                    - offset_y * line_dx
                ) / denominator

                u = (
                    offset_x * movement_dy
                    - offset_y * movement_dx
                ) / denominator

                if not (0 <= t <= 1 and 0 <= u <= 1):
                    continue

                if previous_side < 0 and current_side > 0:
                    crossing_direction = "Side2ToSide1"
                else:
                    crossing_direction = "Side1ToSide2"

                detected_event = None

                if event_type == "Entry":

                    if crossing_direction == entry_direction:
                        detected_event = 0

                elif event_type == "Exit":

                    if crossing_direction == exit_direction:
                        detected_event = 1

                elif event_type == "Both":

                    if crossing_direction == entry_direction:
                        detected_event = 0

                    elif crossing_direction == exit_direction:
                        detected_event = 1

                if detected_event is None:
                    continue

                # 30-second cooldown for the same person and line.
                # Entry and exit share the same cooldown.
                cooldown_key = (track_id, line_id, detected_event)

                last_event_time = self.line_crossing_cooldowns.get(
                    cooldown_key
                )

                if (
                    last_event_time is not None
                    and now - last_event_time < cooldown_seconds
                ):
                    continue

                # Draw only the triggering person.
                frame_copy = frame.copy()

                self._draw_person_movement(
                    [person],
                    frame_copy,
                    update_position=False
                )


                event_created = self._create_event(
                    event_type=detected_event,
                    event_on=line_id,
                    event_priority=3, # enrty/exit low
                    persons=[person],
                    frame=frame_copy
                )


                # Start cooldown only when event creation succeeds.
                if event_created:
                    self.line_crossing_cooldowns[cooldown_key] = now

    
    # MULTIPLE ZONE CONFIGURATION
    def _get_zone_polygons(self):

        zone_config = self._parse_json(
            self._get_config("RestrictedZoneConfig"),
            {}
        )

        if not isinstance(zone_config, dict):
            return []

        zones = zone_config.get("zones", [])
        if not isinstance(zones, list):
            return []

        valid_zones = []

        for index, zone in enumerate(zones):

            if not isinstance(zone, dict):
                continue

            if not zone.get("enabled", True):
                continue

            points = zone.get("points", [])
            if not isinstance(points, list) or len(points) < 3:
                continue

            polygon_points = []

            try:
                for point in points:

                    if isinstance(point, dict):
                        x = point.get("x")
                        y = point.get("y")
                    elif isinstance(point, (list, tuple)) and len(point) >= 2:
                        x, y = point[0], point[1]
                    else:
                        polygon_points = []
                        break

                    if x is None or y is None:
                        polygon_points = []
                        break

                    x = float(x)
                    y = float(y)

                    if not np.isfinite(x) or not np.isfinite(y):
                        polygon_points = []
                        break

                    polygon_points.append([int(x), int(y)])

                if len(polygon_points) < 3:
                    continue

                polygon = np.array(
                    polygon_points,
                    dtype=np.int32
                ).reshape((-1, 1, 2))

                alert_rules = zone.get("alert_rules", [])
                if not isinstance(alert_rules, list):
                    alert_rules = []

                valid_zones.append({
                    "zone_id": str(
                        zone.get("zone_id", f"Z{index + 1}")
                    ),
                    "zone_name": zone.get(
                        "zone_name",
                        f"Zone {index + 1}"
                    ),
                    "enabled": bool(zone.get("enabled", True)),
                    "zone_type": str(
                        zone.get("zone_type", "alert")
                    ).lower(),
                    "alert_enabled": bool(
                        zone.get("alert_enabled", False)
                    ),
                    "alert_rules": alert_rules,
                    "closed": bool(zone.get("closed", True)),
                    "polygon": polygon
                })

            except (ValueError, TypeError, OverflowError):
                logger.warning(
                    "Invalid polygon configuration for CameraID=%s zone=%s",
                    self.camera_id,
                    zone.get("zone_id", index + 1)
                )
                continue

        return valid_zones

    def _draw_zones(self, frame):

        zones = self._get_zone_polygons()
        if not zones:
            return

        # Draw translucent alert-zone fills.
        alert_overlay = frame.copy()

        for zone in zones:
            if zone["zone_type"] == "alert":
                cv2.fillPoly(
                    alert_overlay,
                    [zone["polygon"]],
                    (0, 0, 255)
                )

        cv2.addWeighted(
            alert_overlay,
            0.20,
            frame,
            0.80,
            0,
            frame
        )

        # Private zones are fully black and take precedence on overlap.
        for zone in zones:
            if zone["zone_type"] == "private":
                cv2.fillPoly(
                    frame,
                    [zone["polygon"]],
                    (0, 0, 0)
                )

        # Draw boundaries and zone labels.
        for index, zone in enumerate(zones):

            polygon = zone["polygon"]
            zone_type = zone["zone_type"]

            boundary_color = (
                (0, 0, 0)
                if zone_type == "private"
                else (0, 0, 255)
            )

            cv2.polylines(
                frame,
                [polygon],
                True,
                boundary_color,
                3
            )

            zone_id = str(zone.get("zone_id", f"Z{index + 1}"))

            moments = cv2.moments(polygon)

            if moments["m00"] != 0:
                label_x = int(moments["m10"] / moments["m00"])
                label_y = int(moments["m01"] / moments["m00"])
            else:
                label_x = int(polygon[0][0][0])
                label_y = int(polygon[0][0][1])

            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.7
            thickness = 2
            padding = 6

            (text_width, text_height), _ = cv2.getTextSize(
                zone_id,
                font,
                font_scale,
                thickness
            )

            cv2.rectangle(
                frame,
                (
                    label_x - text_width // 2 - padding,
                    label_y - text_height // 2 - padding
                ),
                (
                    label_x + text_width // 2 + padding,
                    label_y + text_height // 2 + padding
                ),
                (0, 0, 0),
                -1
            )

            cv2.putText(
                frame,
                zone_id,
                (
                    label_x - text_width // 2,
                    label_y + text_height // 2
                ),
                font,
                font_scale,
                (255, 255, 255),
                thickness,
                cv2.LINE_AA
            )



    def _check_zones_rules(self, persons: list, frame: np.ndarray):

        zones = self._get_zone_polygons()

        if not zones:
            return

        now = time.time()
        current_time = datetime.now().time()


        for zone in zones:

            if not zone.get("enabled", True):
                continue

            if zone.get("zone_type", "").lower() != "alert":
                continue

            if not zone.get("alert_enabled", False):
                continue

            polygon = zone["polygon"]
            zone_id = zone["zone_id"]

            alert_rules = zone.get("alert_rules", [])

            if not isinstance(alert_rules, list):
                continue

            # Find persons inside zone
            zone_persons = []

            for person in persons:

                track_id = person.get("TrackID")

                if track_id is None:
                    continue

                is_inside = cv2.pointPolygonTest(
                    polygon,
                    (
                        float(person["CenterX"]),
                        float(person["CenterY"])
                    ),
                    False
                ) >= 0

                if is_inside:
                    zone_persons.append(person)
                    zone_key = (track_id, zone_id)
                    # current_zone_presence.add(zone_key)

            # Process alert rules
            for rule_index, rule in enumerate(alert_rules):

                if not isinstance(rule, dict):
                    continue

                rule_type = str(rule.get("type", "")).lower()

               
                if rule_type == "restricted_hours":

                    start_str = rule.get("start")
                    end_str = rule.get("end")

                    if not start_str or not end_str:
                        continue

                    try:
                        start_time = datetime.strptime(
                            start_str, "%H:%M"
                        ).time()

                        end_time = datetime.strptime(
                            end_str, "%H:%M"
                        ).time()

                        priority = int(rule.get("priority", 1))

                    except (ValueError, TypeError, OverflowError):
                        continue

                    # Check restricted time
                    if start_time <= end_time:
                        is_restricted = (
                            start_time <= current_time <= end_time
                        )
                    else:
                        is_restricted = (
                            current_time >= start_time
                            or current_time <= end_time
                        )

                    if not is_restricted:
                        continue

                    for person in zone_persons:

                        track_id = person["TrackID"]
                        key = (track_id, zone_id, rule_index)

                        # current_restricted_keys.add(key)

                        # Already triggered during this zone entry
                        if key in self.zone_restricted_tracking:
                            continue

                        frame_copy = frame.copy()

                        self._draw_person_movement(
                            [person],
                            frame_copy,
                            update_position=False
                        )

                        event_created = self._create_event(
                            event_type=4,
                            event_on=zone_id,
                            event_priority=priority,
                            persons=[person],
                            frame=frame_copy
                        )

                        if event_created:
                            self.zone_restricted_tracking.add(key)

              
                elif rule_type == "dwell_time":

                    try:
                        minutes = max(
                            0.0,
                            float(rule.get("minutes", 1))
                        )

                        priority = int(rule.get("priority", 1))

                    except (TypeError, ValueError, OverflowError):
                        continue

                    required_seconds = minutes * 60.0

                    for person in zone_persons:

                        track_id = person["TrackID"]

                        key = (track_id, zone_id, rule_index)

                        # current_dwell_keys.add(key)

                        dwell_state = self.zone_dwell_tracking.get(key)

                        if dwell_state is None:

                            dwell_state = {
                                "start_time": now,
                                "alert_sent": False
                            }

                            self.zone_dwell_tracking[key] = dwell_state

                        if dwell_state["alert_sent"]:
                            continue

                        elapsed = now - dwell_state["start_time"]

                        if elapsed >= required_seconds:

                            frame_copy = frame.copy()

                            self._draw_person_movement(
                                [person],
                                frame_copy,
                                update_position=False
                            )

                            event_created = self._create_event(
                                event_type=3,
                                event_on=zone_id,
                                event_priority=priority,
                                persons=[person],
                                frame=frame_copy
                            )

                            if event_created:
                                dwell_state["alert_sent"] = True

        


    def _get_zone_person_counts(
        self,
        persons,
        frame=None
    ):

        zones = self._get_zone_polygons()

        zone_counts = []
        private_person_ids = set()

        now = time.time()
        cooldown_seconds = 60


        # 1. FIND PERSONS INSIDE PRIVATE ZONES
        for zone in zones:

            if str(zone.get("zone_type", "")).lower() != "private":
                continue

            polygon = zone["polygon"]

            for person in persons:

                track_id = person.get("TrackID")

                if track_id is None:
                    continue

                is_inside = cv2.pointPolygonTest(
                    polygon,
                    (
                        float(person["CenterX"]),
                        float(person["CenterY"])
                    ),
                    False
                ) >= 0

                if is_inside:
                    private_person_ids.add(track_id)


        # 2. COUNT PERSONS INSIDE ALERT ZONES
        for zone in zones:

            if str(zone.get("zone_type", "")).lower() != "alert":
                continue

            if not zone.get("alert_enabled", False):
                continue

            zone_id = zone["zone_id"]
            polygon = zone["polygon"]

            zone_persons = []

            for person in persons:

                track_id = person.get("TrackID")

                if track_id is not None and track_id in private_person_ids:
                    continue

                is_inside = cv2.pointPolygonTest(
                    polygon,
                    (
                        float(person["CenterX"]),
                        float(person["CenterY"])
                    ),
                    False
                ) >= 0

                if is_inside:
                    zone_persons.append(person)

            count = len(zone_persons)


            # 3. GET PERSON COUNT RULE
            limit = 0
            priority = 1

            alert_rules = zone.get("alert_rules", [])

            if not isinstance(alert_rules, list):
                alert_rules = []

            for rule in alert_rules:

                if not isinstance(rule, dict):
                    continue

                if str(rule.get("type", "")).lower() != "person_count":
                    continue

                try:
                    limit = int(rule.get("limit", 0))
                    priority = int(rule.get("priority", 1))

                except (TypeError, ValueError, OverflowError):
                    continue

                break

            zone_counts.append({
                "ZoneID": zone_id,
                "ZoneName": zone["zone_name"],
                "PersonCount": count,
                "Persons": zone_persons,
                "Limit": limit,
                "Priority": priority
            })


            # 4. PERSON COUNT EVENT
            # Generate only when count exceeds the configured limit.
            if limit <= 0 or count <= limit:
                continue


            count_key = (zone_id, count)

            last_event_time = self.zone_count_alerts.get(
                count_key
            )

            # Same count within 1 minute: no event.
            if (
                last_event_time is not None
                and now - last_event_time < cooldown_seconds
            ):
                continue

            if frame is None or not zone_persons:
                continue

            frame_copy = frame.copy()

            self._draw_person_movement(
                zone_persons,
                frame_copy,
                update_position=False
            )

            event_created = self._create_event(
                event_type=2,
                event_on=zone_id,
                event_priority=priority,
                persons=zone_persons,
                frame=frame_copy
            )

            if event_created:
                self.zone_count_alerts[count_key] = now

        return zone_counts, private_person_ids
    
    
    def _draw_person_movement(
            self,
            persons: list,
            frame: np.ndarray,
            update_position: bool = True
        ):

        for index, person in enumerate(persons, start=1):

            track_id = person.get("TrackID")

            if track_id is None:
                continue

            x1 = int(person["X1"])
            y1 = int(person["Y1"])
            x2 = int(person["X2"])
            y2 = int(person["Y2"])

            center_x = int(person["CenterX"])
            center_y = int(person["CenterY"])

            # Draw person bounding box.
            # Face center (estimated from person bounding box)
            face_center_x = int((x1 + x2) / 2)
            face_center_y = int(y1 + (y2 - y1) * 0.15)

            # Fixed face square
            box_size = 80

            draw_x1 = face_center_x - box_size // 2
            draw_x2 = face_center_x + box_size // 2
            draw_y1 = face_center_y - box_size // 2
            draw_y2 = face_center_y + box_size // 2

            cv2.rectangle(
                frame,
                (draw_x1, draw_y1),
                (draw_x2, draw_y2),
                (0, 255, 0),
                2
            )
  
            


            # box_width = x2 - x1
            # box_height = y2 - y1

            # new_width = int(box_width * 0.30)
            # new_height = int(box_height * 0.30)

            # draw_x1 = center_x - (new_width // 2)
            # draw_x2 = center_x + (new_width // 2)
            # draw_y1 = y1
            # draw_y2 = y1 + new_height

            # cv2.rectangle(
            #     frame,
            #     (draw_x1, draw_y1),
            #     (draw_x2, draw_y2),
            #     (0, 255, 0),
            #     2
            # )


           
            # Person sequence label.
            label = str(index)
            label_x = draw_x1 - 25
            label_y = draw_y2 + 15
            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.6
            thickness = 2

            (text_width, text_height), baseline = cv2.getTextSize(
                label, font, font_scale, thickness
            )


            cv2.rectangle(
                frame,
                (label_x, label_y - text_height - 5),
                (label_x + text_width + 10, label_y + baseline),
                (0, 0, 0),
                -1
            )


            cv2.putText(
                frame,
                label,
                (label_x + 5, label_y),
                font,
                font_scale,
                (255, 255, 255),
                thickness,
                cv2.LINE_AA
            )

            # Draw movement trail.
            points = self.track_positions[track_id]
            current_point = (center_x, center_y)

            if update_position:
                points.append(current_point)

            points_list = list(points)

            for index in range(1, len(points_list)):
                cv2.line(
                    frame,
                    points_list[index - 1],
                    points_list[index],
                    (255, 0, 255),
                    2
                )

            for point in points_list:
                cv2.circle(
                    frame,
                    point,
                    3,
                    (0, 255, 255),
                    -1
                )

            cv2.circle(
                frame,
                current_point,
                7,
                (0, 255, 0),
                -1
            )



   
    # EVENT CREATION
    # Events are queued only. No event object is returned.
    def _create_event(
        self,
        event_type: Optional[int],
        event_on: Optional[str],
        event_priority: Optional[int],
        persons: Optional[list],
        frame
    ):

        if self.event_store is None:
            return False

        event = {
            "CameraID": self.camera_id,
            "CompanyID": int(
                self._get_config("CompanyID", 0) or 0
            ),
            "SiteID": int(
                self._get_config("SiteID", 0) or 0
            ),
            "FaceRecognition": bool(
                self._get_config("EnableFaceRecognition", False)
            ),
            "EventType": event_type,
            "EventOn": event_on,
            "EventPriority": event_priority,
            "Persons": persons,
            "Frame": frame
        }

        try:
            self.event_store.add_event(event)
            return True

        except Exception:
            logger.exception("Could not queue event for CameraID=%s", self.camera_id)
            return False



    
    # TRACK CLEANUP
    def _cleanup_tracking_state(self, active_track_ids: set):

        now = time.time()

        # Update last-seen timestamp for detected tracks.
        for track_id in active_track_ids:
            self.last_track_seen[track_id] = now

        # Remove tracks missing for more than 30 seconds.
        expired_track_ids = {
            track_id
            for track_id, last_seen in self.last_track_seen.items()
            if now - last_seen > 30
        }

        for track_id in expired_track_ids:
            self.last_track_seen.pop(track_id, None)
            self.track_positions.pop(track_id, None)

        # Remove expired track line positions.
        self.previous_line_positions = {
            key: value
            for key, value in self.previous_line_positions.items()
            if key[0] not in expired_track_ids
        }

        # Remove expired zone presence.
        # self.zone_presence = {
        #     item
        #     for item in self.zone_presence
        #     if item[0] not in expired_track_ids
        # }

        # Remove expired dwell states.
        self.zone_dwell_tracking = {
            key: value
            for key, value in self.zone_dwell_tracking.items()
            if key[0] not in expired_track_ids
        }

        # Remove expired event cooldowns.
        # self.event_cooldowns = {
        #     key: timestamp
        #     for key, timestamp in self.event_cooldowns.items()
        #     if key[0] is None or key[0] not in expired_track_ids
        # }

        # Remove person-count cooldowns after 60 seconds.
        self.zone_count_alerts = {
            key: timestamp
            for key, timestamp in self.zone_count_alerts.items()
            if now - timestamp < 60
        }

        # Keep line cooldowns until their tracks actually expire.
        self.line_crossing_cooldowns = {
            key: timestamp
            for key, timestamp in self.line_crossing_cooldowns.items()
            if key[0] not in expired_track_ids
        }

        self.zone_restricted_tracking = {
            key
            for key in self.zone_restricted_tracking
            if key[0] not in expired_track_ids
        }

        # Clean restricted-zone presence state
        # self.zone_presence = {
        #     key
        #     for key in self.zone_presence
        #     if key[0] not in expired_track_ids
        # }

        # Clean dwell tracking state
        self.zone_dwell_tracking = {
            key: value
            for key, value in self.zone_dwell_tracking.items()
            if key[0] not in expired_track_ids
        }

        return expired_track_ids

    
    # SHUTDOWN
    def close(self):

        with self.lock:

            release_camera_tracker(self.camera_id)

            self.previous_line_positions.clear()
            self.track_positions.clear()
            self.line_crossing_cooldowns.clear()

            # self.zone_presence.clear()
            self.zone_dwell_tracking.clear()
            self.zone_count_alerts.clear()

            # self.event_cooldowns.clear()
            self.last_track_seen.clear()

            self.last_persons.clear()
            self.last_person_count = 0
            self.last_detection_time = None

            logger.info(
                "Analytics engine closed for CameraID=%s",
                self.camera_id
            )