import secrets
import threading
from datetime import datetime, timedelta, timezone
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import (
    get_db,
    require_hr,
    get_current_hr_membership,
    require_org_admin,
)
from app.core.rubric import (
    ORG_RBAC_MATRIX,
    VALID_ORG_ROLES,
    normalize_org_role,
    get_org_role_spec,
    get_org_seat_limit,
)
from app.models.models import (
    Organization,
    OrganizationMembership,
    OrganizationMemberAccess,
    OrganizationInvitation,
    OrganizationInviteLink,
    Job,
    Application,
    InterviewSession,
    AuditEvent,
    User,
)
from app.schemas.schemas import (
    InviteMemberRequest,
    MemberRoleUpdateRequest,
    MemberAccessUpdateRequest,
    ShareLinkConfigRequest,
)
from app.services.notification_service import record_audit_log
from app.services.audit_service import resolve_action_meta, ROLE_DESIGNATION_MAP

router = APIRouter(prefix="/organization", tags=["Organization & Tenancy"])

# Per-organization mutex protecting concurrent admin role downgrades/removals
_org_mutation_locks: Dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def _get_org_lock(organization_id: str) -> threading.Lock:
    with _locks_guard:
        if organization_id not in _org_mutation_locks:
            _org_mutation_locks[organization_id] = threading.Lock()
        return _org_mutation_locks[organization_id]


EXPIRATION_PRESET_DAYS = {
    "24_hours": timedelta(hours=24),
    "7_days": timedelta(days=7),
    "30_days": timedelta(days=30),
    "never": None,
}


def _to_utc_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_expiry(preset: str) -> Optional[datetime]:
    cleaned = (preset or "7_days").strip().lower()
    if cleaned not in EXPIRATION_PRESET_DAYS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid expiration preset '{preset}'. Choose 24_hours, 7_days, 30_days, or never.",
        )
    delta = EXPIRATION_PRESET_DAYS[cleaned]
    return (datetime.now(timezone.utc) + delta) if delta is not None else None


def _validate_role_strict(raw_role: str) -> str:
    cleaned = (raw_role or "").strip().lower().replace("-", "_").replace(" ", "_")
    if cleaned not in VALID_ORG_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role '{raw_role}'. Must be one of: {', '.join(VALID_ORG_ROLES)}.",
        )
    return cleaned


def _validate_scope_and_jobs(
    db: Session, organization_id: str, scope: str, job_ids: List[str]
) -> tuple[str, List[str]]:
    cleaned_scope = (scope or "all_jobs").strip().lower()
    if cleaned_scope not in {"all_jobs", "specific_jobs"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job scope must be either 'all_jobs' or 'specific_jobs'.",
        )
    if cleaned_scope == "all_jobs":
        return "all_jobs", []

    deduped = list(dict.fromkeys(jid.strip() for jid in (job_ids or []) if jid and jid.strip()))
    if not deduped:
        return "specific_jobs", []

    found_jobs = (
        db.query(Job.id)
        .filter(Job.organization_id == organization_id, Job.id.in_(deduped))
        .all()
    )
    valid_ids = {row[0] for row in found_jobs}
    missing = [jid for jid in deduped if jid not in valid_ids]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="One or more selected jobs do not belong to your organization.",
        )
    return "specific_jobs", deduped


def _expire_stale_invites(db: Session, organization_id: str) -> None:
    now = datetime.now(timezone.utc)
    pending_invites = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.organization_id == organization_id,
            OrganizationInvitation.status == "pending",
        )
        .all()
    )
    changed = False
    for inv in pending_invites:
        exp = _to_utc_aware(inv.expires_at)
        if exp and exp < now:
            inv.status = "expired"
            changed = True
    if changed:
        db.commit()


def _serialize_member(
    m: OrganizationMembership,
    current_user_id: str,
    job_title_map: Dict[str, str],
) -> Dict[str, Any]:
    norm_role = normalize_org_role(m.role)
    spec = get_org_role_spec(norm_role)
    access = m.access_scope
    scope = access.scope if access else "all_jobs"
    scoped_ids = [
        jid for jid in (access.scoped_job_ids or []) if jid in job_title_map
    ] if (access and scope == "specific_jobs") else []
    last_active = (
        access.last_active_at
        if access and access.last_active_at
        else (m.user.updated_at or m.created_at)
    )
    return {
        "id": m.id,
        "user_id": m.user.id,
        "full_name": m.user.full_name,
        "email": m.user.email,
        "role": norm_role,
        "role_label": spec["label"],
        "role_title": spec["title"],
        "status": "active",
        "scope": scope,
        "scoped_job_ids": scoped_ids,
        "scoped_jobs": [{"id": jid, "title": job_title_map[jid]} for jid in scoped_ids],
        "joined_at": m.created_at,
        "last_active_at": last_active,
        "is_current_user": m.user_id == current_user_id,
    }


