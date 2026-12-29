import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { Link } from 'react-router-dom';
import {
  PlusCircle, Award, Users, Trash2, Search, X,
  RotateCcw, AlertCircle, RefreshCw, ChevronLeft, ChevronRight
} from 'lucide-react';
import api from '../../services/api';

const PAGE_SIZE = 12;

function matchesWorkMode(locationValue, workMode) {
  if (workMode === 'all') return true;
  const loc = (locationValue || '').trim().toLowerCase();
  if (!loc) return false;
  if (workMode === 'remote') return loc.includes('remote');
  if (workMode === 'hybrid') return loc.includes('hybrid');
  if (workMode === 'onsite') {
    return (
      loc.includes('onsite') ||
      loc.includes('on-site') ||
      (!loc.includes('remote') && !loc.includes('hybrid'))
    );
  }
  return true;
}

function getStatusBadgeClass(statusValue) {
  const st = (statusValue || '').toLowerCase();
  if (st === 'draft') return 'bg-amber-950 text-amber-300 border border-amber-800';
  if (st === 'closed' || st === 'archived') return 'bg-slate-900 text-slate-400 border border-slate-700';
  if (st === 'paused') return 'bg-rose-950 text-rose-300 border border-rose-800';
  return 'bg-emerald-950 text-emerald-400 border border-emerald-800';
}

