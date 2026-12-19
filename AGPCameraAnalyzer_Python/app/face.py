import base64
import logging
import time
import pyodbc
import cv2
import insightface
import numpy as np
from threading import Lock

from ultralytics import YOLO

from helpers.db_helper import (decrypt_password, build_odbc_connection_string,)
from config.config import FACE_MODEL_PATH, PPE_MODEL_PATH



logger = logging.getLogger(__name__)

_MODEL_FACE = None
_MODEL_PPE = None
_INFERENCE_LOCK = Lock()
_MODEL_LOCK = Lock()
_DB_LOCK = Lock()




def init_face_modal():
    global _MODEL_FACE
    if _MODEL_FACE is None:             
       _MODEL_FACE = insightface.app.FaceAnalysis(
                    name="buffalo_l",
                    root=FACE_MODEL_PATH,
                    providers=["CPUExecutionProvider"],
                    addons=["liveness"],
                    liveness_mode="observe",
                    liveness_threshold=0.5,
        )

def init_ppe_modal():
    global _MODEL_PPE
    if _MODEL_PPE is None:             
       _MODEL_PPE = YOLO(PPE_MODEL_PATH)

def compare_face(img_bytes, FRImagePath, DBConnectionStr, CompanyID, SiteID, FieldID, FaceTypeID, MatchFaceID, Liveness = True, Threshold = 0.5):
    try:
        queued_at = time.perf_counter()
        with _INFERENCE_LOCK:
                acquired_at = time.perf_counter()
                init_face_modal()
                init_ppe_modal()
        
                inference_started = time.perf_counter()

               
                # Decode uploaded image
                if isinstance(img_bytes, np.ndarray):
                    img = img_bytes

                elif isinstance(img_bytes, (bytes, bytearray)):
                    img_array = np.frombuffer(img_bytes, np.uint8)
                    img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)

                else:
                    img = None
        
        
                if img is None:
                    return {
                            "match": False,
                            "message": "Invalid image"
                        }

                # Extract embedding
                with _MODEL_LOCK:
                    faces = _MODEL_FACE.get(img)
                    
        
                if not faces:
                    return {
                            "match": False,
                            "message": "No face detected"
                        }

                
                ppe_results = _MODEL_PPE.predict(img, conf=0.25, imgsz=640, verbose=False)
                for result in ppe_results:
                    if result.boxes is None or len(result.boxes) == 0:
                        print("No PPE objects detected")
                    else:
                        for box in result.boxes:
                            logger.info(result.names[int(box.cls[0])])




                # Check liveness
                face = faces[0]
                liveness = face.liveness
                if Liveness:
                    if (liveness.status != "ok" or  not liveness.is_live ):
                        return {
                            "match": False,
                            "message": liveness.reason or "Spoof detected. Please upload a live face image.",
                            "is_live": liveness.is_live,
                            "live_score": liveness.live_score
                        }
        
        
                query_emb = faces[0].embedding



                # Decrypt database connection string
                conn_str = decrypt_password(DBConnectionStr)
                odbc_conn_str = build_odbc_connection_string(conn_str)
        
        
                best_match = None
                best_match_type = 0
                best_score = 0.0
                count = 0

                # Serialize database matching, as in your original code.
                with _DB_LOCK:
                    with pyodbc.connect(odbc_conn_str) as conn:
                        cursor = conn.cursor()
                        cursor_image = conn.cursor()
        
                        try:
                            if FieldID == "cameraAnalyzer":
                                result = compare_batchface(cursor, [1,4], query_emb, CompanyID, SiteID)
                                best_match, best_match_type, best_score, count = result


                            # Visitor matching
                            elif FieldID == "visitorId":
                                cursor.execute("{CALL Visitor_ExpectedForFR (?, ?)}", (CompanyID, SiteID) )
        
                                for row in cursor:
                                    visitor_id = row.VisitorID
                                    score = 0.0
        
                                    try:
                                        cursor_image.execute(
                                            """
                                            SELECT FRImage
                                            FROM VisitorFRImage
                                            WHERE FRImage IS NOT NULL
                                            AND VisitorID = ?
                                            """,
                                            (visitor_id,)
                                        )
        
                                        image_row = cursor_image.fetchone()
                                        count += 1
        
                                        if image_row and image_row[0]:
                                            db_emb = np.frombuffer(image_row[0], dtype=np.float32)
        
                                            score = cosine_similarity(query_emb, db_emb)
        
                                    except Exception:
                                        logger.exception("Visitor embedding comparison failed")
        
                                    if score > best_score:
                                        best_score = score
                                        best_match = visitor_id
        
                                    if score > 0.9:
                                        break
        
                            # Compare against a specific face ID
                            elif MatchFaceID > 0:
                                best_match = MatchFaceID
        
                                best_score = compare_singleface(best_match,query_emb, cursor_image, FaceTypeID)
        
                                count = 1
        
                            # Compare against all expected faces
                            else:
                                cursor.execute( "{CALL ExpectedDataForFR (?, ?, ?)}", (CompanyID, SiteID, FaceTypeID) )
        
                                for row in cursor:
                                    face_id = row.FaceId
        
                                    score = compare_singleface(face_id, query_emb, cursor_image, FaceTypeID)
        
                                    count += 1
        
                                    if score > best_score:
                                        best_score = score
                                        best_match = face_id
        
                                    if score > 0.9:
                                        break
        
                        finally:
                            cursor_image.close()
                            cursor.close()
        


                
                wait_ms = (acquired_at - queued_at) * 1000
                inference_ms = (time.perf_counter() - inference_started) * 1000
                # print(
                #         f"Face comparison complete | "
                #         f"Compared={count} | "
                #         f"Best score={best_score:.4f} | "
                #         f"Face wait={wait_ms:.3f} |"
                #         f"inference={inference_ms:.2f} ms "
                #     )

                print(f"{best_match} - {best_score}")
                # if best_match is not None and best_score > 0.5:
                if best_match is not None and best_score > Threshold:
                    return {
                        "match": True,
                        "id": int(best_match),
                        "type": int(best_match_type),
                        FieldID: int(best_match),
                        "score": round(best_score, 4),
                        "time": round(wait_ms + inference_ms, 4)
                    }
        
                return {
                    "match": False,
                    "embedding": base64.b64encode(query_emb.tobytes()).decode(),
                    "message": "No match found"
                }

    except Exception:
        logger.exception("Error in compare_face")

        return {
            "match": False,
            "message": "Face matching failed"
        }

