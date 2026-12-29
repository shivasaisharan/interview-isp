import io
import uuid
from pathlib import Path
import cv2
import numpy as np
import ultralytics


def _setup_candidate_session(client):
    hr_login = client.post("/api/v1/auth/hr/login", json={
        "email": "hr@smartrecruit.io",
        "password": "recruiter123"
    })
    assert hr_login.status_code == 200
    hr_headers = {"Authorization": f"Bearer {hr_login.json()['access_token']}"}

    jobs_res = client.get("/api/v1/jobs/organization/all", headers=hr_headers)
    assert jobs_res.status_code == 200
    job_id = jobs_res.json()[0]["id"]

    cand_email = f"screenshare.{uuid.uuid4().hex[:6]}@example.com"
    cand_reg = client.post("/api/v1/auth/candidate/register", json={
        "email": cand_email,
        "password": "Password123!",
        "full_name": "Taylor ScreenCheck"
    })
    assert cand_reg.status_code == 201
    cand_headers = {"Authorization": f"Bearer {cand_reg.json()['access_token']}"}

    apply_res = client.post("/api/v1/applications", json={"job_id": job_id}, headers=cand_headers)
    assert apply_res.status_code == 201
    app_id = apply_res.json()["id"]

    start_res = client.post("/api/v1/interviews/start", json={
        "application_id": app_id,
        "duration_minutes": 15
    }, headers=cand_headers)
    assert start_res.status_code == 200
    session_data = start_res.json()
    return hr_headers, cand_headers, session_data["id"], session_data["current_question"]


