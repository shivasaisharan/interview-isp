from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user, stamp_member_last_active
from app.core.rubric import normalize_org_role, get_org_role_spec, get_org_seat_limit
from app.core.security import verify_password, hash_password, create_access_token
from app.models.models import (
    User, CandidateProfile, Organization, OrganizationMembership,
    OrganizationMemberAccess, OrganizationInvitation, OrganizationInviteLink,
    UserActivityEvent,
)
from app.schemas.schemas import (
    UserCreateCandidate, UserCreateHR, UserLogin, Token, UserOut, AcceptInviteRequest,
)
from app.services.resume_service import generate_anonymized_alias
from app.services.notification_service import record_user_activity, record_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/candidate/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register_candidate(user_in: UserCreateCandidate, db: Session = Depends(get_db)):
    """Registers a new candidate user with an isolated candidate profile."""
    normalized_email = user_in.email.strip().lower()
    existing_user = db.query(User).filter(User.email == normalized_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists"
        )
    
    new_user = User(
        email=normalized_email,
        hashed_password=hash_password(user_in.password),
        full_name=user_in.full_name.strip(),
        phone=user_in.phone,
        role="candidate",
        is_active=True
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # Initialize candidate profile
    profile = CandidateProfile(
        user_id=new_user.id,
        headline="Aspiring Professional",
        summary="Looking for exciting technical opportunities.",
        skills=[],
        anonymized_alias=generate_anonymized_alias()
    )
    db.add(profile)

    # Record account created activity
    record_user_activity(
        db=db,
        user_id=new_user.id,
        event_type="account_created",
        description="Candidate account registered and initialized."
    )

    access_token = create_access_token(subject=new_user.id, role="candidate")
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": new_user.id,
            "email": new_user.email,
            "full_name": new_user.full_name,
            "role": new_user.role
        }
    }

@router.post("/candidate/login", response_model=Token)
def login_candidate(credentials: UserLogin, db: Session = Depends(get_db)):
    """Authenticates candidate credentials. Rejects non-candidate accounts."""
    normalized_email = credentials.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not user.is_active or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect candidate email or password"
        )
    if user.role != "candidate":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This email belongs to an HR Recruiter account. Please sign in via the HR Portal."
        )

    record_user_activity(
        db=db,
        user_id=user.id,
        event_type="login",
        description="Candidate signed into the Candidate Portal."
    )

    access_token = create_access_token(subject=user.id, role="candidate")
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "avatar_url": user.avatar_url
        }
    }

@router.post("/hr/register", response_model=Token, status_code=status.HTTP_201_CREATED)
def register_hr(user_in: UserCreateHR, db: Session = Depends(get_db)):
    """Registers an HR recruiter along with their dedicated organizational tenant."""
    normalized_email = user_in.email.strip().lower()
    existing_user = db.query(User).filter(User.email == normalized_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists"
        )

    slug = user_in.organization_name.lower().replace(" ", "-").replace(".", "")
    existing_org = db.query(Organization).filter(Organization.slug == slug).first()
    if existing_org:
        org = existing_org
    else:
        org = Organization(
            name=user_in.organization_name,
            slug=slug,
            plan="professional",
            active_jobs_limit=25,
            monthly_interview_allowance=250
        )
        db.add(org)
        db.commit()
        db.refresh(org)

    new_hr = User(
        email=normalized_email,
        hashed_password=hash_password(user_in.password),
        full_name=user_in.full_name.strip(),
        phone=user_in.phone,
        role="hr",
        is_active=True
    )
    db.add(new_hr)
    db.commit()
    db.refresh(new_hr)

    membership = OrganizationMembership(
        organization_id=org.id,
        user_id=new_hr.id,
        role="admin"
    )
    db.add(membership)
    db.commit()

    record_audit_log(
        db=db,
        organization_id=org.id,
        actor_id=new_hr.id,
        actor_role="hr",
        action="HR_REGISTERED",
        details_json={"organization": org.name, "email": new_hr.email}
    )

    access_token = create_access_token(subject=new_hr.id, role="hr")
    spec = get_org_role_spec("admin")
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": new_hr.id,
            "email": new_hr.email,
            "full_name": new_hr.full_name,
            "role": new_hr.role,
            "organization": {
                "id": org.id,
                "name": org.name,
                "slug": org.slug,
                "plan": org.plan,
                "membership_role": "admin",
                "membership_role_label": spec["label"],
                "capabilities": spec["capabilities"],
            }
        }
    }

