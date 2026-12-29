import uuid
import pytest

def test_health_check(client):
    res = client.get("/")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "online"
    assert "End-to-End" in data["product"]

def test_candidate_registration_and_login(client):
    unique_email = f"test.candidate.{uuid.uuid4().hex[:6]}@example.com"
    reg_res = client.post("/api/v1/auth/candidate/register", json={
        "email": unique_email,
        "password": "SecurePassword123!",
        "full_name": "Test Candidate",
        "phone": "+1-555-0199"
    })
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert "access_token" in reg_data
    assert reg_data["user"]["role"] == "candidate"

    # Login with newly registered candidate
    login_res = client.post("/api/v1/auth/candidate/login", json={
        "email": unique_email,
        "password": "SecurePassword123!"
    })
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()

def test_hr_registration_and_login(client):
    unique_email = f"test.hr.{uuid.uuid4().hex[:6]}@example.com"
    reg_res = client.post("/api/v1/auth/hr/register", json={
        "email": unique_email,
        "password": "SecurePassword123!",
        "full_name": "Test HR Lead",
        "organization_name": "Apex Innovations"
    })
    assert reg_res.status_code == 201
    data = reg_res.json()
    assert data["user"]["role"] == "hr"
    assert "organization" in data["user"]

    # Login HR
    login_res = client.post("/api/v1/auth/hr/login", json={
        "email": unique_email,
        "password": "SecurePassword123!"
    })
    assert login_res.status_code == 200
    assert login_res.json()["user"]["role"] == "hr"

def test_cross_portal_login_rejection(client):
    # Candidate trying to log in at HR endpoint
    res = client.post("/api/v1/auth/hr/login", json={
        "email": "alex.chen@example.com",
        "password": "candidate123"
    })
    assert res.status_code == 403
    assert "Candidate privileges" in res.json()["detail"]

    # HR trying to log in at Candidate endpoint
    res2 = client.post("/api/v1/auth/candidate/login", json={
        "email": "hr@smartrecruit.io",
        "password": "recruiter123"
    })
    assert res2.status_code == 403
    assert "HR Recruiter" in res2.json()["detail"]

def test_demo_candidate_accounts_and_email_normalization(client):
    from app.core.database import SessionLocal
    from app.models.models import User

    for demo_email in [
        "alex.chen@example.com",
        "elena.rostova@example.com",
        "marcus.vance@example.com",
    ]:
        res = client.post("/api/v1/auth/candidate/login", json={
            "email": f"  {demo_email.upper()}  ",
            "password": "candidate123"
        })
        assert res.status_code == 200
        data = res.json()
        assert data["user"]["email"] == demo_email
        assert data["user"]["role"] == "candidate"
        token = data["access_token"]

        # Verify persistent session /auth/me & sample data endpoints
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
        assert client.get("/api/v1/candidate/profile", headers=headers).status_code == 200
        assert client.get("/api/v1/candidate/resumes", headers=headers).status_code == 200
        assert client.get("/api/v1/applications/candidate/all", headers=headers).status_code == 200
        assert client.get("/api/v1/reports/candidate/all", headers=headers).status_code == 200
        assert client.get("/api/v1/candidate/activities", headers=headers).status_code == 200

        # Demo candidates must never obtain HR access
        assert client.get("/api/v1/hr/jobs", headers=headers).status_code == 403

        # Logout confirmation endpoint
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200

        # Repeated login does not duplicate user rows
        res_repeat = client.post("/api/v1/auth/candidate/login", json={
            "email": demo_email,
            "password": "candidate123"
        })
        assert res_repeat.status_code == 200
        db = SessionLocal()
        try:
            assert db.query(User).filter(User.email == demo_email).count() == 1
        finally:
            db.close()

def test_invalid_candidate_credentials_and_unregistered_email(client):
    # Wrong password on valid demo account
    bad_pw = client.post("/api/v1/auth/candidate/login", json={
        "email": "alex.chen@example.com",
        "password": "wrong-password"
    })
    assert bad_pw.status_code == 401
    assert bad_pw.json()["detail"] == "Incorrect candidate email or password"

    # Unregistered email (e.g. unconfigured demo@interviewai360.com)
    unregistered = client.post("/api/v1/auth/candidate/login", json={
        "email": "demo@interviewai360.com",
        "password": "candidate123"
    })
    assert unregistered.status_code == 401
    assert unregistered.json()["detail"] == "Incorrect candidate email or password"


def test_production_jwt_secret_guard():
    from app.core.config import _resolve_runtime_secret

    for bad_secret in [
        "",
        "change-me",
        "smart-recruit-production-grade-jwt-secret-key-2026-secure",
        "too-short-secret",
    ]:
        with pytest.raises(RuntimeError):
            _resolve_runtime_secret("production", bad_secret)

    valid = _resolve_runtime_secret("production", "x" * 40)
    assert valid == "x" * 40


def test_transcribe_endpoint_real_wav_and_error_handling(client):
    import io
    import wave

    login_res = client.post("/api/v1/auth/candidate/login", json={
        "email": "alex.chen@example.com",
        "password": "candidate123"
    })
    assert login_res.status_code == 200
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    # 1. Empty upload -> HTTP 400
    empty_res = client.post(
        "/api/v1/interviews/transcribe",
        headers=headers,
        files={"file": ("empty.webm", b"", "audio/webm")},
    )
    assert empty_res.status_code == 400

    # 2. Corrupt audio payload -> HTTP 422 (explicit decode error)
    bad_res = client.post(
        "/api/v1/interviews/transcribe",
        headers=headers,
        files={"file": ("corrupt.webm", b"not-valid-audio-data", "audio/webm")},
    )
    assert bad_res.status_code == 422
    assert "detail" in bad_res.json()

    # 3. Valid 16 kHz mono PCM WAV -> HTTP 200 via PyAV + Faster-Whisper
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 16000)
    ok_res = client.post(
        "/api/v1/interviews/transcribe",
        headers=headers,
        files={"file": ("silence.wav", buf.getvalue(), "audio/wav")},
    )
    assert ok_res.status_code == 200
    assert "transcript" in ok_res.json()


def test_demo_hr_account_and_email_normalization(client):
    res = client.post("/api/v1/auth/hr/login", json={
        "email": "  HR@SMARTRECRUIT.IO  ",
        "password": "recruiter123"
    })
    assert res.status_code == 200
    data = res.json()
    assert data["user"]["email"] == "hr@smartrecruit.io"
    assert data["user"]["role"] == "hr"
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
    assert client.get("/api/v1/hr/jobs", headers=headers).status_code == 200

    bad = client.post("/api/v1/auth/hr/login", json={
        "email": "hr@smartrecruit.io",
        "password": "wrong-password"
    })
    assert bad.status_code == 401
    assert bad.json()["detail"] == "Incorrect HR recruiter email or password"
