from typing import Generator, Optional, List
from datetime import datetime, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.core.rubric import normalize_org_role, can_org_role_perform
from app.models.models import User, Organization, OrganizationMembership, OrganizationMemberAccess, Job

security = HTTPBearer(auto_error=False)

def get_db() -> Generator:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db)
) -> User:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    payload = decode_access_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user_id = payload.get("sub")
    email = payload.get("email")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token payload is missing subject identifier",
        )
        
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    if not user and email:
        user = db.query(User).filter(User.email == email.strip().lower(), User.is_active == True).first()
        
    # Auto-provision profile if authenticated by Supabase Auth but not yet in PostgreSQL
    if not user and email:
        meta = payload.get("user_metadata", {}) or {}
        role = (meta.get("role") or payload.get("role", "candidate")).lower()
        if role in ["hr", "org_admin"]:
            role = "hr"
        else:
            role = "candidate"
            
        full_name = meta.get("full_name") or email.split("@")[0].capitalize()
        user = User(
            id=user_id,
            email=email.lower(),
            hashed_password="[SUPABASE_MANAGED_AUTH]",
            full_name=full_name,
            phone=meta.get("phone"),
            role=role,
            is_active=True
        )
        db.add(user)
        db.flush()
        
        if role == "candidate":
            from app.models.models import CandidateProfile
            from app.services.resume_service import generate_anonymized_alias
            profile = CandidateProfile(
                user_id=user.id,
                headline="Candidate Profile",
                skills=[],
                anonymized_alias=generate_anonymized_alias()
            )
            db.add(profile)
        elif role == "hr":
            from app.models.models import Organization, OrganizationMembership
            import re
            base_slug = re.sub(r'[^a-z0-9]+', '-', user.full_name.lower()).strip('-') or "org"
            org = Organization(
                name=f"{user.full_name}'s Organization",
                slug=f"{base_slug}-{user.id[:8]}",
                plan="professional"
            )
            db.add(org)
            db.flush()
            membership = OrganizationMembership(
                organization_id=org.id,
                user_id=user.id,
                role="admin"
            )
            db.add(membership)
            
        db.commit()
        db.refresh(user)

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User associated with token no longer exists or is disabled",
        )
    return user

def require_candidate(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "candidate":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Candidate portal permission required"
        )
    return current_user

def require_hr(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "hr":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: HR Recruiter portal permission required"
        )
    return current_user

def get_current_hr_membership(
    hr_user: User = Depends(require_hr),
    db: Session = Depends(get_db)
) -> OrganizationMembership:
    membership = (
        db.query(OrganizationMembership)
        .filter(OrganizationMembership.user_id == hr_user.id)
        .first()
    )
    if not membership:
        from app.models.models import Organization
        import re
        # Create an isolated tenant organization rather than attaching unassociated HR accounts to an unrelated tenant
        base_slug = re.sub(r'[^a-z0-9]+', '-', hr_user.full_name.lower()).strip('-') or "org"
        org = Organization(
            name=f"{hr_user.full_name}'s Organization",
            slug=f"{base_slug}-{hr_user.id[:8]}",
            plan="professional"
        )
        db.add(org)
        db.flush()
        membership = OrganizationMembership(
            organization_id=org.id,
            user_id=hr_user.id,
            role="admin"
        )
        db.add(membership)
        db.commit()
        db.refresh(membership)
    return membership


def require_org_admin(
    membership: OrganizationMembership = Depends(get_current_hr_membership),
) -> OrganizationMembership:
    if normalize_org_role(membership.role) != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Organization Admin role is required for team and access management.",
        )
    return membership


def require_org_capability(capability: str, error_detail: Optional[str] = None):
    def _checker(
        membership: OrganizationMembership = Depends(get_current_hr_membership),
    ) -> OrganizationMembership:
        if not can_org_role_perform(membership.role, capability):
            msg = error_detail or f"Access denied: Your role ({normalize_org_role(membership.role).replace('_', ' ').title()}) does not permit this action."
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)
        return membership
    return _checker


def get_member_accessible_job_ids(
    db: Session, membership: OrganizationMembership
) -> Optional[List[str]]:
    """
    Returns None when the member has access to all organization jobs,
    or a filtered list of job_ids belonging strictly to their tenant.
    """
    if normalize_org_role(membership.role) == "admin":
        return None
    access = (
        db.query(OrganizationMemberAccess)
        .filter(OrganizationMemberAccess.membership_id == membership.id)
        .first()
    )
    if not access or access.scope != "specific_jobs":
        return None
    raw_ids = access.scoped_job_ids or []
    if not raw_ids:
        return []
    valid_rows = (
        db.query(Job.id)
        .filter(
            Job.organization_id == membership.organization_id,
            Job.id.in_(raw_ids),
        )
        .all()
    )
    return [row[0] for row in valid_rows]


def ensure_hr_job_access(
    db: Session, membership: OrganizationMembership, job_id: str
) -> None:
    allowed_ids = get_member_accessible_job_ids(db, membership)
    if allowed_ids is not None and job_id not in allowed_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: Your account is restricted to assigned job postings only.",
        )


def stamp_member_last_active(db: Session, membership_id: str) -> None:
    access = (
        db.query(OrganizationMemberAccess)
        .filter(OrganizationMemberAccess.membership_id == membership_id)
        .first()
    )
    now = datetime.now(timezone.utc)
    if access:
        access.last_active_at = now
    else:
        db.add(
            OrganizationMemberAccess(
                membership_id=membership_id,
                scope="all_jobs",
                scoped_job_ids=[],
                last_active_at=now,
            )
        )
    db.commit()