@router.post("/hr/login", response_model=Token)
def login_hr(credentials: UserLogin, db: Session = Depends(get_db)):
    """Authenticates HR recruiter credentials. Rejects non-HR accounts."""
    normalized_email = credentials.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not user.is_active or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect HR recruiter email or password"
        )
    if user.role != "hr":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has Candidate privileges. Please sign in through the Candidate Portal."
        )

    membership = db.query(OrganizationMembership).filter(OrganizationMembership.user_id == user.id).first()
    org_dict = None
    if membership and membership.organization:
        stamp_member_last_active(db, membership.id)
        norm_role = normalize_org_role(membership.role)
        spec = get_org_role_spec(norm_role)
        org_dict = {
            "id": membership.organization.id,
            "name": membership.organization.name,
            "slug": membership.organization.slug,
            "plan": membership.organization.plan,
            "membership_role": norm_role,
            "membership_role_label": spec["label"],
            "capabilities": spec["capabilities"],
        }

    access_token = create_access_token(subject=user.id, role="hr")
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
            "avatar_url": user.avatar_url,
            "organization": org_dict
        }
    }

def _resolve_hr_invite_token(db: Session, raw_token: str):
    cleaned = (raw_token or "").strip()
    if not cleaned:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invite token is required.")

    now = datetime.now(timezone.utc)
    inv = db.query(OrganizationInvitation).filter(OrganizationInvitation.token == cleaned).first()
    if inv:
        if inv.status == "revoked":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This invitation has been revoked by an Admin.")
        if inv.status == "accepted":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This invitation has already been used.")
        exp = inv.expires_at.replace(tzinfo=timezone.utc) if (inv.expires_at and inv.expires_at.tzinfo is None) else inv.expires_at
        if exp and exp < now:
            inv.status = "expired"
            db.commit()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This invitation has expired.")
        return ("direct", inv)

    lnk = db.query(OrganizationInviteLink).filter(OrganizationInviteLink.token == cleaned).first()
    if lnk:
        if not lnk.is_active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This shareable invite link has been revoked.")
        exp = lnk.expires_at.replace(tzinfo=timezone.utc) if (lnk.expires_at and lnk.expires_at.tzinfo is None) else lnk.expires_at
        if exp and exp < now:
            lnk.is_active = False
            lnk.revoked_at = now
            db.commit()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This shareable invite link has expired.")
        if lnk.max_uses is not None and lnk.uses_count >= lnk.max_uses:
            lnk.is_active = False
            lnk.revoked_at = now
            db.commit()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="This shareable invite link has reached its maximum uses.")
        return ("share_link", lnk)

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid or expired invitation token.")


@router.get("/hr/invite-preview")
def preview_hr_invitation(token: str = Query(...), db: Session = Depends(get_db)):
    kind, obj = _resolve_hr_invite_token(db, token)
    org = obj.organization
    if kind == "direct":
        spec = get_org_role_spec(obj.role)
        return {
            "valid": True,
            "invite_type": "direct",
            "organization_id": org.id,
            "organization_name": org.name,
            "organization_slug": org.slug,
            "email": obj.email,
            "full_name": obj.full_name,
            "assigned_role": spec["role"],
            "assigned_role_label": spec["label"],
            "domain_restriction_enabled": False,
            "allowed_domain": None,
        }
    spec = get_org_role_spec(obj.default_role)
    return {
        "valid": True,
        "invite_type": "share_link",
        "organization_id": org.id,
        "organization_name": org.name,
        "organization_slug": org.slug,
        "email": None,
        "full_name": None,
        "assigned_role": spec["role"],
        "assigned_role_label": spec["label"],
        "domain_restriction_enabled": obj.domain_restriction_enabled,
        "allowed_domain": obj.allowed_domain,
    }


