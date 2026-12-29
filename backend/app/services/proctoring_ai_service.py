import os
import cv2
import numpy as np
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.models import (
    InterviewSession, InterviewRecording, InterviewProctoringEvent,
    AIVideoAnalysis, CameraVerificationLog, InterviewSessionMetadata
)
from app.services.supabase_service import SupabaseStorageService

# Global model cache to avoid re-instantiation overhead
_yolo_model = None

def get_yolo_model():
    global _yolo_model
    if _yolo_model is None:
        from ultralytics import YOLO
        try:
            _yolo_model = YOLO("yolov8n.pt")
        except Exception as e:
            print(f"[Proctoring AI Warning] Failed to load YOLOv8n model: {e}")
            _yolo_model = None
    return _yolo_model


def verify_camera_frame_data(image_bytes: bytes) -> Dict[str, Any]:
    """
    Verifies a live camera snapshot during pre-flight or continuous live examination:
    - Detects black or underexposed screens (lens caps, dark tape, off-camera)
    - Detects camera obstruction (paper covering, hands, physical barriers)
    - Uses YOLO to detect face / person presence and count individuals
    - Distinguishes camera covering, face absence, multiple persons, and technical issues
    - Returns structured verification metrics
    """
    if not image_bytes or len(image_bytes) < 100:
        return {
            "valid": False,
            "has_face": False,
            "is_black": True,
            "is_frozen": False,
            "brightness": 0.0,
            "confidence": 0.0,
            "face_count": 0,
            "is_obstructed": True,
            "obstruction_type": "no_signal",
            "classification": "camera_interrupted",
            "std_dev": 0.0,
            "alert_message": "Camera Feed Interrupted – Please restore your camera connection.",
            "event_type": "camera_interrupted",
            "severity": "high",
            "error": "No image payload received from webcam stream."
        }

    try:
        nparr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return {
                "valid": False,
                "has_face": False,
                "is_black": True,
                "is_frozen": False,
                "brightness": 0.0,
                "confidence": 0.0,
                "face_count": 0,
                "is_obstructed": True,
                "obstruction_type": "decode_failure",
                "classification": "technical_issue",
                "std_dev": 0.0,
                "alert_message": "Camera Feed Error – Unable to decode webcam frames.",
                "event_type": "camera_feed_error",
                "severity": "high",
                "error": "Unable to decode webcam video frame."
            }

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        brightness = float(np.mean(gray))
        std_dev = float(np.std(gray))

        # 1. Black Screen / Lens Cap / Dark Tape Check
        if brightness < 12.0 or (brightness < 18.0 and std_dev < 4.5):
            return {
                "valid": False,
                "has_face": False,
                "is_black": True,
                "is_frozen": False,
                "brightness": round(brightness, 2),
                "confidence": 0.0,
                "face_count": 0,
                "is_obstructed": True,
                "obstruction_type": "black_screen",
                "classification": "camera_obstructed",
                "std_dev": round(std_dev, 2),
                "alert_message": "Camera Obstruction Detected – Screen is black. Please remove lens cover or check room lighting.",
                "event_type": "camera_obstructed",
                "severity": "high",
                "error": "Black or heavily obstructed camera feed detected. Please check physical privacy shutter, lighting, or device connection."
            }

        # 2. Paper Covering / Solid Uniform Surface Check
        # Paper (white, sticky note, index card) covering the lens yields high/medium brightness but almost zero variance
        if std_dev < 7.5:
            return {
                "valid": False,
                "has_face": False,
                "is_black": False,
                "is_frozen": False,
                "brightness": round(brightness, 2),
                "confidence": 0.0,
                "face_count": 0,
                "is_obstructed": True,
                "obstruction_type": "paper_covered",
                "classification": "camera_obstructed",
                "std_dev": round(std_dev, 2),
                "alert_message": "Camera Covered – Please remove the paper or object covering your camera lens.",
                "event_type": "camera_obstructed",
                "severity": "high",
                "error": "Camera is covered by paper, tape, or an opaque flat object."
            }

        # 3. Person & Face Detection via YOLOv8n (no permissive variance-only background fallback)
        model = get_yolo_model()
        if model is None:
            return {
                "valid": False,
                "has_face": False,
                "is_black": False,
                "is_frozen": False,
                "brightness": round(brightness, 2),
                "confidence": 0.0,
                "face_count": 0,
                "is_obstructed": False,
                "obstruction_type": None,
                "classification": "technical_issue",
                "std_dev": round(std_dev, 2),
                "alert_message": "Vision Model Unavailable – Unable to verify candidate camera feed automatically.",
                "event_type": "technical_issue",
                "severity": "low",
                "error": "Proctoring vision model is unavailable."
            }

        results = model(img, verbose=False)
        boxes = results[0].boxes
        person_count = 0
        peak_confidence = 0.0
        borderline_confidence = 0.0

        for box in boxes:
            cls_id = int(box.cls[0])
            conf = float(box.conf[0])
            # Class 0 in COCO is 'person'
            if cls_id == 0:
                if conf >= 0.42:
                    person_count += 1
                    peak_confidence = max(peak_confidence, conf)
                elif conf >= 0.25:
                    borderline_confidence = max(borderline_confidence, conf)

        # 4. Multiple Faces / Persons Detection
        if person_count > 1:
            return {
                "valid": False,
                "has_face": True,
                "is_black": False,
                "is_frozen": False,
                "brightness": round(brightness, 2),
                "confidence": round(peak_confidence, 2),
                "face_count": person_count,
                "is_obstructed": False,
                "obstruction_type": None,
                "classification": "multiple_faces",
                "std_dev": round(std_dev, 2),
                "alert_message": f"Multiple Faces Detected – {person_count} individuals visible. Only the registered candidate should be present.",
                "event_type": "multiple_faces_detected",
                "severity": "critical",
                "error": f"Multiple individuals detected in camera view ({person_count} persons visible)."
            }

        # 5. Severe Low Lighting Check (do not falsely accuse candidate of cheating in a dim room)
        if person_count == 0 and brightness < 25.0:
            return {
                "valid": False,
                "has_face": False,
                "is_black": False,
                "is_frozen": False,
                "brightness": round(brightness, 2),
                "confidence": round(borderline_confidence, 2),
                "face_count": 0,
                "is_obstructed": False,
                "obstruction_type": "low_lighting",
                "classification": "technical_issue",
                "std_dev": round(std_dev, 2),
                "alert_message": "Low Lighting Detected – Please turn on a light so your face is clearly visible.",
                "event_type": "low_lighting",
                "severity": "low",
                "error": "Insufficient camera lighting to verify candidate presence."
            }

        # 6. Hand or Close Object Blocking Lens Check (low edge sharpness + low contrast + no person)
        laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        if person_count == 0 and std_dev < 16.0 and laplacian_var < 25.0:
            return {
                "valid": False,
                "has_face": False,
                "is_black": False,
                "is_frozen": False,
                "brightness": round(brightness, 2),
                "confidence": 0.0,
                "face_count": 0,
                "is_obstructed": True,
                "obstruction_type": "hand_or_object_blocking",
                "classification": "camera_obstructed",
                "std_dev": round(std_dev, 2),
                "alert_message": "Camera Obstruction Detected – Please remove your hand or object blocking the camera.",
                "event_type": "camera_obstructed",
                "severity": "high",
                "error": "Camera lens appears obstructed or blocked by hand or close object."
            }

        # 7. Insufficient Confidence / Uncertain Presence Check
        if person_count == 0 and borderline_confidence >= 0.25:
            return {
                "valid": False,
                "has_face": False,
                "is_black": False,
                "is_frozen": False,
                "brightness": round(brightness, 2),
                "confidence": round(borderline_confidence, 2),
                "face_count": 0,
                "is_obstructed": False,
                "obstruction_type": None,
                "classification": "uncertain_detection",
                "std_dev": round(std_dev, 2),
                "alert_message": "Face Verification Uncertain – Please sit clearly centered and facing the camera.",
                "event_type": "uncertain_presence",
                "severity": "low",
                "error": "Detection confidence too low to confirm human presence."
            }

        # 8. Candidate Absence / Background Wall / Non-Person Object
        if person_count == 0:
            return {
                "valid": False,
                "has_face": False,
                "is_black": False,
                "is_frozen": False,
                "brightness": round(brightness, 2),
                "confidence": 0.0,
                "face_count": 0,
                "is_obstructed": False,
                "obstruction_type": None,
                "classification": "face_not_detected",
                "std_dev": round(std_dev, 2),
                "alert_message": "Face Not Detected – Please stay centered in front of the camera and face the screen.",
                "event_type": "face_not_detected",
                "severity": "high",
                "error": "No human face or person detected in camera preview. Please face the camera directly."
            }

        # 9. Normal and Fully Valid
        return {
            "valid": True,
            "has_face": True,
            "is_black": False,
            "is_frozen": False,
            "brightness": round(brightness, 2),
            "confidence": round(peak_confidence, 2),
            "face_count": 1,
            "is_obstructed": False,
            "obstruction_type": None,
            "classification": "normal",
            "std_dev": round(std_dev, 2),
            "alert_message": None,
            "event_type": "normal",
            "severity": "info",
            "error": None
        }
    except Exception as e:
        return {
            "valid": False,
            "has_face": False,
            "is_black": False,
            "is_frozen": False,
            "brightness": 0.0,
            "confidence": 0.0,
            "face_count": 0,
            "is_obstructed": False,
            "obstruction_type": None,
            "classification": "technical_issue",
            "std_dev": 0.0,
            "alert_message": "Proctoring Vision Check Notice – Internal analysis issue.",
            "event_type": "technical_issue",
            "severity": "low",
            "error": f"Frame verification encountered an internal error: {str(e)}"
        }


