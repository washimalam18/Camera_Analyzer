"""Single-frame inference through one shared YOLO model."""

import logging
import threading
import time

import numpy as np
import psutil
import torch
from ultralytics import YOLO
from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import IterableSimpleNamespace, YAML
from ultralytics.utils.checks import check_yaml

from config.config import YOLO_MODEL_PATH

logger = logging.getLogger(__name__)

_MODEL = None
_INFERENCE_LOCK = threading.RLock()
_CAMERA_TRACKERS = {}
_TRACKER_CONFIG = IterableSimpleNamespace(**YAML.load(check_yaml("bytetrack.yaml")))


def track_frame(camera_id: int, frame: np.ndarray):
    global _MODEL

    queued_at = time.perf_counter()
    with _INFERENCE_LOCK:
        acquired_at = time.perf_counter()
        if _MODEL is None:
            logger.info("Loading shared YOLO model from %s", YOLO_MODEL_PATH)
            _MODEL = YOLO(YOLO_MODEL_PATH)

        inference_started = time.perf_counter()

        # YOLO + BYTETRACK 960 640 480 320
        result = _MODEL.predict(
            source=frame,
            stream=False,
            classes=[0],
            conf=0.50,
            imgsz=960,
            iou=0.50,
            max_det=100,
            verbose=False,
        )[0]
        inference_ms = (time.perf_counter() - inference_started) * 1000
        wait_ms = (acquired_at - queued_at) * 1000
        # print(
        #     f"Camera={camera_id} | "
        #     f"YOLO wait={wait_ms:.2f} ms | "
        #     f"inference={inference_ms:.2f} ms | "
        #     f"CPU={psutil.cpu_percent(interval=None):.1f}%"
        # )

        tracker = _CAMERA_TRACKERS.get(camera_id)
        if tracker is None:
            tracker = BYTETracker(_TRACKER_CONFIG)
            _CAMERA_TRACKERS[camera_id] = tracker

        boxes = result.boxes
        if boxes is None:
            return result

        tracks = tracker.update(boxes.cpu().numpy(), frame)
        if len(tracks) == 0:
            return result[:0]

        tracked_result = result[tracks[:, -1].astype(int)]
        tracked_result.update(
            boxes=torch.as_tensor(
                tracks[:, :-1],
                dtype=boxes.data.dtype,
                device=boxes.data.device,
            )
        )
        return tracked_result


def release_camera_tracker(camera_id: int):
    with _INFERENCE_LOCK:
        _CAMERA_TRACKERS.pop(camera_id, None)
