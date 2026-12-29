import uuid


def _register_org_admin(client, org_name=None, domain="acme.io"):
    tag = uuid.uuid4().hex[:6]
    email = f"admin.{tag}@{domain}"
    res = client.post("/api/v1/auth/hr/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": f"Admin {tag}",
        "organization_name": org_name or f"Org {tag}",
    })
    assert res.status_code == 201, res.text
    data = res.json()
    return data["access_token"], {"Authorization": f"Bearer {data['access_token']}"}, data["user"], email


def test_organization_team_invites_rbac_and_tenancy(client):
    # 1. Setup Org A Admin and Org B Admin (isolated tenants)
    _, hdr_a, user_a, email_a = _register_org_admin(client, org_name=f"Alpha Corp {uuid.uuid4().hex[:4]}", domain="alpha.io")
    _, hdr_b, user_b, _ = _register_org_admin(client, org_name=f"Beta Corp {uuid.uuid4().hex[:4]}", domain="beta.io")

    # Create two jobs inside Org A for scoped job-access verification
    j1 = client.post("/api/v1/jobs", json={
        "title": "Backend Engineer",
        "department": "Platform",
        "required_skills": ["Python", "FastAPI"],
        "description": "Build resilient APIs.",
    }, headers=hdr_a)
    j2 = client.post("/api/v1/jobs", json={
        "title": "ML Engineer",
        "department": "AI",
        "required_skills": ["PyTorch"],
        "description": "Build ML models.",
    }, headers=hdr_a)
    assert j1.status_code == 201 and j2.status_code == 201
    job1_id = j1.json()["id"]
    job2_id = j2.json()["id"]

    # Check initial organization details & single admin seat
    details = client.get("/api/v1/organization/details", headers=hdr_a)
    assert details.status_code == 200
    d_json = details.json()
    assert d_json["your_role"] == "admin"
    assert d_json["active_seats_count"] == 1
    assert d_json["pending_invites_count"] == 0

    team_a = client.get("/api/v1/organization/team", headers=hdr_a).json()
    assert len(team_a) == 1
    admin_member_id = team_a[0]["id"]

    # Safety guardrail: cannot downgrade or remove the last remaining ADMIN
    demote_last = client.patch(
        f"/api/v1/organization/team/{admin_member_id}/role",
        json={"role": "recruiter"},
        headers=hdr_a,
    )
    assert demote_last.status_code == 400
    remove_self = client.delete(f"/api/v1/organization/team/{admin_member_id}", headers=hdr_a)
    assert remove_self.status_code == 400

    # 2. Invite a Scoped Hiring Manager via + Invite Member
    hm_email = f"hm.{uuid.uuid4().hex[:6]}@alpha.io"
    inv_res = client.post("/api/v1/organization/invites", json={
        "email": f"  {hm_email.upper()}  ",
        "full_name": "Hannah Manager",
        "role": "hiring_manager",
        "scope": "specific_jobs",
        "scoped_job_ids": [job1_id],
    }, headers=hdr_a)
    assert inv_res.status_code == 201, inv_res.text
    inv_data = inv_res.json()
    assert inv_data["email"] == hm_email
    assert inv_data["role"] == "hiring_manager"
    assert inv_data["status"] == "pending"
    assert "invite=" in inv_data["invite_path"]
    inv_token = inv_data["token"]
    inv_id = inv_data["id"]

    # Duplicate pending invite & duplicate active member checks return 409
    dup_inv = client.post("/api/v1/organization/invites", json={
        "email": hm_email,
        "role": "recruiter",
    }, headers=hdr_a)
    assert dup_inv.status_code == 409

    dup_member = client.post("/api/v1/organization/invites", json={
        "email": email_a,
        "role": "recruiter",
    }, headers=hdr_a)
    assert dup_member.status_code == 409

    # Cross-tenant guard: Org B cannot view, resend, or revoke Org A invites
    assert client.post(f"/api/v1/organization/invites/{inv_id}/resend", headers=hdr_b).status_code == 404
    assert client.delete(f"/api/v1/organization/invites/{inv_id}", headers=hdr_b).status_code == 404

    # Resend generates fresh token
    resend_res = client.post(f"/api/v1/organization/invites/{inv_id}/resend", headers=hdr_a)
    assert resend_res.status_code == 200
    new_token = resend_res.json()["token"]
    assert new_token != inv_token

    # Invite preview & acceptance flow
    preview = client.get(f"/api/v1/auth/hr/invite-preview?token={new_token}")
    assert preview.status_code == 200
    assert preview.json()["email"] == hm_email
    assert preview.json()["assigned_role"] == "hiring_manager"

    accept_res = client.post("/api/v1/auth/hr/accept-invite", json={
        "token": new_token,
        "email": hm_email,
        "password": "Password123!",
        "full_name": "Hannah Manager",
    })
    assert accept_res.status_code == 201, accept_res.text
    hm_hdr = {"Authorization": f"Bearer {accept_res.json()['access_token']}"}
    assert accept_res.json()["user"]["organization"]["membership_role"] == "hiring_manager"

    # Consumed direct invite cannot be reused
    reuse_res = client.get(f"/api/v1/auth/hr/invite-preview?token={new_token}")
    assert reuse_res.status_code == 400

    # Verify Hiring Manager respects scoped jobs (only sees job1, blocked on job2 applicants & job creation)
    hm_jobs = client.get("/api/v1/jobs/organization/all", headers=hm_hdr).json()
    assert [j["id"] for j in hm_jobs] == [job1_id]
    assert client.get(f"/api/v1/applications/job/{job2_id}/applicants", headers=hm_hdr).status_code == 403
    assert client.post("/api/v1/jobs", json={
        "title": "Blocked Job",
        "department": "Ops",
        "required_skills": [],
        "description": "Should be denied for Hiring Manager.",
    }, headers=hm_hdr).status_code == 403

    # Non-admin blocked from managing team or share link
    assert client.post("/api/v1/organization/share-link", json={"default_role": "viewer"}, headers=hm_hdr).status_code == 403
    assert client.post("/api/v1/organization/invites", json={"email": "x@alpha.io", "role": "viewer"}, headers=hm_hdr).status_code == 403

    # 3. Shareable Invite Link lifecycle + Domain restriction + Max uses + Regenerate + Revoke
    share_res = client.post("/api/v1/organization/share-link", json={
        "default_role": "viewer",
        "expiration_preset": "7_days",
        "max_uses": 2,
        "domain_restriction_enabled": True,
        "allowed_domain": "alpha.io",
    }, headers=hdr_a)
    assert share_res.status_code == 200
    share_token = share_res.json()["link"]["token"]

    # Wrong email domain rejected (403)
    bad_dom = client.post("/api/v1/auth/hr/accept-invite", json={
        "token": share_token,
        "email": f"outsider.{uuid.uuid4().hex[:4]}@gmail.com",
        "password": "Password123!",
        "full_name": "Outsider User",
    })
    assert bad_dom.status_code == 403

    # Allowed domain accepted (201) -> Viewer
    viewer_email = f"viewer.{uuid.uuid4().hex[:5]}@alpha.io"
    good_dom = client.post("/api/v1/auth/hr/accept-invite", json={
        "token": share_token,
        "email": viewer_email,
        "password": "Password123!",
        "full_name": "Vera Viewer",
    })
    assert good_dom.status_code == 201
    assert good_dom.json()["user"]["organization"]["membership_role"] == "viewer"
    viewer_hdr = {"Authorization": f"Bearer {good_dom.json()['access_token']}"}
    assert client.get(f"/api/v1/applications/job/{job1_id}/applicants", headers=viewer_hdr).status_code == 403

    # Regenerate invalidates previous token immediately
    regen = client.post("/api/v1/organization/share-link/regenerate", headers=hdr_a)
    assert regen.status_code == 200
    regen_token = regen.json()["link"]["token"]
    assert regen_token != share_token
    assert client.get(f"/api/v1/auth/hr/invite-preview?token={share_token}").status_code == 400
    assert client.get(f"/api/v1/auth/hr/invite-preview?token={regen_token}").status_code == 200

    # Revoke deactivates current share link immediately
    assert client.delete("/api/v1/organization/share-link", headers=hdr_a).status_code == 200
    assert client.get(f"/api/v1/auth/hr/invite-preview?token={regen_token}").status_code == 400

    # 4. Change role & remove member & verify seat count updates cleanly
    team_now = client.get("/api/v1/organization/team", headers=hdr_a).json()
    assert len(team_now) == 3
    hm_member = next(m for m in team_now if m["email"] == hm_email)
    upd_role = client.patch(
        f"/api/v1/organization/team/{hm_member['id']}/role",
        json={"role": "recruiter"},
        headers=hdr_a,
    )
    assert upd_role.status_code == 200
    assert upd_role.json()["role"] == "recruiter"

    # Candidate now applies to job1; Recruiter can create job + view candidates, but cannot make final decisions
    cand_email = f"cand.{uuid.uuid4().hex[:6]}@example.com"
    cand_tok = client.post("/api/v1/auth/candidate/register", json={
        "email": cand_email,
        "password": "Password123!",
        "full_name": "Sam Applicant",
    }).json()["access_token"]
    app_id = client.post(
        "/api/v1/applications",
        json={"job_id": job1_id},
        headers={"Authorization": f"Bearer {cand_tok}"},
    ).json()["id"]
    dec_denied = client.post(
        f"/api/v1/decisions/applications/{app_id}/accept",
        json={"notes": "Recruiter should not override HR decision authority."},
        headers=hm_hdr,
    )
    assert dec_denied.status_code == 403

    # Admin removes viewer member -> seat count drops from 3 to 2
    viewer_member = next(m for m in team_now if m["email"] == viewer_email)
    del_res = client.delete(f"/api/v1/organization/team/{viewer_member['id']}", headers=hdr_a)
    assert del_res.status_code == 200
    assert del_res.json()["active_seats_count"] == 2

    # Pending invite revoke test
    pend = client.post("/api/v1/organization/invites", json={
        "email": f"temp.{uuid.uuid4().hex[:5]}@alpha.io",
        "role": "interviewer",
    }, headers=hdr_a).json()
    assert client.delete(f"/api/v1/organization/invites/{pend['id']}", headers=hdr_a).status_code == 200
    remaining_pending = client.get("/api/v1/organization/invites?invite_status=pending", headers=hdr_a).json()
    assert all(i["id"] != pend["id"] for i in remaining_pending)

    # 5. Self-demotion lockout guard even when 2 admins exist & analytics/audit RBAC
    promote_hm = client.patch(
        f"/api/v1/organization/team/{hm_member['id']}/role",
        json={"role": "admin"},
        headers=hdr_a,
    )
    assert promote_hm.status_code == 200
    self_demote = client.patch(
        f"/api/v1/organization/team/{admin_member_id}/role",
        json={"role": "interviewer"},
        headers=hdr_a,
    )
    assert self_demote.status_code == 400
    assert "cannot downgrade your own" in self_demote.json()["detail"].lower()

    # Demote hm_member to interviewer and verify analytics/audit blocks interviewer (403)
    assert client.patch(
        f"/api/v1/organization/team/{hm_member['id']}/role",
        json={"role": "interviewer"},
        headers=hdr_a,
    ).status_code == 200
    assert client.get("/api/v1/analytics/metrics", headers=hm_hdr).status_code == 403
    assert client.get("/api/v1/hr/audit-trail", headers=hm_hdr).status_code == 403

    # 6. Dynamic entitlements calculation & Organization Activity human-readable feed
    det_after = client.get("/api/v1/organization/details", headers=hdr_a).json()
    assert det_after["active_jobs_used"] == 2
    assert det_after["active_jobs_remaining"] == det_after["active_jobs_limit"] - 2
    assert det_after["active_seats_count"] == 2
    assert det_after["seat_limit"] >= 15
    assert det_after["available_seats_count"] == det_after["seat_limit"] - 2

    act_a = client.get("/api/v1/organization/activity", headers=hdr_a)
    assert act_a.status_code == 200
    events_a = act_a.json()
    assert any(e["action"] == "ORG_MEMBER_INVITED" for e in events_a)
    assert all(hm_email not in e["target_member"] or "@" in e["target_member"] for e in events_a)
    # Cross-tenant activity isolation: Org B must not see Org A events
    events_b = client.get("/api/v1/organization/activity", headers=hdr_b).json()
    assert all(hm_email not in (e.get("target_member") or "") for e in events_b)