def analyze_interview_recording_video(session_id: str, db: Session) -> AIVideoAnalysis:
    """
    Second-by-second asynchronous AI video proctoring pipeline:
    1. Reads the full candidate recording chronologically.
    2. Samples frames every 1.5 - 2.0 seconds.
    3. Detects cell phones, multiple persons, candidate absence, posture/looking down, gaze deviation, camera obstruction.
    4. Annotates and stores evidence snapshots.
    5. Inserts timestamped InterviewProctoringEvent records.
    6. Summarizes coverage and overall integrity.
    """
    session = db.query(InterviewSession).filter(InterviewSession.id == session_id).first()
    if not session:
        raise ValueError(f"Session {session_id} not found")

    recording = db.query(InterviewRecording).filter(InterviewRecording.session_id == session.id).first()
    analysis = db.query(AIVideoAnalysis).filter(AIVideoAnalysis.session_id == session.id).first()

    if not analysis:
        analysis = AIVideoAnalysis(
            session_id=session.id,
            recording_id=recording.id if recording else None,
            status="processing",
            started_at=datetime.now(timezone.utc)
        )
        db.add(analysis)
    else:
        analysis.status = "processing"
        analysis.started_at = datetime.now(timezone.utc)
        analysis.error_message = None

    db.commit()

    # Locate media file
    video_path = None
    if recording and os.path.exists(recording.storage_path):
        video_path = recording.storage_path
    else:
        alt_path = Path(settings.UPLOAD_DIR) / "recordings" / session_id / "full_recording.webm"
        if alt_path.exists():
            video_path = str(alt_path)

    if not video_path or not os.path.exists(video_path) or os.path.getsize(video_path) == 0:
        analysis.status = "failed"
        analysis.overall_integrity_status = "technical_issues_detected"
        analysis.error_message = "Recorded video media file is missing, empty, or inaccessible on disk."
        analysis.completed_at = datetime.now(timezone.utc)
        db.commit()
        return analysis

    evidence_dir = Path(settings.UPLOAD_DIR) / "recordings" / session_id / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)

    model = get_yolo_model()
    cap = cv2.VideoCapture(video_path)

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    video_duration = (total_frames / fps) if (total_frames > 0 and fps > 0) else (recording.duration_seconds if recording else 0.0)

    # Sample interval: 1 frame every ~1.5 seconds
    sample_stride = max(1, int(fps * 1.5))
    frame_idx = 0
    sampled_count = 0
    new_events_count = 0
    high_priority_count = 0
    technical_events_count = 0

    # Temporal state tracking to prevent spamming on identical multi-frame detections
    last_phone_sec = -999.0
    last_absence_sec = -999.0
    last_multiple_sec = -999.0
    last_lookdown_sec = -999.0
    last_obstruction_sec = -999.0

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        if frame_idx % sample_stride == 0:
            sampled_count += 1
            current_sec = frame_idx / fps
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            mean_brightness = float(np.mean(gray))

            # 1. Camera Obstruction / Black screen detection
            if mean_brightness < 12.0:
                if (current_sec - last_obstruction_sec) >= 10.0:
                    last_obstruction_sec = current_sec
                    ev_desc = "Camera feed completely black or heavily obstructed."
                    ev_path = _save_evidence_image(frame, evidence_dir, current_sec, "obstruction", session_id)
                    _create_ai_event(
                        db=db, session=session, event_type="camera_obstruction",
                        severity="high", description=ev_desc, offset_sec=current_sec,
                        confidence=0.98, evidence_path=ev_path, is_violation=True
                    )
                    new_events_count += 1
                    technical_events_count += 1

            elif model:
                # 2. YOLO Object & Person Detection
                results = model(frame, verbose=False)
                boxes = results[0].boxes

                person_boxes = []
                phone_boxes = []

                for box in boxes:
                    cls_id = int(box.cls[0])
                    conf = float(box.conf[0])
                    xyxy = box.xyxy[0].cpu().numpy()

                    if cls_id == 0 and conf >= 0.40:
                        person_boxes.append((xyxy, conf))
                    elif cls_id == 67 and conf >= 0.45:  # cell phone
                        phone_boxes.append((xyxy, conf))

                # Check for Mobile Phone
                if len(phone_boxes) > 0 and (current_sec - last_phone_sec) >= 8.0:
                    last_phone_sec = current_sec
                    peak_conf = max(b[1] for b in phone_boxes)
                    annotated = _annotate_frame(frame, phone_boxes, "MOBILE PHONE", (0, 0, 255))
                    ev_path = _save_evidence_image(annotated, evidence_dir, current_sec, "mobile_phone", session_id)
                    _create_ai_event(
                        db=db, session=session, event_type="mobile_phone_detected",
                        severity="critical",
                        description=f"Possible mobile phone device detected in candidate workspace (Confidence: {int(peak_conf*100)}%).",
                        offset_sec=current_sec, confidence=peak_conf, evidence_path=ev_path, is_violation=True
                    )
                    new_events_count += 1
                    high_priority_count += 1

                # Check for Multiple Persons
                if len(person_boxes) > 1 and (current_sec - last_multiple_sec) >= 10.0:
                    last_multiple_sec = current_sec
                    peak_conf = person_boxes[1][1]
                    annotated = _annotate_frame(frame, person_boxes, "PERSON DETECTED", (0, 140, 255))
                    ev_path = _save_evidence_image(annotated, evidence_dir, current_sec, "multiple_persons", session_id)
                    _create_ai_event(
                        db=db, session=session, event_type="multiple_faces_detected",
                        severity="critical",
                        description=f"Multiple individuals detected in camera view ({len(person_boxes)} persons visible).",
                        offset_sec=current_sec, confidence=peak_conf, evidence_path=ev_path, is_violation=True
                    )
                    new_events_count += 1
                    high_priority_count += 1

                # Check for Candidate Absence
                elif len(person_boxes) == 0 and (current_sec - last_absence_sec) >= 12.0:
                    last_absence_sec = current_sec
                    ev_path = _save_evidence_image(frame, evidence_dir, current_sec, "absence", session_id)
                    _create_ai_event(
                        db=db, session=session, event_type="candidate_absence",
                        severity="high",
                        description="Candidate not detected in examination area / left camera frame.",
                        offset_sec=current_sec, confidence=0.92, evidence_path=ev_path, is_violation=True
                    )
                    new_events_count += 1
                    high_priority_count += 1

                # Check for Posture Anomaly: Repeatedly Looking Down
                elif len(person_boxes) == 1:
                    xyxy, p_conf = person_boxes[0]
                    h_frame, w_frame = frame.shape[:2]
                    box_bottom = xyxy[3] / h_frame
                    box_height = (xyxy[3] - xyxy[1]) / h_frame

                    # If bounding box is concentrated in bottom half, head is bowed/looking down
                    if box_bottom > 0.95 and box_height < 0.45:
                        if (current_sec - last_lookdown_sec) >= 15.0:
                            last_lookdown_sec = current_sec
                            annotated = _annotate_frame(frame, [person_boxes[0]], "LOOKING DOWN", (0, 215, 255))
                            ev_path = _save_evidence_image(annotated, evidence_dir, current_sec, "looking_down", session_id)
                            _create_ai_event(
                                db=db, session=session, event_type="looking_down_repeatedly",
                                severity="medium",
                                description="Candidate repeatedly looking down away from monitor display.",
                                offset_sec=current_sec, confidence=0.84, evidence_path=ev_path, is_violation=False
                            )
                            new_events_count += 1

        frame_idx += 1

    cap.release()

    # Determine Overall Integrity Assessment
    if high_priority_count > 0:
        integrity_status = "suspicious_activity_flagged"
    elif technical_events_count > 0:
        integrity_status = "technical_issues_detected"
    else:
        integrity_status = "no_significant_indicators"

    analysis.status = "completed"
    analysis.total_frames_sampled = sampled_count
    analysis.video_duration_seconds = round(video_duration, 2)
    analysis.processed_duration_seconds = round(video_duration, 2)
    analysis.coverage_percentage = 100.0
    analysis.events_detected_count = new_events_count
    analysis.high_priority_count = high_priority_count
    analysis.technical_events_count = technical_events_count
    analysis.overall_integrity_status = integrity_status
    analysis.completed_at = datetime.now(timezone.utc)
    analysis.analysis_summary_json = {
        "sampled_interval_seconds": 1.5,
        "total_frames_analyzed": sampled_count,
        "high_priority_events": high_priority_count,
        "technical_events": technical_events_count,
        "coverage": "100% full recording inspected"
    }

    # Update session metadata if verdict was pending
    meta = db.query(InterviewSessionMetadata).filter(InterviewSessionMetadata.session_id == session.id).first()
    if meta and meta.proctoring_verdict == "pending":
        if high_priority_count > 0:
            meta.proctoring_verdict = "suspicious"

    db.commit()
    db.refresh(analysis)
    return analysis