def _serialize_invite(
    inv: OrganizationInvitation,
    include_token: bool,
    inviter_map: Dict[str, str],
    job_title_map: Dict[str, str],
) -> Dict[str, Any]:
    norm_role = normalize_org_role(inv.role)
    spec = get_org_role_spec(norm_role)
    scoped_ids = [
        jid for jid in (inv.scoped_job_ids or []) if jid in job_title_map
    ] if inv.scope == "specific_jobs" else []
    payload: Dict[str, Any] = {
        "id": inv.id,
        "organization_id": inv.organization_id,
        "tenant_id": inv.organization_id,
        "email": inv.email,
        "full_name": inv.full_name,
        "role": norm_role,
        "role_label": spec["label"],
        "role_title": spec["title"],
        "scope": inv.scope,
        "scoped_job_ids": scoped_ids,
        "scoped_jobs": [{"id": jid, "title": job_title_map[jid]} for jid in scoped_ids],
        "status": inv.status,
        "expires_at": inv.expires_at,
        "max_uses": inv.max_uses,
        "uses_count": inv.uses_count,
        "invited_by": inv.invited_by,
        "invited_by_name": inviter_map.get(inv.invited_by, "Organization Admin") if inv.invited_by else "System",
        "created_at": inv.created_at,
        "accepted_at": inv.accepted_at,
    }
    if include_token:
        payload["token"] = inv.token
        payload["invite_path"] = f"/hr/register?invite={inv.token}"
    return payload


def _serialize_share_link(link: OrganizationInviteLink) -> Dict[str, Any]:
    norm_role = normalize_org_role(link.default_role)
    spec = get_org_role_spec(norm_role)
    return {
        "id": link.id,
        "organization_id": link.organization_id,
        "tenant_id": link.organization_id,
        "token": link.token,
        "invite_path": f"/hr/register?join={link.token}",
        "default_role": norm_role,
        "default_role_label": spec["label"],
        "expiration_preset": link.expiration_preset,
        "expires_at": link.expires_at,
        "max_uses": link.max_uses,
        "uses_count": link.uses_count,
        "domain_restriction_enabled": link.domain_restriction_enabled,
        "allowed_domain": link.allowed_domain,
        "is_active": link.is_active,
        "created_at": link.created_at,
    }


def _default_org_domain(org: Organization, user: User) -> str:
    if org.website:
        host = org.website.replace("https://", "").replace("http://", "").split("/")[0].strip().lower()
        if host.startswith("www."):
            host = host[4:]
        if "." in host:
            return host
    if "@" in (user.email or ""):
        return user.email.split("@", 1)[1].strip().lower()
    return "smartrecruit.io"


