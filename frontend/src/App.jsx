import React, { useEffect, Suspense, lazy } from 'react';
import { Routes, Route, Navigate, useLocation } from 'react-router-dom';
import { AuthProvider } from './context/AuthContext';
import { NotificationProvider } from './context/NotificationContext';
import ErrorBoundary from './components/ErrorBoundary';

// Route-level code splitting for lean initial bundle size
const LandingPage = lazy(() => import('./pages/public/LandingPage'));
const FeaturesPage = lazy(() => import('./pages/public/FeaturesPage'));
const HowItWorksPage = lazy(() => import('./pages/public/HowItWorksPage'));
const SolutionsPage = lazy(() => import('./pages/public/SolutionsPage'));
const PricingPage = lazy(() => import('./pages/public/PricingPage'));
const AboutPage = lazy(() => import('./pages/public/AboutPage'));
const ContactPage = lazy(() => import('./pages/public/ContactPage'));
const PrivacyPage = lazy(() => import('./pages/public/PrivacyPage'));
const TermsPage = lazy(() => import('./pages/public/TermsPage'));

const CandidateLogin = lazy(() => import('./pages/auth/CandidateLogin'));
const CandidateRegister = lazy(() => import('./pages/auth/CandidateRegister'));
const HrLogin = lazy(() => import('./pages/auth/HrLogin'));
const HrRegister = lazy(() => import('./pages/auth/HrRegister'));

const CandidateLayout = lazy(() => import('./components/CandidateLayout'));
const HrLayout = lazy(() => import('./components/HrLayout'));

const CandidateDashboard = lazy(() => import('./pages/candidate/CandidateDashboard'));
const CandidateProfile = lazy(() => import('./pages/candidate/CandidateProfile'));
const CandidateResume = lazy(() => import('./pages/candidate/CandidateResume'));
const CandidateJobs = lazy(() => import('./pages/candidate/CandidateJobs'));
const CandidateApplications = lazy(() => import('./pages/candidate/CandidateApplications'));
const CandidateInterviews = lazy(() => import('./pages/candidate/CandidateInterviews'));
const CandidateInterviewRoom = lazy(() => import('./pages/candidate/CandidateInterviewRoom'));
const CandidateReport = lazy(() => import('./pages/candidate/CandidateReport'));
const CandidateActivity = lazy(() => import('./pages/candidate/CandidateActivity'));
const CandidateNotifications = lazy(() => import('./pages/candidate/CandidateNotifications'));
const CandidateSettings = lazy(() => import('./pages/candidate/CandidateSettings'));

const HrDashboard = lazy(() => import('./pages/hr/HrDashboard'));
const HrJobs = lazy(() => import('./pages/hr/HrJobs'));
const HrJobCreate = lazy(() => import('./pages/hr/HrJobCreate'));
const HrApplicants = lazy(() => import('./pages/hr/HrApplicants'));
const HrTopCandidates = lazy(() => import('./pages/hr/HrTopCandidates'));
const HrCandidateReport = lazy(() => import('./pages/hr/HrCandidateReport'));
const HrCandidateScorecard = lazy(() => import('./pages/hr/HrCandidateScorecard'));
const HrDecisions = lazy(() => import('./pages/hr/HrDecisions'));
const HrAnalytics = lazy(() => import('./pages/hr/HrAnalytics'));
const HrOrganization = lazy(() => import('./pages/hr/HrOrganization'));

function RouteLoader() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-slate-50 gap-3">
      <div className="animate-spin rounded-full h-9 w-9 border-b-2 border-brand-600"></div>
      <p className="text-xs font-semibold text-slate-600">Loading End-to-End...</p>
    </div>
  );
}

const BASE_TITLE = 'End-to-End';

