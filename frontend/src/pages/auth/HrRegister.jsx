import React, { useState, useEffect } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Award, ArrowRight, Lock, Mail, User, Building2, AlertCircle, ShieldCheck } from 'lucide-react';
import { useAuth } from '../../hooks/useAuth';
import api from '../../services/api';

export default function HrRegister() {
  const [searchParams] = useSearchParams();
  const inviteToken = searchParams.get('invite') || searchParams.get('join') || '';

  const [formData, setFormData] = useState({
    full_name: '',
    email: '',
    password: '',
    organization_name: '',
    phone: ''
  });
  const [inviteInfo, setInviteInfo] = useState(null);
  const [inviteLoading, setInviteLoading] = useState(Boolean(inviteToken));
  const [inviteError, setInviteError] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const { registerHR, acceptHrInvite } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (!inviteToken) {
      return;
    }
    let active = true;
    const loadInvitePreview = async () => {
      try {
        setInviteLoading(true);
        setInviteError('');
        const res = await api.get(`/auth/hr/invite-preview?token=${encodeURIComponent(inviteToken)}`);
        if (!active) return;
        setInviteInfo(res.data);
        setFormData(prev => ({
          ...prev,
          email: res.data.email || prev.email,
          full_name: res.data.full_name || prev.full_name,
          organization_name: res.data.organization_name || prev.organization_name
        }));
      } catch (err) {
        if (!active) return;
        setInviteError(err.response?.data?.detail || 'Invitation link is invalid or has expired.');
      } finally {
        if (active) {
          setInviteLoading(false);
        }
      }
    };
    void loadInvitePreview();
    return () => {
      active = false;
    };
  }, [inviteToken]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (inviteToken && inviteInfo?.valid) {
        await acceptHrInvite({
          token: inviteToken,
          email: formData.email,
          password: formData.password,
          full_name: formData.full_name,
          phone: formData.phone || undefined
        });
      } else {
        await registerHR(formData);
      }
      navigate('/hr/dashboard');
    } catch (err) {
      setError(err.response?.data?.detail || 'Organization registration failed.');
    } finally {
      setLoading(false);
    }
  };

  const isInviteFlow = Boolean(inviteToken && inviteInfo?.valid);
  const isDirectEmailLocked = Boolean(isInviteFlow && inviteInfo?.invite_type === 'direct' && inviteInfo?.email);

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col justify-center py-12 sm:px-6 lg:px-8 text-slate-100">
      <div className="sm:mx-auto sm:w-full sm:max-w-md text-center">
        <Link to="/" className="inline-flex items-center gap-2 mb-4">
          <div className="w-10 h-10 rounded-xl bg-indigo-600 text-white flex items-center justify-center shadow-md">
            <Award className="w-5 h-5" />
          </div>
          <span className="text-2xl font-bold tracking-tight text-white whitespace-nowrap">
            End<span className="text-indigo-400">-to-End</span>
          </span>
        </Link>
        <h2 className="text-2xl font-extrabold text-white">
          {isInviteFlow ? `Join ${inviteInfo.organization_name}` : 'Register HR Recruiter Organization'}
        </h2>
        <p className="mt-1.5 text-xs text-slate-400">
          {isInviteFlow
            ? 'Accept your team invitation to collaborate inside your organization workspace.'
            : 'Set up your hiring workspace for automated resume screening, AI interview evaluation, and candidate ranking.'}
        </p>
      </div>

      <div className="mt-8 sm:mx-auto sm:w-full sm:max-w-md">
        <div className="bg-slate-900 py-8 px-6 shadow-xl border border-slate-800 rounded-2xl sm:px-10">
          {inviteLoading && (
            <div className="mb-4 p-3 bg-indigo-950/40 border border-indigo-800/60 text-indigo-300 text-xs rounded-lg">
              Validating organization invitation link...
            </div>
          )}

          {inviteError && (
            <div className="mb-4 p-3 bg-rose-950/50 border border-rose-800 text-rose-300 text-xs rounded-lg flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <div>
                <p className="font-semibold">{inviteError}</p>
                <p className="mt-1 text-rose-200/80">
                  Contact your organization Admin for a refreshed invitation, or{' '}
                  <Link to="/hr/login" className="underline text-white">sign in</Link>.
                </p>
              </div>
            </div>
          )}

          {isInviteFlow && (
            <div className="mb-5 p-3.5 bg-indigo-950/40 border border-indigo-700/50 rounded-xl flex items-start gap-2.5 text-xs">
              <ShieldCheck className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <p className="font-semibold text-white">
                  Organization: <span className="text-indigo-300">{inviteInfo.organization_name}</span>
                </p>
                <p className="text-slate-300">
                  Assigned Role:{' '}
                  <span className="px-1.5 py-0.5 rounded bg-indigo-600/30 border border-indigo-500/40 text-indigo-200 font-bold uppercase text-[10px]">
                    {inviteInfo.assigned_role_label}
                  </span>
                </p>
                {inviteInfo.domain_restriction_enabled && inviteInfo.allowed_domain && (
                  <p className="text-amber-300">
                    Work email must end with <span className="font-mono">@{inviteInfo.allowed_domain}</span>
                  </p>
                )}
              </div>
            </div>
          )}

          {error && (
            <div className="mb-4 p-3 bg-rose-950/50 border border-rose-800 text-rose-300 text-xs rounded-lg flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {!isInviteFlow && (
              <div>
                <label className="block text-xs font-bold text-slate-300 uppercase mb-1">Company / Organization Name</label>
                <div className="relative">
                  <Building2 className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />
                  <input
                    type="text"
                    required
                    value={formData.organization_name}
                    onChange={(e) => setFormData({ ...formData, organization_name: e.target.value })}
                    className="w-full pl-10 pr-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-800 text-sm text-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                    placeholder="Acme Technologies Inc."
                  />
                </div>
              </div>
            )}

            <div>
              <label className="block text-xs font-bold text-slate-300 uppercase mb-1">
                {isInviteFlow ? 'Full Name' : 'Recruiter Admin Name'}
              </label>
              <div className="relative">
                <User className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />
                <input
                  type="text"
                  required
                  value={formData.full_name}
                  onChange={(e) => setFormData({ ...formData, full_name: e.target.value })}
                  className="w-full pl-10 pr-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-800 text-sm text-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                  placeholder="Sarah Jenkins"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-300 uppercase mb-1">Work Email</label>
              <div className="relative">
                <Mail className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />
                <input
                  type="email"
                  required
                  readOnly={isDirectEmailLocked}
                  value={formData.email}
                  onChange={(e) => setFormData({ ...formData, email: e.target.value })}
                  className={`w-full pl-10 pr-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-800 text-sm text-white focus:ring-2 focus:ring-indigo-500 focus:outline-none ${isDirectEmailLocked ? 'opacity-70 cursor-not-allowed' : ''}`}
                  placeholder="sarah@acme.com"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-300 uppercase mb-1">Password</label>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-500 absolute left-3.5 top-3" />
                <input
                  type="password"
                  required
                  minLength={6}
                  value={formData.password}
                  onChange={(e) => setFormData({ ...formData, password: e.target.value })}
                  className="w-full pl-10 pr-3.5 py-2.5 rounded-lg bg-slate-950 border border-slate-800 text-sm text-white focus:ring-2 focus:ring-indigo-500 focus:outline-none"
                  placeholder="Minimum 6 characters"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading || inviteLoading || Boolean(inviteToken && inviteError)}
              className="w-full py-2.5 bg-indigo-600 text-white font-bold rounded-lg text-sm hover:bg-indigo-500 shadow-md transition-all flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {loading
                ? (isInviteFlow ? 'Accepting Invitation...' : 'Creating Organization Tenancy...')
                : (isInviteFlow ? 'Accept Invite & Join Organization' : 'Register Organization Tenancy')}
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          <div className="mt-6 text-center text-xs text-slate-400">
            Already have an HR recruiter account?{' '}
            <Link to="/hr/login" className="font-bold text-indigo-400 hover:text-indigo-300">
              Sign In
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}
