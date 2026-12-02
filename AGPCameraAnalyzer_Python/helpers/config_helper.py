import json
import logging

logger = logging.getLogger(__name__)



# NORMALIZE JSON CONFIGURATION
def normalize_json(value):
    if value is None:
        return None

    if isinstance(value, str):
        try:
            return json.loads(value)
        except (json.JSONDecodeError, TypeError):
            return value

    return value

# NORMALIZE CAMERA CONFIGURATION
def normalize_camera_config(camera):

    config = dict(camera)

    # JSON configuration
    config["LineConfig"] = normalize_json(config.get("LineConfig"))

    config["RestrictedZoneConfig"] = normalize_json(config.get("RestrictedZoneConfig"))

    # Boolean fields
    boolean_fields = ["IsEnabled", "EnablePersonDetection", "EnableLineCrossing","EnableRestrictedZone"]

    for field in boolean_fields:
        config[field] = bool(config.get(field, False))


    # Camera identifiers
    config["CameraID"] = int(config["CameraID"])

    return config

# COMPARE TWO CAMERA CONFIGURATIONS
def compare_camera_config(old_camera, new_camera):

    old_camera = normalize_camera_config(old_camera)

    new_camera = normalize_camera_config(new_camera)

    # Changes requiring camera restart
    source_fields = ["CameraURL"]

    # Changes that do not require stream restart
    analytics_fields = ["EnableFaceRecognition",
        "EnableLineCrossing",
        "EnableRestrictedZone",
        "EnableRestrictedZone",
        "LineConfig",
        "RestrictedZoneConfig"
    ]

    # Camera information changes
    metadata_fields = [
        "CameraName",
        "CompanyID",
        "SiteID",
        "LocationName"
    ]

    source_changed = any(
        old_camera.get(field) != new_camera.get(field)
        for field in source_fields
    )

    analytics_changed = any(
        old_camera.get(field) != new_camera.get(field)
        for field in analytics_fields
    )

    metadata_changed = any(
        old_camera.get(field) != new_camera.get(field)
        for field in metadata_fields
    )


    if source_changed:
        return "RESTART"

    if analytics_changed or metadata_changed:
        return "UPDATE"

    return "NO_CHANGE"

# GET CAMERA CONFIGURATION CHANGES
def get_camera_changes(current_cameras, database_cameras):

    # Currently running cameras
    current_map = {
        int(camera_id): camera
        for camera_id, camera in current_cameras.items()
    }

    # Latest cameras from SQL Server
    database_map = {
        int(camera["CameraID"]): normalize_camera_config(camera)
        for camera in database_cameras
    }

    changes = {
        "START": [],
        "STOP": [],
        "RESTART": [],
        "UPDATE": [],
        "NO_CHANGE": []
    }



    # CHECK NEW / UPDATED / DISABLED CAMERAS
    for camera_id, new_camera in database_map.items():

        # Camera disabled
        if not new_camera["IsEnabled"]:
            if camera_id in current_map:
                changes["STOP"].append(camera_id)

            continue

        # New camera
        if camera_id not in current_map:
            changes["START"].append(new_camera)
            continue

        old_camera = current_map[camera_id]

        status = compare_camera_config(old_camera,new_camera)

        if status == "RESTART":
            changes["RESTART"].append(new_camera)
        elif status == "UPDATE":
            changes["UPDATE"].append(new_camera)
        else:
            changes["NO_CHANGE"].append(camera_id)




    # CHECK DELETED CAMERAS
    for camera_id in current_map:
        if camera_id not in database_map:
            changes["STOP"].append(camera_id)


    # LOG RESULTS
    logger.info(
        "Camera synchronization completed | "
        "START=%s | STOP=%s | RESTART=%s | UPDATE=%s | NO_CHANGE=%s",
        len(changes["START"]),
        len(changes["STOP"]),
        len(changes["RESTART"]),
        len(changes["UPDATE"]),
        len(changes["NO_CHANGE"])
    )

    return changes
