import logging
import asyncio
import cv2
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.encoders import jsonable_encoder
from fastapi.staticfiles import StaticFiles
from app.camera_manager import CameraManager
from app.event_store import EventStore
from config.config import (SNAPSHOT_DIR,LOG_DIR,)
from app.face import compare_face,face_embedding

import torch
import cv2

import ultralytics.utils.torch_utils as torch_utils






# CONFIG
APP_NAME = "AGP Camera Analyzer API"
logger = logging.getLogger(__name__)






TORCH_CPU_THREADS = max(1, min(4, (os.cpu_count() or 2) // 2))
torch_utils.NUM_THREADS = TORCH_CPU_THREADS

# Set PyTorch thread configuration
torch.set_num_threads(TORCH_CPU_THREADS)
torch.set_num_interop_threads(1)

# OpenCV configuration
cv2.setNumThreads(1)





logger.info("Starting %s", APP_NAME)
logger.info("Configured PyTorch: %s", torch.get_num_threads())
logger.info("Ultralytics NUM_THREADS: %s", torch_utils.NUM_THREADS)





# GLOBAL SERVICES
event_store = EventStore()
camera_manager = CameraManager(event_store=event_store)



# APPLICATION LIFESPAN
@asynccontextmanager
async def lifespan(app: FastAPI):

    
    try:
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(asyncio_exception_handler)

        
        event_store.start()
        camera_manager.start()
        logger.info("Application startup completed")
        yield
    finally:
        logger.info("Application shutdown started")
        camera_manager.stop()
        event_store.stop()
        logger.info("Application shutdown completed")



# FASTAPI APPLICATION
app = FastAPI(title = APP_NAME, description = APP_NAME, version="1.0.0", lifespan = lifespan)


# CORS CONFIGURATION ALLOW ALL
app.add_middleware(CORSMiddleware, allow_origins = ["*"], allow_credentials = True,allow_methods=["*"], allow_headers=["*"],)


app.mount("/snapshots", StaticFiles(directory=str(SNAPSHOT_DIR)),name="snapshots")
app.mount("/log", StaticFiles(directory=str(LOG_DIR)),name="logs")


def asyncio_exception_handler(loop, context):
    exception = context.get("exception")
    if isinstance(exception, ConnectionResetError):
        logger.debug("Client disconnected: %s", exception)
        return
    
    loop.default_exception_handler(context)













# ENDPOINTS

# ROOT
@app.get("/")
def root():
    return {
        "Application": APP_NAME,
        "Status": "Running",
        "Version": "1.0.0"
    }



# INDIVIDUAL CAMERA STATUS
@app.get("/cameras/{camera_id}/status")
def get_camera_status(camera_id: int):
    status = camera_manager.get_camera_status(camera_id)
    return status



# INDIVIDUAL CAMERA LIVE MJPEG STREAM
@app.get("/cameras/{camera_id}/stream")
async def stream_camera(camera_id: int, request: Request):

    worker = camera_manager.get_camera(camera_id)

    if worker is None:
        raise HTTPException(status_code=404, detail="Camera not found")

    viewer_id = worker.add_viewer()

    if viewer_id is None:
        raise HTTPException( status_code=503, detail="Camera is stopping")


    async def generate_frames():
        try:

            while not await request.is_disconnected():

                # Non-blocking frame retrieval
                result = worker.get_viewer_frame_nowait(
                    viewer_id
                )

                if result is None:
                    await asyncio.sleep(0.01)
                    continue

                frame, analytics_result = result

                if frame is None:
                    continue

                success, buffer = cv2.imencode(
                    ".jpg",
                    frame
                )

                if not success:
                    continue

                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n"
                    + buffer.tobytes()
                    + b"\r\n"
                )

        except asyncio.CancelledError:
            raise

        finally:
            worker.remove_viewer(viewer_id)


    return StreamingResponse(
        generate_frames(),
        media_type="multipart/x-mixed-replace; boundary=frame"
    )




# INDIVIDUAL CAMERA LATEST ANALYTICS 
@app.get("/cameras/{camera_id}/analytics")
def get_camera_analytics(camera_id: int):
    result = camera_manager.get_latest_result(camera_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Camera not found")


    return {
        "CameraID": result.get("CameraID", camera_id),
        "PersonCount": result.get("PersonCount", 0),
        "Persons": result.get("Persons", []),
        "ZonePersonCounts": result.get("ZonePersonCounts",[])
    }
    

# INDIVIDUAL CAMERA PROCESSED FRAME
@app.get("/cameras/{camera_id}/frame")
async def start_camera_and_get_frame(camera_id: int):
    camera_manager.refresh()
    worker = camera_manager.get_camera(camera_id)
    if worker is None:
        raise HTTPException(status_code=404, detail="Camera not found or disabled")

    deadline = asyncio.get_running_loop().time() + 10
    frame = worker.get_latest_raw_frame()
    while frame is None and asyncio.get_running_loop().time() < deadline:
        await asyncio.sleep(0.05)
        frame = worker.get_latest_raw_frame()

    if frame is None:
        raise HTTPException(status_code=504, detail="Timed out waiting for a camera frame")

    success, buffer = cv2.imencode(".jpg", frame)
    if not success:
        raise HTTPException(status_code=500, detail="Could not encode camera frame")

    return Response(content=buffer.tobytes(), media_type="image/jpeg")




# MANUAL CAMERA CONFIGURATION REFRESH
@app.get("/cameras/refresh")
def refresh_cameras():
    camera_manager.refresh()
    return {
        "Status": "Refresh requested"
    }





# FACE MATCH IN VISITOR
@app.post("/match")
async def matchvisitor(file: UploadFile, FRImagePath: str = Form(...), DBConnectionStr: str = Form(...), CompanyID: int = Form(...), SiteID: int = Form(...), Liveness: bool = Form(False), Threshold: float = Form(0.5)):
    try:
        img_bytes = await file.read()

        return compare_face(img_bytes, FRImagePath, DBConnectionStr, CompanyID, SiteID, "visitorId", 0, 0, Liveness, Threshold)
    except Exception:
                logger.exception("Error in /match")
                return {
                            "match": False,
                            "message": "Face matching failed"
                       }



# FACE MATCH DYNAMICALLY  
@app.post("/matchface")
async def matchhost(file: UploadFile, FRImagePath: str = Form(...), DBConnectionStr: str = Form(...), CompanyID: int = Form(...), SiteID: int = Form(...), FaceTypeID: int = Form(...), MatchFaceID: int = Form(...), Liveness: bool = Form(False), Threshold: float = Form(0.5)):
    try:
        img_bytes = await file.read()

        return compare_face(img_bytes, FRImagePath, DBConnectionStr, CompanyID, SiteID, "faceid", FaceTypeID, MatchFaceID, Liveness, Threshold)

    except Exception:
            logger.exception("Error in /matchface")
            return {
                        "match": False,
                        "message": "Face matching failed"
                }



# FACE EMBEDDING
@app.post("/embedding")
async def embedding(file: UploadFile,  threshold: float = Form(0.5)):
    try:
        img_bytes = await file.read()
        return face_embedding(img_bytes, threshold)

    except Exception:
        logger.exception("Error in /embedding")

        return {
                   "success": False,
                   "message": "Face embedding failed"
               }

