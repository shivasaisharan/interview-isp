import React, { useState, useEffect } from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';
import api from '../../services/api';

const numberFormatter = new Intl.NumberFormat();

function formatCount(value) {
  const num = Number(value);
  return numberFormatter.format(Number.isFinite(num) ? num : 0);
}

function clampPct(value) {
  const num = Number(value);
  if (!Number.isFinite(num) || num <= 0) return 0;
  return Math.min(100, num);
}

function getProgressBarColor(pct) {
  if (pct >= 95) return 'bg-rose-500';
  if (pct >= 80) return 'bg-amber-500';
  return 'bg-indigo-500';
}

export default function HrOrganization() {
  const [org, setOrg] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [reloadNonce, setReloadNonce] = useState(0);

  useEffect(() => {
    let active = true;
    const fetchOrganizationDetails = async () => {
      try {
        setLoading(true);
        setError('');
        const res = await api.get('/organization/details');
        if (!active) return;
        setOrg(res.data || null);
      } catch (err) {
        if (!active) return;
        console.error('Failed to load organization tenancy details:', err);
        setError(err.response?.data?.detail || 'Unable to load organization tenancy and entitlement details.');
      } finally {
        if (active) setLoading(false);
      }
    };
    void fetchOrganizationDetails();
    return () => {
      active = false;
    };
  }, [reloadNonce]);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center py-24 gap-3">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-400"></div>
        <p className="text-xs text-slate-400">Loading organization tenancy details...</p>
      </div>
    );
  }

  if (error || !org) {
    return (
      <div className="max-w-5xl rounded-2xl bg-slate-950 border border-slate-800 p-8 text-center space-y-4">
        <AlertCircle className="w-8 h-8 text-rose-400 mx-auto" />
        <div>
          <h2 className="text-base font-bold text-white">Unable to Load Organization Tenancy</h2>
          <p className="text-xs text-rose-300 mt-1">{error || 'No organization record found for this account.'}</p>
        </div>
        <button
          type="button"
          onClick={() => setReloadNonce((n) => n + 1)}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-bold text-white transition-colors"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Retry
        </button>
      </div>
    );
  }

  const orgName = org.name || 'Organization';
  const orgInitials = orgName.substring(0, 2).toUpperCase();
  const planLabel = (org.plan || 'enterprise').toUpperCase();

  // Card 1: Active Job Postings Allowance
  const jobsLimit = Math.max(0, Number(org.active_jobs_limit ?? 0));
  const jobsUsed = Math.max(0, Number(org.active_jobs_used ?? 0));
  const jobsAvailable = Math.max(0, Number(org.active_jobs_remaining ?? Math.max(0, jobsLimit - jobsUsed)));
  const jobsPct = clampPct(org.active_jobs_pct ?? (jobsLimit > 0 ? (jobsUsed / jobsLimit) * 100 : 0));

  // Card 2: Monthly AI Interview Quota
  const sessionsQuota = Math.max(0, Number(org.monthly_interview_allowance ?? 0));
  const sessionsUsed = Math.max(0, Number(org.monthly_interviews_used ?? 0));
  const sessionsRemaining = Math.max(0, Number(org.monthly_interviews_remaining ?? Math.max(0, sessionsQuota - sessionsUsed)));
  const sessionsPct = clampPct(org.monthly_interviews_pct ?? (sessionsQuota > 0 ? (sessionsUsed / sessionsQuota) * 100 : 0));

  // Card 3: Seat Allocation (active memberships strictly distinct from pending invitations)
  const seatLimit = Math.max(0, Number(org.seat_limit ?? 50));
  const activeSeats = Math.max(0, Number(org.active_seats_count ?? 0));
  const pendingSeats = Math.max(0, Number(org.pending_invites_count ?? 0));
  const availableSeats = Math.max(0, Number(org.available_seats_count ?? Math.max(0, seatLimit - activeSeats - pendingSeats)));
  const seatsPct = clampPct(org.seats_pct ?? (seatLimit > 0 ? (activeSeats / seatLimit) * 100 : 0));

  return (
    <div className="max-w-6xl space-y-6">
      {/* Page Header */}
      <div>
        <p className="text-[11px] font-bold uppercase tracking-wider text-indigo-400">Organization Tenancy</p>
        <h1 className="text-2xl font-extrabold text-white tracking-tight mt-1">
          Organization Tenancy & Entitlements
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Multi-tenant workspace identity, subscription quota utilization, and seat allocation.
        </p>
      </div>

      {/* Tenant Summary Card */}
      <section aria-label="Tenant Summary" className="bg-slate-950 border border-slate-800 rounded-2xl p-6 sm:p-7">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="flex items-center gap-4 min-w-0">
            <div className="w-12 h-12 rounded-xl bg-indigo-600 text-white font-extrabold flex items-center justify-center text-lg shadow-md shrink-0">
              {orgInitials}
            </div>
            <div className="min-w-0">
              <h2 className="text-xl font-bold text-white truncate">{orgName}</h2>
              <p className="text-xs text-slate-400 mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1">
                <span>
                  Tenant Slug: <span className="text-slate-300 font-mono">{org.slug}</span>
                </span>
                <span className="text-slate-600">•</span>
                <span>
                  Plan: <span className="text-slate-200 font-semibold">{planLabel}</span>
                </span>
              </p>
            </div>
          </div>

          <span className="text-xs font-semibold px-3 py-1 rounded-full bg-emerald-950 text-emerald-400 border border-emerald-800 w-fit shrink-0">
            Active Enterprise Tenant
          </span>
        </div>
      </section>

      {/* Core Entitlements & Allocation Row */}
      <section aria-label="Core Entitlements and Allocation" className="space-y-3">
        <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400">
          Core Entitlements & Allocation
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {/* Card 1: Active Job Postings Allowance */}
          <div className="bg-slate-950 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between gap-5 h-full">
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-xs font-semibold text-slate-400">Active Job Postings Allowance</h3>
                <span className="text-xs font-bold text-indigo-300 shrink-0">{jobsPct.toFixed(1)}%</span>
              </div>

              <div>
                <p className="text-2xl font-extrabold text-white tracking-tight">
                  {formatCount(jobsLimit)} Openings
                </p>
                <p className="text-xs text-slate-300 mt-1.5">
                  <span className="font-semibold text-white">{formatCount(jobsUsed)}</span> / {formatCount(jobsLimit)} used
                </p>
              </div>

              <div className="space-y-2 pt-1">
                <div className="h-2 w-full rounded-full bg-slate-900 border border-slate-800 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${getProgressBarColor(jobsPct)}`}
                    style={{ width: `${jobsPct}%` }}
                  />
                </div>
                <p className="text-xs font-medium text-emerald-400">
                  {formatCount(jobsAvailable)} Openings Available
                </p>
              </div>
            </div>

            <p className="text-[11px] text-slate-500 pt-3 border-t border-slate-800/80">
              Enforced against the organization&apos;s job posting allowance.
            </p>
          </div>

          {/* Card 2: Monthly AI Interview Quota */}
          <div className="bg-slate-950 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between gap-5 h-full">
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-xs font-semibold text-slate-400">Monthly AI Interview Quota</h3>
                <span className="text-xs font-bold text-indigo-300 shrink-0">{sessionsPct.toFixed(1)}%</span>
              </div>

              <div>
                <p className="text-2xl font-extrabold text-indigo-400 tracking-tight">
                  {formatCount(sessionsQuota)} Sessions / mo
                </p>
                <p className="text-xs text-slate-300 mt-1.5">
                  <span className="font-semibold text-white">{formatCount(sessionsUsed)}</span> / {formatCount(sessionsQuota)} used
                </p>
              </div>

              <div className="space-y-2 pt-1">
                <div className="h-2 w-full rounded-full bg-slate-900 border border-slate-800 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${getProgressBarColor(sessionsPct)}`}
                    style={{ width: `${sessionsPct}%` }}
                  />
                </div>
                <p className="text-xs font-medium text-slate-300">
                  {formatCount(sessionsRemaining)} Sessions Remaining
                </p>
              </div>
            </div>

            <p className="text-[11px] text-slate-500 pt-3 border-t border-slate-800/80">
              Monthly quota resets according to the organization&apos;s billing period
              {org.billing_period_label ? ` (${org.billing_period_label})` : ''}.
            </p>
          </div>

          {/* Card 3: Seat Allocation */}
          <div className="bg-slate-950 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between gap-5 h-full md:col-span-2 lg:col-span-1">
            <div className="space-y-3">
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-xs font-semibold text-slate-400">Seat Allocation</h3>
                <span className="text-xs font-bold text-indigo-300 shrink-0">{formatCount(seatLimit)} Seat Limit</span>
              </div>

              <div className="grid grid-cols-3 gap-2.5 pt-1">
                <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 min-w-0">
                  <span className="text-[11px] text-slate-400 block truncate">Active Seats</span>
                  <span className="text-xl font-extrabold text-white mt-0.5 block">
                    {formatCount(activeSeats)}
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 min-w-0">
                  <span className="text-[11px] text-slate-400 block truncate">Pending Seats</span>
                  <span className="text-xl font-extrabold text-amber-300 mt-0.5 block">
                    {formatCount(pendingSeats)}
                  </span>
                </div>
                <div className="p-3 rounded-xl bg-slate-900 border border-slate-800 min-w-0">
                  <span className="text-[11px] text-slate-400 block truncate">Available Seats</span>
                  <span className="text-xl font-extrabold text-emerald-400 mt-0.5 block">
                    {formatCount(availableSeats)}
                  </span>
                </div>
              </div>

              <div className="space-y-1.5 pt-1">
                <div className="h-2 w-full rounded-full bg-slate-900 border border-slate-800 overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all ${getProgressBarColor(seatsPct)}`}
                    style={{ width: `${seatsPct}%` }}
                  />
                </div>
                <p className="text-xs text-slate-400">
                  {formatCount(activeSeats)} active of {formatCount(seatLimit)} total licensed seats
                </p>
              </div>
            </div>

            <p className="text-[11px] text-slate-500 pt-3 border-t border-slate-800/80">
              Organization seat allocation and capacity overview.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