def _compute_usage_entitlements(db: Session, org: Organization) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    if now.month == 12:
        month_end = datetime(now.year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        month_end = datetime(now.year, now.month + 1, 1, tzinfo=timezone.utc)

    # SQLite stores naive timestamps in existing tables; compare naive UTC consistently on SQLite
    is_sqlite = str(db.bind.url).startswith("sqlite") if db.bind else True
    p_start = month_start.replace(tzinfo=None) if is_sqlite else month_start
    p_end = month_end.replace(tzinfo=None) if is_sqlite else month_end

    # 1. Active Job Postings Allowance (strictly tenant-isolated)
    jobs_limit = max(0, int(org.active_jobs_limit or 0))
    jobs_used = (
        db.query(Job)
        .filter(
            Job.organization_id == org.id,
            Job.status.in_(["published", "draft"]),
        )
        .count()
    )
    jobs_remaining = max(0, jobs_limit - jobs_used)
    jobs_pct = round(min(100.0, (jobs_used / jobs_limit) * 100.0), 1) if jobs_limit > 0 else 0.0

    # 2. Monthly AI Interview Quota (current UTC billing month, tenant-isolated)
    iv_quota = max(0, int(org.monthly_interview_allowance or 0))
    iv_used = (
        db.query(InterviewSession)
        .join(Application, InterviewSession.application_id == Application.id)
        .join(Job, Application.job_id == Job.id)
        .filter(
            Job.organization_id == org.id,
            InterviewSession.started_at >= p_start,
            InterviewSession.started_at < p_end,
        )
        .count()
    )
    iv_remaining = max(0, iv_quota - iv_used)
    iv_pct = round(min(100.0, (iv_used / iv_quota) * 100.0), 1) if iv_quota > 0 else 0.0

    # 3. Seat Allocation
    seat_limit = get_org_seat_limit(org.plan, org.seat_limit)
    active_seats = (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.organization_id == org.id)
        .count()
    )
    pending_invites = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.organization_id == org.id,
            OrganizationInvitation.status == "pending",
        )
        .count()
    )
    available_seats = max(0, seat_limit - active_seats - pending_invites)
    seats_pct = round(min(100.0, (active_seats / seat_limit) * 100.0), 1) if seat_limit > 0 else 0.0

    last_day = month_end - timedelta(seconds=1)
    period_label = f"{month_start.strftime('%b %d')} – {last_day.strftime('%b %d, %Y')}"

    return {
        "active_jobs_limit": jobs_limit,
        "active_jobs_used": jobs_used,
        "active_jobs_remaining": jobs_remaining,
        "active_jobs_pct": jobs_pct,
        "monthly_interview_allowance": iv_quota,
        "monthly_interviews_used": iv_used,
        "monthly_interviews_remaining": iv_remaining,
        "monthly_interviews_pct": iv_pct,
        "billing_period_start": month_start.isoformat(),
        "billing_period_end": last_day.isoformat(),
        "billing_period_label": period_label,
        "seat_limit": seat_limit,
        "active_seats_count": active_seats,
        "pending_invites_count": pending_invites,
        "available_seats_count": available_seats,
        "seats_pct": seats_pct,
    }


@router.get("/details")
def get_organization_details(
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(get_current_hr_membership),
    db: Session = Depends(get_db),
):
    org = membership.organization
    _expire_stale_invites(db, org.id)
    your_role = normalize_org_role(membership.role)
    your_spec = get_org_role_spec(your_role)
    access = membership.access_scope
    entitlements = _compute_usage_entitlements(db, org)
    return {
        "id": org.id,
        "name": org.name,
        "slug": org.slug,
        "logo_url": org.logo_url,
        "website": org.website,
        "plan": org.plan,
        "created_at": org.created_at,
        "your_role": your_role,
        "your_role_label": your_spec["label"],
        "your_capabilities": your_spec["capabilities"],
        "your_membership_id": membership.id,
        "your_job_scope": access.scope if access else "all_jobs",
        "default_allowed_domain": _default_org_domain(org, hr_user),
        "rbac_roles": list(ORG_RBAC_MATRIX.values()),
        **entitlements,
    }


@router.get("/team")
def get_organization_team(
    search: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(get_current_hr_membership),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id
    members = (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.organization_id == org_id)
        .order_by(OrganizationMembership.created_at.asc())
        .all()
    )
    org_jobs = db.query(Job.id, Job.title).filter(Job.organization_id == org_id).all()
    job_title_map = {jid: title for jid, title in org_jobs}

    q = (search or "").strip().lower()
    role_filter = (role or "").strip().lower()
    if role_filter in {"all", ""}:
        role_filter = ""

    serialized = []
    for m in members:
        if not m.user:
            continue
        item = _serialize_member(m, hr_user.id, job_title_map)
        if q and q not in (item["full_name"] or "").lower() and q not in (item["email"] or "").lower():
            continue
        if role_filter and item["role"] != normalize_org_role(role_filter):
            continue
        serialized.append(item)
    return serialized


