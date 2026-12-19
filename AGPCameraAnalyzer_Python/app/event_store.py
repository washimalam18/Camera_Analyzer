import asyncio
from typing import Optional
import os
import logging
from pathlib import Path
import queue
import threading
import time
import cv2
from datetime import datetime
import numpy as np
from app.face import compare_face
from helpers.db_helper import get_db_connection
from config.config import (
    SNAPSHOT_ENTRY_DIR,
    SNAPSHOT_EXIT_DIR,
    SNAPSHOT_RESTRICTED_DIR,
    DB_ENCRYPTED_CONNECTION_STRING,
)



logger = logging.getLogger(__name__)


class EventStore:

    def __init__(self):
        self.event_queue = queue.Queue(maxsize=10000)
        self.stop_event = threading.Event()
        self.worker_thread = None

    # START BACKGROUND DATABASE WORKER
    def start(self):
        if self.worker_thread and self.worker_thread.is_alive():
            return

        self.stop_event.clear()

        self.worker_thread = threading.Thread(
            target=self._process_events,
            daemon=True,
            name="EventDatabaseWorker"
        )

        self.worker_thread.start()
        logger.info("Event database worker started")

    # ADD EVENT TO QUEUE
    def add_event(self, event):
        try:
            self.event_queue.put_nowait(event)
            return True
        except queue.Full:
            logger.error("Event queue full. Event could not be queued.")
            return False


    
    # SAVE EVENT TO SQL SERVER
    def _save_event(self, event):
        
        conn = None

        try:
            # 1. Save snapshot first
            snapshot_path = self._save_snapshot(
                frame=event["Frame"],
                event_type=event["EventType"]
            )

            # 2. Add snapshot path to event
            event["SnapshotPath"] = snapshot_path

            # 3. Save event to SQL Server
            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                EXEC Camera_SaveEvent
                    @CameraID=?,
                    @EventType=?,
                    @SnapshotPath=?,
                    @CompanyID=?,
                    @SiteID=?,
                    @EventPriority=?
                """,
                (
                    event.get("CameraID", 0),
                    event.get("EventType", 0),
                    event.get("SnapshotPath", ""),
                    event.get("CompanyID", 0),
                    event.get("SiteID", 0),
                    event.get("EventPriority", 0)
                )
            )

            result = cursor.fetchone()
            event_id = result[0] if result else None

            conn.commit()

            return event_id

        except Exception as ex:

            if conn:
                conn.rollback()

            logger.exception(
                "Failed to save event. ErrorType=%s Error=%s",
                type(ex).__name__,
                str(ex)
            )

            return None

        finally:
            if conn:
                conn.close()

    # SNAPSHOT
    def _save_snapshot(
        self,
        frame: np.ndarray,
        event_type: int,
    ) -> Optional[str]:

        try:
            if event_type == 0:
                directory = SNAPSHOT_ENTRY_DIR

            elif event_type == 1:
                directory = SNAPSHOT_EXIT_DIR

            else:
                directory = SNAPSHOT_RESTRICTED_DIR

            directory_path = Path(directory)

            directory_path.mkdir(parents=True, exist_ok=True)

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            filename = (f"{timestamp}.jpg")

            full_path = directory_path / filename

            success = cv2.imwrite(
                str(full_path),
                frame,
                [cv2.IMWRITE_JPEG_QUALITY, 90]
            )

            if success:
                relative_path = os.path.relpath(full_path, directory_path.parents[0].parent).replace("\\", "/")
                return relative_path.replace("\\", "/")

            logger.warning("Snapshot could not be saved: %s", full_path)
            return None
        except Exception:
            logger.exception("Snapshot saving failed")
            return None
       


    # BACKGROUND EVENT PROCESSOR
    def _process_events(self):
        while not self.stop_event.is_set():
            try:
                event = self.event_queue.get(timeout=1)
            except queue.Empty:
                continue
            saved = False
            retry_delay = 2
            try:
                while not self.stop_event.is_set():
                    try:
                        creatd_event_id = self._save_event(event)
                        if creatd_event_id is not None and event.get("FaceRecognition", False):
                            self._recognition_face(creatd_event_id, event)
                        saved = True
                        break
                    except Exception as ex:
                        print(ex)
                        logger.warning("Retrying event save in %s seconds", retry_delay)
                        self.stop_event.wait(retry_delay)
                        retry_delay = min(retry_delay * 2, 60)
            finally:
                if saved:
                    self.event_queue.task_done()
                else:
                    try:
                        self.event_queue.put_nowait(event)
                    except queue.Full:
                        logger.critical("Unable to requeue event during shutdown")

                    self.event_queue.task_done()


    def _recognition_face(self, created_event_id, event):
        try:
            persons = event.get("Persons", [])
            frame = event.get("Frame")
            compantID = event.get("CompanyID", 0)
            siteID = event.get("SiteID", 0)

            face_ids = []
            face_types = []

            for person in persons:
                track_id = person.get("TrackID")

                if track_id is None:
                    continue

                person_crop = self._extract_person_crop(frame, person)

                if person_crop is None:
                    continue

                
                result = compare_face(person_crop, None, DB_ENCRYPTED_CONNECTION_STRING, compantID, siteID, "cameraAnalyzer", 0, 0, Liveness = False)

                face_id = result.get("id", 0)
                face_type = result.get("type", 0)

                face_ids.append(int(face_id))
                face_types.append(int(face_type))



            if face_ids :
                self._save_event_face_ids(created_event_id, face_ids, face_types)
            

        except Exception:
            logger.exception("Face recognition failed")


    def _save_event_face_ids(self, created_event_id, face_ids, face_types):
        conn = None

        try:
            conn = get_db_connection()
            cursor = conn.cursor()

            cursor.execute(
                """
                EXEC Camera_SaveEventFaceID
                    @CameraEventID = ?,
                    @FaceID = ?,
                    @FaceType = ?
                """,
                (
                    created_event_id,
                    ",".join(map(str, face_ids)),
                    ",".join(map(str, face_types)),
                )
            )

            conn.commit()

        finally:
            if conn:
                conn.close()

    def _extract_person_crop(self, frame, person):
        h, w = frame.shape[:2]

        x1 = max(0, int(person["X1"]))
        y1 = max(0, int(person["Y1"]))
        x2 = min(w, int(person["X2"]))
        y2 = min(h, int(person["Y2"]))

        if x2 <= x1 or y2 <= y1:
            return None

        return frame[y1:y2, x1:x2].copy()

    # STOP EVENT PROCESSOR
    def stop(self):
        logger.info("Stopping event database worker")

        self.stop_event.set()

        if self.worker_thread:
            self.worker_thread.join(timeout=10)

        logger.info("Event database worker stopped")
