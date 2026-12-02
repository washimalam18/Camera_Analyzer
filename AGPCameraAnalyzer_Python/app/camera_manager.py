import logging
import threading
from typing import Optional

from app.camera import CameraWorker

from helpers.db_helper import get_all_cameras
from helpers.config_helper import (
    normalize_camera_config,
    compare_camera_config,
)

logger = logging.getLogger(__name__)


class CameraManager:
    

    def __init__(self, event_store=None):
        self.event_store = event_store

        # Active workers:
        self.camera_workers = {}

        # Last successfully synchronized DB configurations.
        self.camera_configs = {}

        self.lock = threading.RLock()

        self.stop_event = threading.Event()
        self.sync_thread = None

        self.is_running = False

        logger.info("CameraManager initialized")


    # START MANAGER
    def start(self):

        if self.is_running:
            logger.warning("CameraManager is already running")
            return

        logger.info("Starting CameraManager")

        self.stop_event.clear()

        # Perform initial synchronization immediately.
        self.sync_cameras()

        # Start background synchronization.
        self.sync_thread = threading.Thread(
            target=self._sync_loop,
            daemon=True,
            name="CameraSyncWorker"
        )

        self.sync_thread.start()
        self.is_running = True
        logger.info("CameraManager started. Sync interval=%s seconds", 60)


    
    # DATABASE SYNCHRONIZATION LOOP
    def _sync_loop(self):

        while not self.stop_event.is_set():

            try:
                self.stop_event.wait(60)
                if self.stop_event.is_set():
                    break

                self.sync_cameras()

            except Exception:
                logger.exception("Unexpected error in camera synchronization loop")

    
    # SYNCHRONIZE CAMERAS
    def sync_cameras(self):
        # logger.info("Synchronizing cameras from SQL Server")

        try:
            database_cameras = get_all_cameras()

            if database_cameras is None:
                logger.warning("Camera query returned None. Keeping existing workers.")
                return

            normalized_cameras = []

            for camera in database_cameras:
                try:
                    normalized = normalize_camera_config(camera)
                    normalized_cameras.append(normalized)
                except Exception:
                    logger.exception("Invalid camera configuration received: %s", camera)


            database_map = {}
            for camera in normalized_cameras:
                camera_id = int(camera["CameraID"])
                if camera_id in database_map:
                    logger.error("Duplicate CameraID=%s returned from database", camera_id)
                    continue

                database_map[camera_id] = camera

        except Exception:
            logger.exception("Unable to synchronize cameras. " "Existing workers will continue running.")
            return

        with self.lock:
            current_ids = set(self.camera_configs.keys())
            database_ids = set(database_map.keys())


            # 1. STOP DELETED CAMERAS
            deleted_ids = current_ids - database_ids
            for camera_id in deleted_ids:
                logger.info("Camera deleted from database: CameraID=%s",camera_id)
                self._stop_camera_locked(camera_id)
                self.camera_configs.pop(camera_id, None)



            # 2. PROCESS DATABASE CAMERAS
            for camera_id, new_config in database_map.items():

                try:

                    is_enabled = bool(new_config.get("IsEnabled", True))

                    old_config = self.camera_configs.get(camera_id)


                    # DISABLED CAMERA
                    if not is_enabled:
                        if camera_id in self.camera_workers:
                            logger.info("Stopping disabled camera: CameraID=%s", camera_id)
                            self._stop_camera_locked(camera_id)

                        self.camera_configs[camera_id] = dict(new_config)
                        continue

                    
                    # NEW CAMERA
                    if old_config is None:
                        logger.info("New camera detected: CameraID=%s", camera_id)

                        if self._start_camera_locked(new_config):
                            self.camera_configs[camera_id] = dict(new_config)
                        continue

                    old_enabled = bool( old_config.get("IsEnabled", True))


                    # RE-ENABLED CAMERA
                    if not old_enabled:
                        logger.info("Camera enabled: CameraID=%s", camera_id)

                        if self._start_camera_locked(new_config):
                            self.camera_configs[camera_id] = dict(new_config)
                        continue

                    
                    # COMPARE CONFIGURATION
                    change_type = compare_camera_config(old_config, new_config)


                    # RESTART CAMERA
                    if change_type == "RESTART":
                        logger.info("Camera source settings changed. " "Restarting CameraID=%s", camera_id)

                        self._stop_camera_locked(camera_id)

                        if self._start_camera_locked(new_config):
                            self.camera_configs[camera_id] = dict(new_config)

                    # UPDATE ANALYTICS CONFIGURATION
                    elif change_type == "UPDATE":
                        worker = self.camera_workers.get(camera_id)
                        if worker is not None:
                            worker.update_config(new_config)
                            logger.info("Camera analytics configuration updated: ""CameraID=%s", camera_id)
                        else:
                            self._start_camera_locked(new_config)

                        self.camera_configs[camera_id] = dict(new_config)

                    # NO CHANGE
                    else:
                        logger.debug("No camera configuration changes: CameraID=%s", camera_id)

                except Exception:
                    logger.exception("Failed to synchronize CameraID=%s", camera_id)

            # logger.info( "Camera synchronization completed. " "Configured=%s Running=%s", len(self.camera_configs), len(self.camera_workers))



    # START INDIVIDUAL CAMERA
    def _start_camera_locked(self, camera_config: dict) -> bool:

        camera_id = int(camera_config["CameraID"])

        if camera_id in self.camera_workers:
            logger.warning("Camera already exists: CameraID=%s", camera_id)
            return True

        worker = None

        try:
            worker = CameraWorker(camera_config=camera_config, event_store=self.event_store)
            worker.start()

            self.camera_workers[camera_id] = worker

            logger.info("Camera worker created: CameraID=%s", camera_id)
            return True

        except Exception:
            logger.exception("Failed to start camera: CameraID=%s",camera_id)

            if worker is not None:

                try:
                    worker.stop()
                except Exception:
                    logger.exception("Failed to clean up camera worker: CameraID=%s",camera_id)

            return False


    # STOP INDIVIDUAL CAMERA
    def _stop_camera_locked(self, camera_id: int):
        worker = self.camera_workers.pop(camera_id, None)

        if worker is None:
            return
        
        try:
            worker.stop()
            logger.info("Camera worker removed: CameraID=%s", camera_id)

        except Exception:
            logger.exception("Error stopping camera: CameraID=%s", camera_id)


    # GET CAMERA WORKER
    def get_camera(self, camera_id: int) -> Optional[CameraWorker]:
        with self.lock:
            return self.camera_workers.get(int(camera_id))


    # GET LATEST FRAME
    def get_latest_frame(self, camera_id: int):
        worker = self.get_camera(camera_id)
        if worker is None:
            return None
        return worker.get_latest_frame()

   
    # GET LATEST ANALYTICS RESULT
    def get_latest_result(self, camera_id: int):
        worker = self.get_camera(camera_id)
        if worker is None:
            return None

        return worker.get_latest_result()


    # GET CAMERA STATUS
    def get_camera_status(self, camera_id: int):
        worker = self.get_camera(camera_id)
        if worker is None:
            return {
                "CameraID": int(camera_id),
                "IsRunning": False,
                "IsConnected": False,
                "ErrorMessage": "Camera worker not found"
            }

        return worker.get_status()

    
    # GET RUNNING CAMERA COUNT
    def get_running_camera_count(self) -> int:
        with self.lock:
            return sum(
                1
                for worker in self.camera_workers.values()
                if worker.get_status().get("IsRunning")
            )

    
    # MANUAL CONFIGURATION REFRESH
    def refresh(self):
        logger.info("Manual camera configuration refresh requested")
        self.sync_cameras()

    
    # STOP ALL CAMERAS
    def stop_all_cameras(self):
        logger.info("Stopping all camera workers")

        with self.lock:
            camera_ids = list(self.camera_workers.keys())
            for camera_id in camera_ids:
                self._stop_camera_locked(camera_id)

        logger.info("All camera workers stopped")

    
    # STOP MANAGER
    def stop(self):
        logger.info("Stopping CameraManager")
        self.stop_event.set()

        if self.sync_thread:
            self.sync_thread.join(timeout=10)

        self.stop_all_cameras()
        self.is_running = False

        logger.info("CameraManager stopped")