@router.get("/invites")
def list_organization_invites(
    search: Optional[str] = Query(None),
    role: Optional[str] = Query(None),
    invite_status: Optional[str] = Query("pending"),
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(get_current_hr_membership),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id
    _expire_stale_invites(db, org_id)
    include_token = normalize_org_role(membership.role) == "admin"

    query = db.query(OrganizationInvitation).filter(
        OrganizationInvitation.organization_id == org_id
    )
    cleaned_status = (invite_status or "pending").strip().lower()
    if cleaned_status != "all":
        query = query.filter(OrganizationInvitation.status == cleaned_status)

    invites = query.order_by(OrganizationInvitation.created_at.desc()).all()

    inviter_ids = {inv.invited_by for inv in invites if inv.invited_by}
    inviter_map: Dict[str, str] = {}
    if inviter_ids:
        for u in db.query(User.id, User.full_name).filter(User.id.in_(inviter_ids)).all():
            inviter_map[u[0]] = u[1]

    org_jobs = db.query(Job.id, Job.title).filter(Job.organization_id == org_id).all()
    job_title_map = {jid: title for jid, title in org_jobs}

    q = (search or "").strip().lower()
    role_filter = (role or "").strip().lower()
    if role_filter in {"all", ""}:
        role_filter = ""

    results = []
    for inv in invites:
        item = _serialize_invite(inv, include_token, inviter_map, job_title_map)
        if q and q not in (item.get("full_name") or "").lower() and q not in item["email"].lower():
            continue
        if role_filter and item["role"] != normalize_org_role(role_filter):
            continue
        results.append(item)
    return results


@router.get("/activity")
def list_organization_activity(
    limit: int = Query(25, ge=1, le=100),
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(get_current_hr_membership),
    db: Session = Depends(get_db),
):
    """
    Returns recent tenant-isolated organization, team, RBAC, entitlement, and job audit activity
    with human-readable actor and target labels rather than raw database UUIDs.
    """
    org_id = membership.organization_id
    events = (
        db.query(AuditEvent)
        .filter(
            AuditEvent.organization_id == org_id,
            AuditEvent.action.in_([
                "ORG_MEMBER_INVITED",
                "ORG_INVITE_RESENT",
                "ORG_INVITE_REVOKED",
                "ORG_INVITE_ACCEPTED",
                "ORG_MEMBER_ROLE_UPDATED",
                "ORG_MEMBER_ACCESS_UPDATED",
                "ORG_MEMBER_REMOVED",
                "ORG_SHARE_LINK_UPDATED",
                "ORG_SHARE_LINK_REGENERATED",
                "ORG_SHARE_LINK_REVOKED",
                "ORG_ADMIN_ROLE_RESTORED",
                "ORG_ENTITLEMENTS_UPDATED",
                "HR_REGISTERED",
                "JOB_CREATED",
                "JOB_UPDATED",
                "JOB_DELETED",
            ]),
        )
        .order_by(AuditEvent.created_at.desc())
        .limit(limit)
        .all()
    )

    actor_ids = {ev.actor_id for ev in events if ev.actor_id}
    target_user_ids = {
        (ev.details_json or {}).get("target_user_id") or (ev.details_json or {}).get("removed_user_id")
        for ev in events
        if (ev.details_json or {}).get("target_user_id") or (ev.details_json or {}).get("removed_user_id")
    }
    lookup_ids = {uid for uid in (actor_ids | target_user_ids) if uid}
    user_map: Dict[str, tuple[str, str]] = {}
    if lookup_ids:
        for uid, fname, uemail in db.query(User.id, User.full_name, User.email).filter(User.id.in_(lookup_ids)).all():
            user_map[uid] = (fname, uemail)

    items = []
    for ev in events:
        det = ev.details_json or {}
        meta = resolve_action_meta(ev.action)
        if ev.actor_id and ev.actor_id in user_map:
            actor_name = user_map[ev.actor_id][0]
        elif ev.actor_role == "system":
            actor_name = "System Policy Guard"
        else:
            actor_name = "Organization Admin"

        norm_actor_role = normalize_org_role(ev.actor_role) if ev.actor_role not in {"system", "hr"} else ev.actor_role
        actor_designation = ROLE_DESIGNATION_MAP.get(norm_actor_role, "System Compliance" if ev.actor_role == "system" else "Recruiter Admin")

        t_uid = det.get("target_user_id") or det.get("removed_user_id")
        target_name = det.get("target_name") or det.get("full_name") or (user_map[t_uid][0] if t_uid in user_map else None)
        target_email = det.get("target_email") or det.get("removed_email") or det.get("email") or (user_map[t_uid][1] if t_uid in user_map else None)
        target_display = (
            f"{target_name} ({target_email})" if (target_name and target_email and target_name != target_email)
            else (target_email or target_name or det.get("title") or det.get("organization") or "Workspace Settings")
        )

        detail_parts = []
        if ev.action == "ORG_MEMBER_ROLE_UPDATED":
            detail_parts.append(f"Role changed from {str(det.get('previous_role', '')).upper()} to {str(det.get('new_role', '')).upper()}")
        elif ev.action == "ORG_ADMIN_ROLE_RESTORED":
            detail_parts.append(f"Restored from {str(det.get('previous_role', '')).upper()} to ADMIN")
        elif ev.action == "ORG_MEMBER_ACCESS_UPDATED":
            sc = det.get("scope", "all_jobs")
            detail_parts.append(
                "All Organization Jobs" if sc == "all_jobs" else f"Restricted to {det.get('scoped_job_count', 0)} job posting(s)"
            )
        elif ev.action in {"ORG_MEMBER_INVITED", "ORG_INVITE_RESENT"}:
            detail_parts.append(f"Role: {str(det.get('role', 'recruiter')).upper()}")
        elif ev.action == "ORG_INVITE_ACCEPTED":
            detail_parts.append(f"Joined as {str(det.get('role', 'recruiter')).upper()} via {det.get('invite_type', 'invite')}")
        elif ev.action in {"ORG_SHARE_LINK_UPDATED", "ORG_SHARE_LINK_REGENERATED"}:
            detail_parts.append(f"Default role: {str(det.get('default_role', 'recruiter')).upper()} • Expiry: {det.get('expiration_preset', '7_days')}")
        elif ev.action in {"JOB_CREATED", "JOB_UPDATED", "JOB_DELETED"}:
            detail_parts.append(f"Job: {det.get('title', 'Posting')}")
        elif ev.action == "ORG_INVITE_REVOKED":
            detail_parts.append("Pending invitation cancelled")
        elif ev.action == "ORG_MEMBER_REMOVED":
            detail_parts.append("Seat revoked from organization")
        elif ev.action == "ORG_SHARE_LINK_REVOKED":
            detail_parts.append("Shared onboarding link disabled")

        items.append({
            "id": ev.id,
            "action": ev.action,
            "action_title": meta["title"],
            "actor_name": actor_name,
            "actor_designation": actor_designation,
            "target_member": target_display,
            "details": " • ".join(detail_parts) if detail_parts else meta["category_display"],
            "created_at": ev.created_at,
        })
    return items


@router.post("/invites", status_code=status.HTTP_201_CREATED)
def invite_team_member(
    payload: InviteMemberRequest,
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    org = membership.organization
    org_id = org.id
    _expire_stale_invites(db, org_id)

    clean_email = str(payload.email).strip().lower()
    assigned_role = _validate_role_strict(payload.role)
    scope, scoped_job_ids = _validate_scope_and_jobs(db, org_id, payload.scope, payload.scoped_job_ids)

    seat_limit = get_org_seat_limit(org.plan, org.seat_limit)
    active_seats = db.query(OrganizationMembership).filter(OrganizationMembership.organization_id == org_id).count()
    pending_invites = db.query(OrganizationInvitation).filter(
        OrganizationInvitation.organization_id == org_id,
        OrganizationInvitation.status == "pending",
    ).count()
    if seat_limit > 0 and (active_seats + pending_invites) >= seat_limit:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Organization seat limit ({seat_limit}) reached. Revoke pending invites or remove inactive seats first.",
        )

    existing_member = (
        db.query(OrganizationMembership)
        .join(User, OrganizationMembership.user_id == User.id)
        .filter(
            OrganizationMembership.organization_id == org_id,
            User.email == clean_email,
        )
        .first()
    )
    if existing_member:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{clean_email} is already an active member of this organization.",
        )

    existing_invite = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.organization_id == org_id,
            OrganizationInvitation.email == clean_email,
            OrganizationInvitation.status == "pending",
        )
        .first()
    )
    if existing_invite:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A pending invitation already exists for {clean_email}.",
        )

    token = secrets.token_urlsafe(32)
    full_name_clean = payload.full_name.strip() if payload.full_name and payload.full_name.strip() else None
    invite = OrganizationInvitation(
        organization_id=org_id,
        email=clean_email,
        full_name=full_name_clean,
        role=assigned_role,
        scope=scope,
        scoped_job_ids=scoped_job_ids,
        token=token,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        max_uses=1,
        uses_count=0,
        status="pending",
        invited_by=hr_user.id,
    )
    db.add(invite)
    db.commit()
    db.refresh(invite)

    record_audit_log(
        db=db,
        organization_id=org_id,
        actor_id=hr_user.id,
        actor_role=normalize_org_role(membership.role),
        action="ORG_MEMBER_INVITED",
        resource_type="organization_invite",
        resource_id=invite.id,
        details_json={"email": clean_email, "full_name": full_name_clean, "role": assigned_role, "scope": scope},
    )

    org_jobs = db.query(Job.id, Job.title).filter(Job.organization_id == org_id).all()
    job_title_map = {jid: title for jid, title in org_jobs}
    return _serialize_invite(
        invite,
        include_token=True,
        inviter_map={hr_user.id: hr_user.full_name},
        job_title_map=job_title_map,
    )