def test_sarah_jenkins_primary_admin_restoration_and_zero_quota_guard(client):
    from app.core.database import SessionLocal
    from app.models.models import Organization, OrganizationMembership, User
    from app.services.seed_service import ensure_primary_hr_admin
    from app.api.v1.organization import _compute_usage_entitlements

    # Login as Sarah Jenkins and verify ADMIN role on Global Tech Solutions
    login_res = client.post("/api/v1/auth/hr/login", json={
        "email": "hr@smartrecruit.io",
        "password": "recruiter123",
    })
    assert login_res.status_code == 200
    user_payload = login_res.json()["user"]
    assert user_payload["organization"]["slug"] == "global-tech"
    assert user_payload["organization"]["membership_role"] == "admin"

    # Simulate accidental downgrade in DB and confirm idempotent restore fixes + logs AuditEvent
    db = SessionLocal()
    try:
        sarah = db.query(User).filter(User.email == "hr@smartrecruit.io").first()
        org = db.query(Organization).filter(Organization.slug == "global-tech").first()
        mem = db.query(OrganizationMembership).filter(
            OrganizationMembership.user_id == sarah.id,
            OrganizationMembership.organization_id == org.id,
        ).first()
        mem.role = "interviewer"
        db.commit()

        assert ensure_primary_hr_admin(db) is True
        db.refresh(mem)
        assert mem.role == "admin"

        # Zero-quota division-by-zero protection check (pure object check without mutating persisted org)
        mock_org = Organization(
            id=org.id,
            name="Zero Quota Test",
            slug="zero-quota",
            plan="starter",
            active_jobs_limit=0,
            monthly_interview_allowance=0,
            seat_limit=5,
        )
        ent = _compute_usage_entitlements(db, mock_org)
        assert ent["active_jobs_pct"] == 0.0
        assert ent["monthly_interviews_pct"] == 0.0
        assert ent["active_jobs_remaining"] == 0
    finally:
        db.close()