def test_strict_screen_share_enforcement_and_start_authorization(client):
    hr_headers, cand_headers, session_id, q1 = _setup_candidate_session(client)

    # 1. Bypass attempt: enter-secure-mode without consent or camera check must fail (403)
    bypass_res = client.post(f"/api/v1/interviews/{session_id}/enter-secure-mode", headers=cand_headers)
    assert bypass_res.status_code == 403

    # 2. Chrome tab selection ('browser') must be rejected
    tab_res = client.post(f"/api/v1/interviews/{session_id}/consent", json={
        "webcam_granted": True,
        "microphone_granted": True,
        "screen_share_granted": True,
        "recording_consent_agreed": True,
        "fullscreen_consent_agreed": True,
        "browser_info": {"displaySurface": "browser"}
    }, headers=cand_headers)
    assert tab_res.status_code == 400
    assert "Chrome tab" in tab_res.json()["detail"]

    # 3. Application window selection ('window') must be rejected
    win_res = client.post(f"/api/v1/interviews/{session_id}/consent", json={
        "webcam_granted": True,
        "microphone_granted": True,
        "screen_share_granted": True,
        "recording_consent_agreed": True,
        "fullscreen_consent_agreed": True,
        "browser_info": {"displaySurface": "window"}
    }, headers=cand_headers)
    assert win_res.status_code == 400
    assert "Application window" in win_res.json()["detail"]

    # 4. Partial consent (missing screen_share_granted) must be rejected
    partial_res = client.post(f"/api/v1/interviews/{session_id}/consent", json={
        "webcam_granted": True,
        "microphone_granted": True,
        "screen_share_granted": False,
        "recording_consent_agreed": True,
        "fullscreen_consent_agreed": True,
        "browser_info": {"displaySurface": "monitor"}
    }, headers=cand_headers)
    assert partial_res.status_code == 400

    # 5. Valid monitor consent without passing camera frame verification -> enter-secure-mode still rejects (403)
    mon_res = client.post(f"/api/v1/interviews/{session_id}/consent", json={
        "webcam_granted": True,
        "microphone_granted": True,
        "screen_share_granted": True,
        "recording_consent_agreed": True,
        "fullscreen_consent_agreed": True,
        "browser_info": {"userAgent": "Chrome/130.0", "displaySurface": "monitor"}
    }, headers=cand_headers)
    assert mon_res.status_code == 200

    no_cam_enter = client.post(f"/api/v1/interviews/{session_id}/enter-secure-mode", headers=cand_headers)
    assert no_cam_enter.status_code == 403

    # 6. Pass camera frame verification using real person image -> enter-secure-mode succeeds (200)
    sample_path = Path(ultralytics.__file__).resolve().parent / "assets" / "zidane.jpg"
    sample_img = cv2.imread(str(sample_path))
    assert sample_img is not None
    valid_img = sample_img[:, : sample_img.shape[1] // 2]
    _, valid_buf = cv2.imencode(".jpg", valid_img)
    cam_res = client.post(
        f"/api/v1/interviews/{session_id}/verify-camera-frame",
        files={"file": ("frame.jpg", io.BytesIO(valid_buf.tobytes()), "image/jpeg")},
        headers=cand_headers
    )
    assert cam_res.status_code == 200
    assert cam_res.json()["valid"] is True

    auth_res = client.post(f"/api/v1/interviews/{session_id}/enter-secure-mode", headers=cand_headers)
    assert auth_res.status_code == 200
    assert auth_res.json()["authorized"] is True
    assert auth_res.json()["display_surface"] == "monitor"

    # Log screen_share_started
    start_evt = client.post(f"/api/v1/interviews/{session_id}/proctoring-events", json={
        "event_type": "screen_share_started",
        "severity": "info",
        "is_security_violation": False,
        "description": "Candidate verified Entire Screen sharing (displaySurface=monitor).",
        "timestamp_offset_seconds": 1.0,
        "metadata": {"displaySurface": "monitor"}
    }, headers=cand_headers)
    assert start_evt.status_code == 200

    # 7. Screen share stops during interview -> blocks resume & blocks answer submission
    stop_evt = client.post(f"/api/v1/interviews/{session_id}/proctoring-events", json={
        "event_type": "screen_share_stopped",
        "severity": "critical",
        "is_security_violation": True,
        "description": "Screen sharing was interrupted. Your interview has been paused.",
        "timestamp_offset_seconds": 12.0
    }, headers=cand_headers)
    assert stop_evt.status_code == 200

    blocked_resume = client.post(f"/api/v1/interviews/{session_id}/resume-secure-mode", headers=cand_headers)
    assert blocked_resume.status_code == 403

    blocked_answer = client.post("/api/v1/interviews/answer", json={
        "session_id": session_id,
        "question_id": q1["id"],
        "answer": "Trying to answer while screen sharing is disconnected."
    }, headers=cand_headers)
    assert blocked_answer.status_code == 403

    # Reconnect attempt with Chrome tab must be rejected
    bad_resume_evt = client.post(f"/api/v1/interviews/{session_id}/proctoring-events", json={
        "event_type": "screen_share_resumed",
        "severity": "info",
        "description": "Attempted tab share",
        "metadata": {"displaySurface": "browser"}
    }, headers=cand_headers)
    assert bad_resume_evt.status_code == 400

    # Valid monitor reconnect restores interview progression
    good_resume_evt = client.post(f"/api/v1/interviews/{session_id}/proctoring-events", json={
        "event_type": "screen_share_resumed",
        "severity": "info",
        "description": "Candidate reconnected Entire Screen sharing.",
        "timestamp_offset_seconds": 18.0,
        "metadata": {"displaySurface": "monitor"}
    }, headers=cand_headers)
    assert good_resume_evt.status_code == 200

    ok_resume = client.post(f"/api/v1/interviews/{session_id}/resume-secure-mode", headers=cand_headers)
    assert ok_resume.status_code == 200

    ok_answer = client.post("/api/v1/interviews/answer", json={
        "session_id": session_id,
        "question_id": q1["id"],
        "answer": "Designed scalable FastAPI services with PostgreSQL indexing, Redis caching, and Dockerized CI/CD pipelines."
    }, headers=cand_headers)
    assert ok_answer.status_code == 200

    # 8. HR Portal Proctoring Review surfaces screen-share telemetry
    hr_review = client.get(f"/api/v1/interviews/{session_id}/proctoring-review", headers=hr_headers)
    assert hr_review.status_code == 200
    summary = hr_review.json()["summary"]
    assert summary["screen_share_verified"] is True
    assert summary["screen_share_surface"] == "monitor"
    assert summary["screen_share_started_at"] is not None
    assert summary["screen_share_stopped_at"] is not None
    assert summary["screen_share_interruptions"] == 1
    assert summary["screen_share_resumptions"] == 1