@router.post("/invites/{invite_id}/resend")
def resend_organization_invite(
    invite_id: str,
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id
    invite = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.id == invite_id,
            OrganizationInvitation.organization_id == org_id,
        )
        .first()
    )
    if not invite:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found.")
    if invite.status == "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot resend an already accepted invitation.")

    invite.token = secrets.token_urlsafe(32)
    invite.status = "pending"
    invite.expires_at = datetime.now(timezone.utc) + timedelta(days=7)
    db.commit()
    db.refresh(invite)

    record_audit_log(
        db=db,
        organization_id=org_id,
        actor_id=hr_user.id,
        actor_role=normalize_org_role(membership.role),
        action="ORG_INVITE_RESENT",
        resource_type="organization_invite",
        resource_id=invite.id,
        details_json={"email": invite.email, "full_name": invite.full_name, "role": invite.role},
    )

    org_jobs = db.query(Job.id, Job.title).filter(Job.organization_id == org_id).all()
    job_title_map = {jid: title for jid, title in org_jobs}
    return _serialize_invite(
        invite,
        include_token=True,
        inviter_map={hr_user.id: hr_user.full_name},
        job_title_map=job_title_map,
    )


@router.delete("/invites/{invite_id}")
def revoke_organization_invite(
    invite_id: str,
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id
    invite = (
        db.query(OrganizationInvitation)
        .filter(
            OrganizationInvitation.id == invite_id,
            OrganizationInvitation.organization_id == org_id,
        )
        .first()
    )
    if not invite:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invitation not found.")
    if invite.status == "accepted":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot revoke an already accepted invitation.")

    invite.status = "revoked"
    db.commit()

    record_audit_log(
        db=db,
        organization_id=org_id,
        actor_id=hr_user.id,
        actor_role=normalize_org_role(membership.role),
        action="ORG_INVITE_REVOKED",
        resource_type="organization_invite",
        resource_id=invite.id,
        details_json={"email": invite.email, "full_name": invite.full_name},
    )
    return {"message": f"Invitation for {invite.email} revoked.", "id": invite.id}


@router.patch("/team/{member_id}/role")
def update_member_role(
    member_id: str,
    payload: MemberRoleUpdateRequest,
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id
    new_role = _validate_role_strict(payload.role)

    with _get_org_lock(org_id):
        db.expire_all()
        query = db.query(OrganizationMembership).filter(OrganizationMembership.organization_id == org_id)
        if db.bind and not str(db.bind.url).startswith("sqlite"):
            query = query.with_for_update()
        org_members = query.all()

        target = next((m for m in org_members if m.id == member_id), None)
        if not target:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team member not found in your organization.")

        prev_role = normalize_org_role(target.role)

        # Prevent self-lockout: an Admin cannot downgrade their own ADMIN seat
        if target.user_id == hr_user.id and prev_role == "admin" and new_role != "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot downgrade your own ADMIN role to prevent workspace lockout. Another administrator must modify your access.",
            )

        if prev_role == "admin" and new_role != "admin":
            admin_count = sum(1 for m in org_members if normalize_org_role(m.role) == "admin")
            if admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot downgrade the last remaining ADMIN in the organization.",
                )

        target.role = new_role
        db.commit()
        db.refresh(target)

    record_audit_log(
        db=db,
        organization_id=org_id,
        actor_id=hr_user.id,
        actor_role=normalize_org_role(membership.role),
        action="ORG_MEMBER_ROLE_UPDATED",
        resource_type="organization_membership",
        resource_id=target.id,
        details_json={
            "target_user_id": target.user_id,
            "target_name": target.user.full_name if target.user else None,
            "target_email": target.user.email if target.user else None,
            "previous_role": prev_role,
            "new_role": new_role,
        },
    )

    org_jobs = db.query(Job.id, Job.title).filter(Job.organization_id == org_id).all()
    job_title_map = {jid: title for jid, title in org_jobs}
    return _serialize_member(target, hr_user.id, job_title_map)