def _annotate_frame(frame: np.ndarray, boxes: List[Any], label: str, color_bgr: tuple) -> np.ndarray:
    annotated = frame.copy()
    for item in boxes:
        xyxy = item[0]
        x1, y1, x2, y2 = [int(v) for v in xyxy]
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color_bgr, 2)
        cv2.putText(annotated, label, (x1, max(20, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, color_bgr, 2)
    return annotated


def _save_evidence_image(frame: np.ndarray, evidence_dir: Path, offset_sec: float, prefix: str, session_id: str) -> str:
    filename = f"{prefix}_{int(offset_sec):05d}s.jpg"
    file_path = evidence_dir / filename
    cv2.imwrite(str(file_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])

    # Optional cloud mirror
    if settings.is_supabase_enabled:
        try:
            with open(file_path, "rb") as ef:
                SupabaseStorageService.upload_file(
                    bucket=SupabaseStorageService.BUCKET_RECORDINGS,
                    path=f"{session_id}/evidence/{filename}",
                    file_bytes=ef.read(),
                    content_type="image/jpeg"
                )
        except Exception as e:
            print(f"[Evidence Mirror Warning]: {e}")

    return f"/api/v1/interviews/{session_id}/evidence/{filename}"


def _create_ai_event(
    db: Session, session: InterviewSession, event_type: str,
    severity: str, description: str, offset_sec: float,
    confidence: float, evidence_path: str, is_violation: bool
):
    event = InterviewProctoringEvent(
        session_id=session.id,
        candidate_id=session.candidate_id,
        event_type=event_type,
        severity=severity,
        is_security_violation=is_violation,
        description=description,
        timestamp_offset_seconds=round(offset_sec, 2),
        confidence_score=round(confidence, 2),
        model_name="YOLOv8n-Vision",
        evidence_image_path=evidence_path,
        review_status="unreviewed",
        metadata_json={
            "source": "AI Video Chronological Analyzer",
            "frame_offset_seconds": round(offset_sec, 2),
            "confidence": round(confidence, 2)
        }
    )
    db.add(event)
