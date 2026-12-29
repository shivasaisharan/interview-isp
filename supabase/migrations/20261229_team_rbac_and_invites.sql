-- Migration: Organization Team RBAC, Direct Invitations, Shareable Join Links, Seat Entitlements & RLS Policies
-- Ensures Supabase / PostgreSQL production schema stays aligned with SQLAlchemy models.

ALTER TABLE public.organizations ADD COLUMN IF NOT EXISTS seat_limit INTEGER;

CREATE TABLE IF NOT EXISTS public.organization_member_access (
    id VARCHAR(36) PRIMARY KEY,
    membership_id VARCHAR(36) NOT NULL UNIQUE REFERENCES public.organization_memberships(id) ON DELETE CASCADE,
    scope VARCHAR(30) NOT NULL DEFAULT 'all_jobs',
    scoped_job_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    last_active_at TIMESTAMPTZ NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_org_member_access_membership ON public.organization_member_access(membership_id);

CREATE TABLE IF NOT EXISTS public.organization_invites (
    id VARCHAR(36) PRIMARY KEY,
    organization_id VARCHAR(36) NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    email VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'recruiter',
    scope VARCHAR(30) NOT NULL DEFAULT 'all_jobs',
    scoped_job_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    token VARCHAR(128) NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NULL,
    max_uses INTEGER DEFAULT 1,
    uses_count INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    invited_by VARCHAR(36) NULL REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    accepted_at TIMESTAMPTZ NULL
);
CREATE INDEX IF NOT EXISTS idx_org_invites_org ON public.organization_invites(organization_id);
CREATE INDEX IF NOT EXISTS idx_org_invites_email ON public.organization_invites(email);
CREATE INDEX IF NOT EXISTS idx_org_invites_token ON public.organization_invites(token);

CREATE TABLE IF NOT EXISTS public.organization_invite_links (
    id VARCHAR(36) PRIMARY KEY,
    organization_id VARCHAR(36) NOT NULL REFERENCES public.organizations(id) ON DELETE CASCADE,
    token VARCHAR(128) NOT NULL UNIQUE,
    default_role VARCHAR(50) NOT NULL DEFAULT 'recruiter',
    expiration_preset VARCHAR(20) NOT NULL DEFAULT '7_days',
    expires_at TIMESTAMPTZ NULL,
    max_uses INTEGER NULL,
    uses_count INTEGER NOT NULL DEFAULT 0,
    domain_restriction_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    allowed_domain VARCHAR(120) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_by_id VARCHAR(36) NULL REFERENCES public.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at TIMESTAMPTZ NULL
);
CREATE INDEX IF NOT EXISTS idx_org_invite_links_org ON public.organization_invite_links(organization_id);
CREATE INDEX IF NOT EXISTS idx_org_invite_links_token ON public.organization_invite_links(token);

-- Enable Row Level Security (RLS) across team access and invitation tables
ALTER TABLE public.organization_member_access ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.organization_invites ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.organization_invite_links ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Tenant HR read invites" ON public.organization_invites;
CREATE POLICY "Tenant HR read invites"
  ON public.organization_invites
  FOR SELECT
  USING (organization_id::text = public.get_auth_org_id()::text);

DROP POLICY IF EXISTS "Service role manage invites" ON public.organization_invites;
CREATE POLICY "Service role manage invites"
  ON public.organization_invites
  FOR ALL
  USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

DROP POLICY IF EXISTS "Service role manage invite links" ON public.organization_invite_links;
CREATE POLICY "Service role manage invite links"
  ON public.organization_invite_links
  FOR ALL
  USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');

DROP POLICY IF EXISTS "Service role manage member access" ON public.organization_member_access;
CREATE POLICY "Service role manage member access"
  ON public.organization_member_access
  FOR ALL
  USING (auth.role() = 'service_role')
  WITH CHECK (auth.role() = 'service_role');