@router.patch("/team/{member_id}/access")
def update_member_job_access(
    member_id: str,
    payload: MemberAccessUpdateRequest,
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id
    target = (
        db.query(OrganizationMembership)
        .filter(
            OrganizationMembership.id == member_id,
            OrganizationMembership.organization_id == org_id,
        )
        .first()
    )
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team member not found in your organization.")

    scope, scoped_job_ids = _validate_scope_and_jobs(db, org_id, payload.scope, payload.scoped_job_ids)
    access = target.access_scope
    if access:
        access.scope = scope
        access.scoped_job_ids = scoped_job_ids
    else:
        access = OrganizationMemberAccess(
            membership_id=target.id,
            scope=scope,
            scoped_job_ids=scoped_job_ids,
        )
        db.add(access)
    db.commit()
    db.refresh(target)

    record_audit_log(
        db=db,
        organization_id=org_id,
        actor_id=hr_user.id,
        actor_role=normalize_org_role(membership.role),
        action="ORG_MEMBER_ACCESS_UPDATED",
        resource_type="organization_membership",
        resource_id=target.id,
        details_json={
            "target_user_id": target.user_id,
            "target_name": target.user.full_name if target.user else None,
            "target_email": target.user.email if target.user else None,
            "scope": scope,
            "scoped_job_count": len(scoped_job_ids),
        },
    )

    org_jobs = db.query(Job.id, Job.title).filter(Job.organization_id == org_id).all()
    job_title_map = {jid: title for jid, title in org_jobs}
    return _serialize_member(target, hr_user.id, job_title_map)


@router.delete("/team/{member_id}")
def remove_organization_member(
    member_id: str,
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id

    with _get_org_lock(org_id):
        db.expire_all()
        query = db.query(OrganizationMembership).filter(OrganizationMembership.organization_id == org_id)
        if db.bind and not str(db.bind.url).startswith("sqlite"):
            query = query.with_for_update()
        org_members = query.all()

        target = next((m for m in org_members if m.id == member_id), None)
        if not target:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team member not found in your organization.")

        if target.user_id == hr_user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot remove yourself from the organization.",
            )

        if normalize_org_role(target.role) == "admin":
            admin_count = sum(1 for m in org_members if normalize_org_role(m.role) == "admin")
            if admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot remove the last remaining ADMIN in the organization.",
                )

        removed_name = target.user.full_name if target.user else None
        removed_email = target.user.email if target.user else None
        removed_user_id = target.user_id
        db.delete(target)
        db.commit()

    remaining_seats = (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.organization_id == org_id)
        .count()
    )

    record_audit_log(
        db=db,
        organization_id=org_id,
        actor_id=hr_user.id,
        actor_role=normalize_org_role(membership.role),
        action="ORG_MEMBER_REMOVED",
        resource_type="organization_membership",
        resource_id=member_id,
        details_json={
            "removed_user_id": removed_user_id,
            "target_name": removed_name,
            "removed_email": removed_email,
        },
    )

    return {
        "message": f"Removed {removed_email or 'team member'} from organization.",
        "removed_member_id": member_id,
        "active_seats_count": remaining_seats,
    }