function DocumentTitleSync() {
  const { pathname } = useLocation();

  useEffect(() => {
    const routeTitles = [
      ['/features', `Features — ${BASE_TITLE}`],
      ['/how-it-works', `How It Works — ${BASE_TITLE}`],
      ['/solutions', `Solutions — ${BASE_TITLE}`],
      ['/pricing', `Pricing — ${BASE_TITLE}`],
      ['/about', `About — ${BASE_TITLE}`],
      ['/contact', `Contact — ${BASE_TITLE}`],
      ['/privacy', `Privacy Policy — ${BASE_TITLE}`],
      ['/terms', `Terms of Service — ${BASE_TITLE}`],
      ['/candidate/login', `Candidate Sign In — ${BASE_TITLE}`],
      ['/candidate/register', `Candidate Registration — ${BASE_TITLE}`],
      ['/candidate/dashboard', `Candidate Dashboard — ${BASE_TITLE}`],
      ['/candidate/resume', `Resume Parsing & Alignment — ${BASE_TITLE}`],
      ['/candidate/jobs', `Explore Jobs — ${BASE_TITLE}`],
      ['/candidate/applications', `Applications & Screening — ${BASE_TITLE}`],
      ['/candidate/interviews/', `Live Mock Interview Room — ${BASE_TITLE}`],
      ['/candidate/interviews', `AI Mock Interviews — ${BASE_TITLE}`],
      ['/candidate/results/', `Interview Evaluation Scorecard — ${BASE_TITLE}`],
      ['/candidate/activity', `Activity History — ${BASE_TITLE}`],
      ['/candidate/notifications', `Notifications — ${BASE_TITLE}`],
      ['/candidate/profile', `Candidate Profile — ${BASE_TITLE}`],
      ['/candidate/settings', `Privacy & Settings — ${BASE_TITLE}`],
      ['/hr/login', `HR Recruiter Sign In — ${BASE_TITLE}`],
      ['/hr/register', `HR Organization Onboarding — ${BASE_TITLE}`],
      ['/hr/dashboard', `HR Recruitment Overview — ${BASE_TITLE}`],
      ['/hr/jobs/create', `Create Job Opening — ${BASE_TITLE}`],
      ['/hr/jobs/', `HR Candidate Ranking & Screening — ${BASE_TITLE}`],
      ['/hr/jobs', `HR Job Catalog — ${BASE_TITLE}`],
      ['/hr/applications/', `HR Candidate Scorecard — ${BASE_TITLE}`],
      ['/hr/candidates/', `HR Candidate Scorecard — ${BASE_TITLE}`],
      ['/hr/reports/', `HR Evaluation Report — ${BASE_TITLE}`],
      ['/hr/decisions', `HR Hiring Decisions — ${BASE_TITLE}`],
      ['/hr/analytics', `Analytics & Audit Trail — ${BASE_TITLE}`],
      ['/hr/organization', `Organization Tenancy — ${BASE_TITLE}`],
    ];
    const match = routeTitles.find(([prefix]) => pathname.startsWith(prefix));
    document.title = match ? match[1] : `End-to-End — Intelligent Resume Analysis & AI Mock Interviews`;
  }, [pathname]);

  return null;
}

export default function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <NotificationProvider>
          <DocumentTitleSync />
          <Suspense fallback={<RouteLoader />}>
          <Routes>
          {/* Public Marketing Website */}
          <Route path="/" element={<LandingPage />} />
          <Route path="/features" element={<FeaturesPage />} />
          <Route path="/how-it-works" element={<HowItWorksPage />} />
          <Route path="/solutions" element={<SolutionsPage />} />
          <Route path="/pricing" element={<PricingPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/contact" element={<ContactPage />} />
          <Route path="/privacy" element={<PrivacyPage />} />
          <Route path="/terms" element={<TermsPage />} />

          {/* Authentication Routes */}
          <Route path="/candidate/login" element={<CandidateLogin />} />
          <Route path="/candidate/register" element={<CandidateRegister />} />
          <Route path="/hr/login" element={<HrLogin />} />
          <Route path="/hr/register" element={<HrRegister />} />

          {/* Candidate Portal */}
          <Route path="/candidate" element={<CandidateLayout />}>
            <Route index element={<Navigate to="/candidate/dashboard" replace />} />
            <Route path="dashboard" element={<CandidateDashboard />} />
            <Route path="profile" element={<CandidateProfile />} />
            <Route path="resume" element={<CandidateResume />} />
            <Route path="jobs" element={<CandidateJobs />} />
            <Route path="applications" element={<CandidateApplications />} />
            <Route path="interviews" element={<CandidateInterviews />} />
            <Route path="interviews/:sessionId" element={<CandidateInterviewRoom />} />
            <Route path="results/:reportId" element={<CandidateReport />} />
            <Route path="activity" element={<CandidateActivity />} />
            <Route path="notifications" element={<CandidateNotifications />} />
            <Route path="settings" element={<CandidateSettings />} />
          </Route>

          {/* HR Recruiter Portal */}
          <Route path="/hr" element={<HrLayout />}>
            <Route index element={<Navigate to="/hr/dashboard" replace />} />
            <Route path="dashboard" element={<HrDashboard />} />
            <Route path="jobs" element={<HrJobs />} />
            <Route path="jobs/create" element={<HrJobCreate />} />
            <Route path="jobs/:jobId/applicants" element={<HrApplicants />} />
            <Route path="jobs/:jobId/top-candidates" element={<HrTopCandidates />} />
            <Route path="applications/:applicationId/scorecard" element={<HrCandidateScorecard />} />
            <Route path="candidates/:candidateId/scorecard" element={<HrCandidateScorecard />} />
            <Route path="reports/:reportId" element={<HrCandidateReport />} />
            <Route path="decisions" element={<HrDecisions />} />
            <Route path="analytics" element={<HrAnalytics />} />
            <Route path="organization" element={<HrOrganization />} />
          </Route>

          {/* Catch-all fallback */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </NotificationProvider>
    </AuthProvider>
  </ErrorBoundary>
  );
}
