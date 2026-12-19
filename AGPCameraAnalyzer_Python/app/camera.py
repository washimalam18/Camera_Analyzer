
import cv2
import logging
import queue
import threading
import time
import uuid

from typing import Optional
from app.analytics import AnalyticsEngine


logger = logging.getLogger(__name__)
Max_queue_size = 2

class CameraWorker:

    def __init__(self, camera_config: dict, event_store=None):

        self.camera_config = dict(camera_config)
        self.camera_id = int(self.camera_config["CameraID"])
        self.camera_name = self.camera_config.get(
            "CameraName",
            f"Camera {self.camera_id}"
        )

        self.event_store = event_store

        # THREAD CONTROL
        self.stop_event = threading.Event()
        self.capture_thread = None
        self.analytics_thread = None
        self.running = False

        
        # CAMERA CAPTURE
        self.capture = None
        self.capture_lock = threading.Lock()

        
        self.frame_queue = queue.Queue(maxsize=1000)

        
        # VIEWER MANAGEMENT
        self.viewer_lock = threading.RLock()

        # viewer_id -> Queue
        self.processed_queues = {}

    

        # LATEST PROCESSED DATA
        self.frame_lock = threading.Lock()
        self.latest_frame = None
        self.latest_raw_frame = None
        self.latest_result = {}

        
        # ANALYTICS ENGINE
        self.analytics = AnalyticsEngine(
            camera_config=self.camera_config,
            event_store=self.event_store
        )

        logger.info("Camera worker initialized | CameraID=%s", self.camera_id)


    # CAMERA SOURCE
    def _get_camera_source(self):

        source = (self.camera_config.get("CameraURL"))

        if source is None:
            raise ValueError(f"Camera source missing | CameraID={self.camera_id}")

        return source

   
    # START
    def start(self):
        if self.running:
            logger.warning("Camera already running | CameraID=%s", self.camera_id)
            return

        self.stop_event.clear()

        self.running = True

        # Capture thread.
        self.capture_thread = threading.Thread(
            target=self._capture_loop,
            name=f"Camera-{self.camera_id}-Capture",
            daemon=True
        )

        # Analytics thread.
        self.analytics_thread = threading.Thread(
            target=self._analytics_loop,
            name=f"Camera-{self.camera_id}-Analytics",
            daemon=True
        )

        self.capture_thread.start()
        self.analytics_thread.start()

        logger.info("Camera started | CameraID=%s", self.camera_id)




    # CAPTURE THREAD
    def _capture_loop(self):

        logger.info("Capture thread started | CameraID=%s", self.camera_id)

        TARGET_FPS = 5
        FRAME_INTERVAL = 1.0 / TARGET_FPS


        try:
            source = self._get_camera_source()

            while not self.stop_event.is_set():
                cap = None
                try:
                    logger.info("Connecting camera | CameraID=%s", self.camera_id)

                    cap = cv2.VideoCapture(source)

                    with self.capture_lock:
                        self.capture = cap

                    if not cap.isOpened():
                        logger.warning("Camera connection failed | CameraID=%s", self.camera_id)

                        cap.release()

                        with self.capture_lock:
                            if self.capture is cap:
                                self.capture = None

                        self.stop_event.wait(3)
                        continue

                    logger.info("Camera connected | CameraID=%s", self.camera_id)

                    last_capture_time = 0

                    while not self.stop_event.is_set():
                        ret, frame = cap.read()

                        if not ret or frame is None:
                            logger.warning("Camera frame read failed | CameraID=%s", self.camera_id)
                            break

                        now = time.monotonic()

                        # Collect only 5 frames per second
                        if now - last_capture_time < FRAME_INTERVAL:
                            continue

                        last_capture_time = now

                        canvas_width = 1280
                        canvas_height = 720

                        if frame.shape[1] != canvas_width or frame.shape[0] != canvas_height:

                            interpolation = (
                                cv2.INTER_AREA
                                if frame.shape[1] > canvas_width or frame.shape[0] > canvas_height
                                else cv2.INTER_LINEAR
                            )

                            frame = cv2.resize(frame, (canvas_width, canvas_height), interpolation=interpolation )

                        if self.stop_event.is_set():
                            break

                        # Update latest frame
                        with self.frame_lock:
                            self.latest_raw_frame = frame.copy()

                        # Send frame to analytics
                        self.frame_queue.put(frame)
                        queue_size = self.frame_queue.qsize()
                        
                        # print(f"CameraID={self.camera_id} | Queue Size={queue_size}")

                        # Collection time with milliseconds
                        current_time = time.strftime("%H:%M:%S",time.localtime())
                        milliseconds = int((time.time() % 1) * 1000)

                        # print(
                        #     f"CameraID={self.camera_id} | "
                        #     f"CollectedAt={current_time}.{milliseconds:03d}"
                        # )

                except Exception:

                    if not self.stop_event.is_set():
                        logger.exception(
                            "Capture error | CameraID=%s",
                            self.camera_id
                        )

                finally:

                    if cap is not None:
                        cap.release()

                    with self.capture_lock:
                        if self.capture is cap:
                            self.capture = None

                if not self.stop_event.is_set():

                    logger.info(
                        "Reconnecting camera | CameraID=%s",
                        self.camera_id
                    )

                    self.stop_event.wait(2)

        finally:
            logger.info(
                "Capture thread stopped | CameraID=%s",
                self.camera_id
            )

    # ANALYTICS THREAD
    def _analytics_loop(self):

        logger.info("Analytics thread started | CameraID=%s", self.camera_id)

        try:
            while not self.stop_event.is_set():

                try:
                    frame = self.frame_queue.get(timeout=0.5)
                    # print(f"Camera={self.camera_id} | QueueSize={self.frame_queue.qsize()}")

                except queue.Empty:
                    continue

                try:
                    if self.stop_event.is_set():
                        break

                    _start = time.perf_counter()
                    annotated_frame, analytics_result = self.analytics.process_frame(frame)

                    _ms = (time.perf_counter() - _start) * 1000
                    # print(f"Camera={self.camera_id} | Analytics={_ms:.2f} ms")

                    if self.stop_event.is_set():
                        break

                    if self.has_viewers():
                        self._publish_processed_frame(annotated_frame, analytics_result)

                except Exception:
                    logger.exception("Analytics processing failed | CameraID=%s",self.camera_id)

                finally:
                    self.frame_queue.task_done()
        finally:
            logger.info( "Analytics thread stopped | CameraID=%s", self.camera_id)





    
    # VIEWER MANAGEMENT

    def add_viewer(self):
        
        viewer_id = str(uuid.uuid4())

        with self.viewer_lock:

            if self.stop_event.is_set():
                return None

            self.processed_queues[viewer_id] = queue.Queue(maxsize=50)


        return viewer_id



    def remove_viewer(self, viewer_id):
        with self.viewer_lock:
            self.processed_queues.pop(viewer_id, None)



    def has_viewers(self):
        with self.viewer_lock:
            return len(self.processed_queues) > 0



    # PUBLISH PROCESSED FRAME
    def _publish_processed_frame(self, frame,analytics_result):

        if frame is None:
            return

        with self.viewer_lock:

            if not self.processed_queues:
                return

            # Copy once for the shared latest-frame reference.
            frame_copy = frame.copy()

            with self.frame_lock:
                self.latest_frame = frame_copy
                self.latest_result = analytics_result

            # Broadcast to every connected viewer.
            for viewer_queue in self.processed_queues.values():
                try:
                    viewer_queue.put_nowait((frame_copy.copy(), analytics_result))

                except queue.Full:
                    # Drop oldest processed frame for slow viewers.
                    try:
                        viewer_queue.get_nowait()
                        viewer_queue.task_done()

                    except queue.Empty:
                        pass

                    try:
                        viewer_queue.put_nowait((frame_copy.copy(), analytics_result))

                    except queue.Full:
                        pass



    # GET PROCESSED FRAME FOR VIEWER
    def get_viewer_frame(self, viewer_id, timeout=1):

        with self.viewer_lock:
            viewer_queue = self.processed_queues.get(viewer_id)

        if viewer_queue is None:
            return None

        try:
            result = viewer_queue.get(timeout=timeout)
            viewer_queue.task_done()
            return result

        except queue.Empty:
            return None


    def get_viewer_frame_nowait(self, viewer_id):
        with self.viewer_lock:
            viewer_queue = self.processed_queues.get(viewer_id)

        if viewer_queue is None:
            return None

        try:
            result = viewer_queue.get_nowait()
            viewer_queue.task_done()
            return result

        except queue.Empty:
            return None


   

    # LATEST FRAME (COMPATIBILITY)
    def get_latest_frame(self):
        with self.frame_lock:
            if self.latest_frame is None:
                return None

            return self.latest_frame.copy()


    def get_latest_raw_frame(self):
        with self.frame_lock:
            if self.latest_raw_frame is None:
                return None
            return self.latest_raw_frame.copy()

    
    def get_latest_result(self):
        with self.frame_lock:
            return dict(self.latest_result)

    def get_status(self):

        with self.viewer_lock:
            viewer_count = len(self.processed_queues)

        return {
            "CameraID": self.camera_id,
            "CameraName": self.camera_name,
            "IsRunning": self.running,
            "IsStopping": self.stop_event.is_set(),
            "CaptureThreadAlive": (
                self.capture_thread.is_alive()
                if self.capture_thread else False
            ),
            "AnalyticsThreadAlive": (
                self.analytics_thread.is_alive()
                if self.analytics_thread else False
            ),
            "ViewerCount": viewer_count,
            "InputQueueSize": self.frame_queue.qsize(),
            "LatestFrameAvailable": self.latest_frame is not None
        }



    # UPDATE CONFIGURATION
    def update_config(self, new_config: dict):
        self.camera_config.update(new_config)

        self.analytics.update_config(new_config)

        logger.info("Camera configuration updated | CameraID=%s", self.camera_id)


    # QUEUE CLEANUP
    @staticmethod
    def _clear_queue(target_queue):
        while True:
            try:
                target_queue.get_nowait()
                target_queue.task_done()

            except queue.Empty:
                break




    # STOP CAMERA
    def stop(self, timeout=15):

        logger.info("Stopping camera | CameraID=%s",self.camera_id)

        # 1. Signal all threads.
        self.stop_event.set()
        self.running = False

        # 2. Disconnect all viewers and clear processed queues.
        with self.viewer_lock:

            for viewer_queue in self.processed_queues.values():
                self._clear_queue(viewer_queue)

            self.processed_queues.clear()

        # 3. Clear pending input frames.
        self._clear_queue(self.frame_queue)

        # 4. Release capture to help unblock cap.read()
        with self.capture_lock:
            capture = self.capture

            if capture is not None:

                try:
                    capture.release()
                except Exception:
                    logger.exception("Capture release failed | CameraID=%s",self.camera_id)

        # 5. Wait for capture thread.
        if self.capture_thread is not None:
            self.capture_thread.join(timeout=timeout)
            if self.capture_thread.is_alive():
                logger.error("Capture thread did not stop | CameraID=%s",self.camera_id )

        # 6. Wait for analytics thread.
        if self.analytics_thread is not None:
            self.analytics_thread.join(timeout=timeout)
            if self.analytics_thread.is_alive():
                logger.error("Analytics thread still running | CameraID=%s",self.camera_id)

        # 7. Clear latest processed data.
        with self.frame_lock:
            self.latest_frame = None
            self.latest_raw_frame = None
            self.latest_result = {}

        # 8. Close analytics only after its thread exits.
        analytics_stopped = (self.analytics_thread is None or not self.analytics_thread.is_alive())

        capture_stopped = (self.capture_thread is None or not self.capture_thread.is_alive())

        if analytics_stopped and capture_stopped:
            self.analytics.close()
            logger.info("Camera completely stopped | CameraID=%s", self.camera_id)

            return True

        logger.error("Camera shutdown incomplete; thread still running | CameraID=%s",self.camera_id)

        return False