def _get_active_share_link(db: Session, org_id: str) -> Optional[OrganizationInviteLink]:
    now = datetime.now(timezone.utc)
    links = (
        db.query(OrganizationInviteLink)
        .filter(
            OrganizationInviteLink.organization_id == org_id,
            OrganizationInviteLink.is_active == True,
        )
        .order_by(OrganizationInviteLink.created_at.desc())
        .all()
    )
    active = None
    dirty = False
    for lnk in links:
        exp = _to_utc_aware(lnk.expires_at)
        expired = exp is not None and exp < now
        exhausted = lnk.max_uses is not None and lnk.uses_count >= lnk.max_uses
        if active is not None or expired or exhausted:
            lnk.is_active = False
            lnk.revoked_at = now
            dirty = True
        else:
            active = lnk
    if dirty:
        db.commit()
    return active


@router.get("/share-link")
def get_organization_share_link(
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    active = _get_active_share_link(db, membership.organization_id)
    if not active:
        return {"active": False, "link": None}
    return {"active": True, "link": _serialize_share_link(active)}


@router.post("/share-link")
def upsert_organization_share_link(
    payload: ShareLinkConfigRequest,
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id
    default_role = _validate_role_strict(payload.default_role)
    expires_at = _compute_expiry(payload.expiration_preset)

    allowed_domain = None
    if payload.domain_restriction_enabled:
        raw_dom = (payload.allowed_domain or "").strip().lower().lstrip("@")
        allowed_domain = raw_dom or _default_org_domain(membership.organization, hr_user)

    active = _get_active_share_link(db, org_id)
    if active:
        active.default_role = default_role
        active.expiration_preset = payload.expiration_preset
        active.expires_at = expires_at
        active.max_uses = payload.max_uses
        active.domain_restriction_enabled = payload.domain_restriction_enabled
        active.allowed_domain = allowed_domain
        db.commit()
        db.refresh(active)
    else:
        active = OrganizationInviteLink(
            organization_id=org_id,
            token=secrets.token_urlsafe(32),
            default_role=default_role,
            expiration_preset=payload.expiration_preset,
            expires_at=expires_at,
            max_uses=payload.max_uses,
            uses_count=0,
            domain_restriction_enabled=payload.domain_restriction_enabled,
            allowed_domain=allowed_domain,
            is_active=True,
            created_by_id=hr_user.id,
        )
        db.add(active)
        db.commit()
        db.refresh(active)

    record_audit_log(
        db=db,
        organization_id=org_id,
        actor_id=hr_user.id,
        actor_role=normalize_org_role(membership.role),
        action="ORG_SHARE_LINK_UPDATED",
        resource_type="organization_invite_link",
        resource_id=active.id,
        details_json={
            "default_role": default_role,
            "expiration_preset": payload.expiration_preset,
            "max_uses": payload.max_uses,
            "domain_restriction": payload.domain_restriction_enabled,
        },
    )
    return {"active": True, "link": _serialize_share_link(active)}


@router.post("/share-link/regenerate")
def regenerate_organization_share_link(
    payload: Optional[ShareLinkConfigRequest] = None,
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id
    now = datetime.now(timezone.utc)
    prev = _get_active_share_link(db, org_id)

    if payload:
        default_role = _validate_role_strict(payload.default_role)
        preset = payload.expiration_preset
        max_uses = payload.max_uses
        dom_enabled = payload.domain_restriction_enabled
        allowed_domain = (
            (payload.allowed_domain or "").strip().lower().lstrip("@")
            or _default_org_domain(membership.organization, hr_user)
        ) if dom_enabled else None
    elif prev:
        default_role = normalize_org_role(prev.default_role)
        preset = prev.expiration_preset
        max_uses = prev.max_uses
        dom_enabled = prev.domain_restriction_enabled
        allowed_domain = prev.allowed_domain
    else:
        default_role = "recruiter"
        preset = "7_days"
        max_uses = None
        dom_enabled = False
        allowed_domain = None

    if prev:
        prev.is_active = False
        prev.revoked_at = now

    new_link = OrganizationInviteLink(
        organization_id=org_id,
        token=secrets.token_urlsafe(32),
        default_role=default_role,
        expiration_preset=preset,
        expires_at=_compute_expiry(preset),
        max_uses=max_uses,
        uses_count=0,
        domain_restriction_enabled=dom_enabled,
        allowed_domain=allowed_domain,
        is_active=True,
        created_by_id=hr_user.id,
    )
    db.add(new_link)
    db.commit()
    db.refresh(new_link)

    record_audit_log(
        db=db,
        organization_id=org_id,
        actor_id=hr_user.id,
        actor_role=normalize_org_role(membership.role),
        action="ORG_SHARE_LINK_REGENERATED",
        resource_type="organization_invite_link",
        resource_id=new_link.id,
        details_json={"default_role": default_role, "expiration_preset": preset},
    )
    return {"active": True, "link": _serialize_share_link(new_link)}


@router.delete("/share-link")
def revoke_organization_share_link(
    hr_user: User = Depends(require_hr),
    membership: OrganizationMembership = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    org_id = membership.organization_id
    now = datetime.now(timezone.utc)
    active_links = (
        db.query(OrganizationInviteLink)
        .filter(
            OrganizationInviteLink.organization_id == org_id,
            OrganizationInviteLink.is_active == True,
        )
        .all()
    )
    for lnk in active_links:
        lnk.is_active = False
        lnk.revoked_at = now
    db.commit()

    record_audit_log(
        db=db,
        organization_id=org_id,
        actor_id=hr_user.id,
        actor_role=normalize_org_role(membership.role),
        action="ORG_SHARE_LINK_REVOKED",
        resource_type="organization_invite_link",
        resource_id=org_id,
        details_json={"revoked_count": len(active_links)},
    )
    return {"active": False, "link": None, "message": "Shareable invite link revoked."}