export default function HrJobs() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Search, Filters & Pagination
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [workModeFilter, setWorkModeFilter] = useState('all');
  const [departmentFilter, setDepartmentFilter] = useState('all');
  const [seniorityFilter, setSeniorityFilter] = useState('all');
  const [currentPage, setCurrentPage] = useState(1);

  const fetchJobs = useCallback(async () => {
    try {
      setError('');
      const res = await api.get('/jobs/organization/all');
      setJobs(Array.isArray(res.data) ? res.data : []);
    } catch (err) {
      console.error(err);
      setError(err.response?.data?.detail || 'Failed to load job postings for your organization.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      void fetchJobs();
    }, 0);
    return () => clearTimeout(timer);
  }, [fetchJobs]);

  const handleDelete = async (jobId) => {
    if (!window.confirm('Are you sure you want to delete this job opening?')) return;
    try {
      await api.delete(`/jobs/${jobId}`);
      await fetchJobs();
    } catch {
      alert('Failed to delete job.');
    }
  };

  // Dynamically derive available departments, seniority levels, and any extra statuses
  const { departmentOptions, seniorityOptions, statusOptions } = useMemo(() => {
    const deptSet = new Set();
    const levelSet = new Set();
    const statusSet = new Set(['published', 'draft', 'closed']);

    for (const job of jobs) {
      if (job.department && job.department.trim()) deptSet.add(job.department.trim());
      if (job.experience_level && job.experience_level.trim()) levelSet.add(job.experience_level.trim());
      if (job.status && job.status.trim()) statusSet.add(job.status.trim().toLowerCase());
    }

    return {
      departmentOptions: Array.from(deptSet).sort((a, b) => a.localeCompare(b)),
      seniorityOptions: Array.from(levelSet).sort((a, b) => a.localeCompare(b)),
      statusOptions: Array.from(statusSet),
    };
  }, [jobs]);

  const filteredJobs = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();

    return jobs.filter((job) => {
      if (statusFilter !== 'all' && (job.status || '').toLowerCase() !== statusFilter) {
        return false;
      }

      const locText = job.location || job.location_scope || '';
      if (!matchesWorkMode(locText, workModeFilter)) {
        return false;
      }

      if (departmentFilter !== 'all' && (job.department || '').trim() !== departmentFilter) {
        return false;
      }

      if (seniorityFilter !== 'all' && (job.experience_level || '').trim() !== seniorityFilter) {
        return false;
      }

      if (q) {
        const skillsList = [
          ...(Array.isArray(job.required_skills) ? job.required_skills : []),
          ...(Array.isArray(job.preferred_skills) ? job.preferred_skills : []),
        ];
        const searchableText = [
          job.title,
          job.department,
          job.experience_level,
          locText,
          job.employment_type,
          job.salary_range || job.compensation_range,
          job.status,
          ...skillsList,
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();

        if (!searchableText.includes(q)) {
          return false;
        }
      }

      return true;
    });
  }, [jobs, searchQuery, statusFilter, workModeFilter, departmentFilter, seniorityFilter]);

  const hasActiveFilters = Boolean(
    searchQuery.trim() ||
    statusFilter !== 'all' ||
    workModeFilter !== 'all' ||
    departmentFilter !== 'all' ||
    seniorityFilter !== 'all'
  );

  const handleResetFilters = () => {
    setSearchQuery('');
    setStatusFilter('all');
    setWorkModeFilter('all');
    setDepartmentFilter('all');
    setSeniorityFilter('all');
    setCurrentPage(1);
  };

  const totalPages = Math.max(1, Math.ceil(filteredJobs.length / PAGE_SIZE));
  const safePage = Math.min(currentPage, totalPages);

  const pagedJobs = useMemo(() => {
    const start = (safePage - 1) * PAGE_SIZE;
    return filteredJobs.slice(start, start + PAGE_SIZE);
  }, [filteredJobs, safePage]);

  const resultsSummaryText = useMemo(() => {
    if (jobs.length === 0) return '0 jobs';
    if (filteredJobs.length === 0) return 'No matching jobs';
    if (filteredJobs.length <= PAGE_SIZE) {
      return `Showing ${filteredJobs.length} of ${jobs.length} ${jobs.length === 1 ? 'job' : 'jobs'}`;
    }
    const startIdx = (safePage - 1) * PAGE_SIZE + 1;
    const endIdx = Math.min(safePage * PAGE_SIZE, filteredJobs.length);
    if (hasActiveFilters) {
      return `Showing ${startIdx}–${endIdx} of ${filteredJobs.length} matching jobs (${jobs.length} total)`;
    }
    return `Showing ${startIdx}–${endIdx} of ${jobs.length} jobs`;
  }, [jobs.length, filteredJobs.length, safePage, hasActiveFilters]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-20">
        <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-400"></div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Existing Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">Job Catalog Management</h1>
          <p className="text-xs text-slate-400 mt-1">Manage active openings, define required skills, and access candidate boards.</p>
        </div>
        <Link
          to="/hr/jobs/create"
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs shadow-md transition-all shrink-0"
        >
          <PlusCircle className="w-4 h-4" />
          Create New Job Opening
        </Link>
      </div>

      {/* Dedicated Real-Time Search & Quick Filter Toolbar */}
      <div className="bg-slate-950 border border-slate-800 rounded-2xl p-4 sm:p-5 space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center gap-3">
          {/* Search Input */}
          <div className="relative flex-1 min-w-0">
            <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-3 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setCurrentPage(1);
              }}
              aria-label="Search jobs by title, department, skill, or work mode"
              placeholder="Search jobs by title, department, skill, or work mode..."
              className="w-full pl-10 pr-9 py-2.5 rounded-xl bg-slate-900 border border-slate-800 text-xs sm:text-sm text-white placeholder-slate-500 transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
            />
            {searchQuery && (
              <button
                type="button"
                onClick={() => {
                  setSearchQuery('');
                  setCurrentPage(1);
                }}
                aria-label="Clear search query"
                className="absolute right-2.5 top-2 p-1 rounded-md text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {/* Filter Dropdowns */}
          <div className="grid grid-cols-2 sm:flex sm:flex-wrap items-center gap-2 shrink-0">
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setCurrentPage(1);
              }}
              aria-label="Filter by job status"
              className="px-3 py-2.5 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="all">All Statuses</option>
              {statusOptions.map((st) => (
                <option key={st} value={st}>
                  {st.toUpperCase()}
                </option>
              ))}
            </select>

            <select
              value={workModeFilter}
              onChange={(e) => {
                setWorkModeFilter(e.target.value);
                setCurrentPage(1);
              }}
              aria-label="Filter by work mode"
              className="px-3 py-2.5 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
            >
              <option value="all">All Modes</option>
              <option value="remote">Remote</option>
              <option value="hybrid">Hybrid</option>
              <option value="onsite">Onsite</option>
            </select>

            {departmentOptions.length > 1 && (
              <select
                value={departmentFilter}
                onChange={(e) => {
                  setDepartmentFilter(e.target.value);
                  setCurrentPage(1);
                }}
                aria-label="Filter by department"
                className="px-3 py-2.5 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="all">All Departments</option>
                {departmentOptions.map((dept) => (
                  <option key={dept} value={dept}>
                    {dept}
                  </option>
                ))}
              </select>
            )}

            {seniorityOptions.length > 1 && (
              <select
                value={seniorityFilter}
                onChange={(e) => {
                  setSeniorityFilter(e.target.value);
                  setCurrentPage(1);
                }}
                aria-label="Filter by seniority"
                className="px-3 py-2.5 rounded-xl bg-slate-900 border border-slate-800 text-xs text-slate-200 focus:outline-none focus:ring-2 focus:ring-indigo-500"
              >
                <option value="all">All Levels</option>
                {seniorityOptions.map((lvl) => (
                  <option key={lvl} value={lvl}>
                    {lvl}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        {/* Live Results Counter & Conditional Reset Filters */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs">
          <span className="text-slate-400 font-medium" aria-live="polite">
            {resultsSummaryText}
          </span>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={handleResetFilters}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-400 hover:text-indigo-300 transition-colors"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Reset Filters
            </button>
          )}
        </div>
      </div>

      {/* Main Content Container */}
      {error ? (
        <div className="bg-slate-950 border border-rose-800/70 rounded-2xl p-10 text-center space-y-4">
          <AlertCircle className="w-8 h-8 text-rose-400 mx-auto" />
          <div>
            <h2 className="text-base font-bold text-white">Unable to Load Job Postings</h2>
            <p className="text-xs text-rose-300 mt-1">{error}</p>
          </div>
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              void fetchJobs();
            }}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-bold text-white transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Retry
          </button>
        </div>
      ) : (
        <div className="bg-slate-950 border border-slate-800 rounded-2xl overflow-hidden shadow-sm">
          {jobs.length === 0 ? (
            <div className="text-center py-12 text-slate-500 text-xs">
              No job openings listed under your organization tenant.
            </div>
          ) : filteredJobs.length === 0 ? (
            <div className="py-14 px-6 text-center space-y-3">
              <div className="w-11 h-11 rounded-full bg-slate-900 border border-slate-800 flex items-center justify-center mx-auto text-indigo-400">
                <Search className="w-5 h-5" />
              </div>
              <div className="space-y-1">
                <h2 className="text-base font-bold text-white">No job postings match your search</h2>
                <p className="text-xs text-slate-400 max-w-md mx-auto">
                  Try adjusting your search terms or clearing the selected filters to find available openings.
                </p>
              </div>
              <button
                type="button"
                onClick={handleResetFilters}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-semibold text-indigo-300 transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Clear Search & Filters
              </button>
            </div>
          ) : (
            <>
              <div className="divide-y divide-slate-800">
                {pagedJobs.map((job) => (
                  <div key={job.id} className="p-6 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:bg-slate-900/60 transition-colors">
                    <div className="space-y-1.5">
                      <div className="flex items-center gap-3">
                        <h2 className="text-base font-bold text-white">{job.title}</h2>
                        <span className={`text-[10px] font-bold px-2 py-0.5 rounded uppercase ${getStatusBadgeClass(job.status)}`}>
                          {job.status}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400">
                        {job.department} • {job.experience_level} • {job.location} • {job.salary_range}
                      </p>
                      <div className="flex flex-wrap gap-1 pt-1">
                        {job.required_skills?.map((sk, idx) => (
                          <span key={idx} className="text-[10px] px-2 py-0.5 rounded bg-slate-900 text-slate-300 border border-slate-800 font-medium">
                            {sk}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0">
                      <Link
                        to={`/hr/jobs/${job.id}/applicants`}
                        className="px-3 py-1.5 bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-200 rounded-lg text-xs font-semibold flex items-center gap-1.5"
                      >
                        <Users className="w-3.5 h-3.5 text-indigo-400" />
                        <span>{job.applicants_count || 0} Applicants</span>
                      </Link>

                      <Link
                        to={`/hr/jobs/${job.id}/top-candidates`}
                        className="px-3 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-xs font-bold shadow-sm flex items-center gap-1.5"
                      >
                        <Award className="w-3.5 h-3.5" />
                        <span>Top-5 Board</span>
                      </Link>

                      <button
                        onClick={() => handleDelete(job.id)}
                        className="p-1.5 text-slate-500 hover:text-rose-400 transition-colors"
                        title="Delete Job"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>

              {filteredJobs.length > PAGE_SIZE && (
                <div className="px-6 py-4 bg-slate-900/40 border-t border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs text-slate-400">
                  <span>
                    Showing <strong className="text-white">{(safePage - 1) * PAGE_SIZE + 1}</strong>–
                    <strong className="text-white">{Math.min(safePage * PAGE_SIZE, filteredJobs.length)}</strong> of{' '}
                    <strong className="text-white">{filteredJobs.length}</strong> matching jobs
                  </span>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      disabled={safePage <= 1}
                      onClick={() => setCurrentPage((p) => Math.max(1, p - 1))}
                      className="px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-900 hover:bg-slate-800 text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center gap-1"
                    >
                      <ChevronLeft className="w-3.5 h-3.5" />
                      Previous
                    </button>
                    <span className="px-2 text-slate-300 font-medium">
                      Page {safePage} of {totalPages}
                    </span>
                    <button
                      type="button"
                      disabled={safePage >= totalPages}
                      onClick={() => setCurrentPage((p) => Math.min(totalPages, p + 1))}
                      className="px-3 py-1.5 rounded-lg border border-slate-800 bg-slate-900 hover:bg-slate-800 text-slate-200 disabled:opacity-40 disabled:cursor-not-allowed inline-flex items-center gap-1"
                    >
                      Next
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