@router.post("/hr/accept-invite", response_model=Token, status_code=status.HTTP_201_CREATED)
def accept_hr_invitation(payload: AcceptInviteRequest, db: Session = Depends(get_db)):
    kind, obj = _resolve_hr_invite_token(db, payload.token)
    clean_email = str(payload.email).strip().lower()
    org = obj.organization

    if kind == "direct":
        if clean_email != obj.email.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"This invitation was issued specifically for {obj.email}.",
            )
        assigned_role = normalize_org_role(obj.role)
        scope = obj.scope
        scoped_job_ids = obj.scoped_job_ids or []
    else:
        if obj.domain_restriction_enabled and obj.allowed_domain:
            dom = obj.allowed_domain.lstrip("@").lower()
            if not clean_email.endswith(f"@{dom}"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Sign-ups with this link are restricted to @{dom} email addresses.",
                )
        assigned_role = normalize_org_role(obj.default_role)
        scope = "all_jobs"
        scoped_job_ids = []
        seat_limit = get_org_seat_limit(org.plan, org.seat_limit)
        active_seats = db.query(OrganizationMembership).filter(OrganizationMembership.organization_id == org.id).count()
        pending_invites = db.query(OrganizationInvitation).filter(
            OrganizationInvitation.organization_id == org.id,
            OrganizationInvitation.status == "pending",
        ).count()
        if seat_limit > 0 and (active_seats + pending_invites) >= seat_limit:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=f"Organization seat limit ({seat_limit}) reached. Contact your administrator.",
            )

    existing_user = db.query(User).filter(User.email == clean_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists. Please sign in or contact your organization admin.",
        )

    new_hr = User(
        email=clean_email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        role="hr",
        is_active=True,
    )
    db.add(new_hr)
    db.commit()
    db.refresh(new_hr)

    membership = OrganizationMembership(
        organization_id=org.id,
        user_id=new_hr.id,
        role=assigned_role,
    )
    db.add(membership)
    db.commit()
    db.refresh(membership)

    now = datetime.now(timezone.utc)
    access = OrganizationMemberAccess(
        membership_id=membership.id,
        scope=scope,
        scoped_job_ids=scoped_job_ids,
        last_active_at=now,
    )
    db.add(access)

    if kind == "direct":
        obj.status = "accepted"
        obj.uses_count = (obj.uses_count or 0) + 1
        obj.accepted_at = now
    else:
        obj.uses_count = (obj.uses_count or 0) + 1
        if obj.max_uses is not None and obj.uses_count >= obj.max_uses:
            obj.is_active = False
            obj.revoked_at = now
    db.commit()

    record_audit_log(
        db=db,
        organization_id=org.id,
        actor_id=new_hr.id,
        actor_role=assigned_role,
        action="ORG_INVITE_ACCEPTED",
        resource_type="organization_membership",
        resource_id=membership.id,
        details_json={"email": clean_email, "target_name": new_hr.full_name, "target_email": clean_email, "role": assigned_role, "invite_type": kind},
    )

    spec = get_org_role_spec(assigned_role)
    access_token = create_access_token(subject=new_hr.id, role="hr")
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": new_hr.id,
            "email": new_hr.email,
            "full_name": new_hr.full_name,
            "role": new_hr.role,
            "organization": {
                "id": org.id,
                "name": org.name,
                "slug": org.slug,
                "plan": org.plan,
                "membership_role": assigned_role,
                "membership_role_label": spec["label"],
                "capabilities": spec["capabilities"],
            },
        },
    }

@router.get("/me")
def get_current_user_profile(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Returns authenticated user profile along with role tenancy details."""
    user_data = {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "phone": user.phone,
        "role": user.role,
        "avatar_url": user.avatar_url,
        "created_at": user.created_at
    }
    if user.role == "hr":
        membership = db.query(OrganizationMembership).filter(OrganizationMembership.user_id == user.id).first()
        if membership and membership.organization:
            norm_role = normalize_org_role(membership.role)
            spec = get_org_role_spec(norm_role)
            user_data["organization"] = {
                "id": membership.organization.id,
                "name": membership.organization.name,
                "slug": membership.organization.slug,
                "plan": membership.organization.plan,
                "membership_role": norm_role,
                "membership_role_label": spec["label"],
                "capabilities": spec["capabilities"],
            }
    elif user.role == "candidate":
        if user.candidate_profile:
            user_data["candidate_profile"] = {
                "id": user.candidate_profile.id,
                "headline": user.candidate_profile.headline,
                "summary": user.candidate_profile.summary,
                "education": user.candidate_profile.education,
                "experience_years": user.candidate_profile.experience_years,
                "skills": user.candidate_profile.skills,
                "location": user.candidate_profile.location,
                "anonymized_alias": user.candidate_profile.anonymized_alias
            }
    return user_data

@router.post("/logout")
def logout(user: User = Depends(get_current_user)):
    """Session invalidation confirmation endpoint."""
    return {"message": "Successfully logged out. Please clear client-side authorization headers."}