def compare_singleface(faceid, query_emb, cursorImage, facetypeid):
    try:
        cursorImage.execute("{CALL GetFRImage (?, ?)}", (faceid, facetypeid))

        row = cursorImage.fetchone()

        if row and row[0]:
            db_emb = np.frombuffer(row[0], dtype=np.float32)

            return cosine_similarity(query_emb, db_emb)

    except Exception:
        logger.exception("Comparison failed for face ID %s",faceid)
        return 0.0

def compare_batchface(cursor, batchs, query_emb, companyID, siteID):

    try:
        best_match = 0
        best_match_type = 0
        best_score = 0.0
        count = 0
        for batch in batchs:
            cursor.execute(
                        """
                        EXEC GetFRImage
                            @FaceId=?,
                            @TypeId=?,
                            @CompanyID=?,
                            @SiteID=?
                        """,
                        (
                            0,
                            int(batch),
                            companyID,
                            siteID
                        )
                )

            for row in cursor:
                db_emb = np.frombuffer(row[0], dtype=np.float32)
    
                score = cosine_similarity(query_emb, db_emb)
                count += 1
                        
                if score > best_score:
                    best_match = row[1]
                    best_match_type = batch
                    best_score = score
                    
                if best_score > 0.9:
                    break

            if best_score > 0.9:
                break

        return (best_match, best_match_type, best_score, count)
    except Exception as e:
        logger.exception("Batch comparison failed")
        return (0, 0, 0.0, 0)
    
def cosine_similarity(a, b):
    a = np.asarray(a, dtype=np.float32)
    b = np.asarray(b, dtype=np.float32)

    if a.shape != b.shape:
        return 0.0

    denominator = np.linalg.norm(a) * np.linalg.norm(b)

    if denominator == 0:
        return 0.0

    return float(np.dot(a, b) / denominator)

def validate_face_image(faces, threshold):
            if not faces:
                return {
                    "valid": False,
                    "message": "No face detected"
                }

            if len(faces) > 1:
                return {
                    "valid": False,
                    "message": "Multiple faces detected"
                }

            face = faces[0]

            
            # Quality check
            if hasattr(face, "det_score") and face.det_score < threshold:
                return {"valid": False, "message": "Face not clear"}


            return {
                "valid": True,
                "message": "Perfect face image"
            }

def face_embedding(img_bytes, threshold):

    try:
        with _INFERENCE_LOCK:
            init_face_modal()
            img_array = np.frombuffer(img_bytes, np.uint8)
            img = cv2.imdecode(img_array, cv2.IMREAD_COLOR)
    
            if img is None:
                return {
                        "success": False,
                        "message": "Invalid image"
                    }

            
            with _MODEL_LOCK:
                faces = _MODEL_FACE.get(img)

                validation = validate_face_image(faces, threshold)

                if not validation["valid"]:
                    return {
                            "success": False,
                            "message": validation["message"]
                        }

                query_emb = faces[0].embedding

                return {
                    "success": True,
                    "embedding": base64.b64encode(
                    query_emb.tobytes()).decode()
                }
    
    except Exception:
        logger.exception("Error in face_embedding")
    
        return {
            "success": False,
            "message": "Face embedding failed"
        }



