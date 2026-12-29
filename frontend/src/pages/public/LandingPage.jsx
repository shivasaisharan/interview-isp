import React from 'react';
import { Link } from 'react-router-dom';
import {
  Sparkles, ArrowRight, ShieldCheck, Bot, Award, BarChart3,
  Cpu, Lock, HelpCircle, ChevronRight, FileText, Mic, MessageSquare, Target, Video
} from 'lucide-react';
import Navbar from '../../components/Navbar';
import Footer from '../../components/Footer';

export default function LandingPage() {
  const steps = [
    { num: '01', title: 'HR Creates Job Opening', desc: 'Recruiters define job descriptions, experience levels, and required technical skills.' },
    { num: '02', title: 'AI Resume Parsing & Matching', desc: 'PDF resumes are parsed with automated skill extraction, job matching, and eligibility screening.' },
    { num: '03', title: 'Voice & Text AI Mock Interview', desc: 'Candidates complete AI-generated questions via interactive voice (Faster-Whisper STT) or text.' },
    { num: '04', title: 'AI Scoring & Candidate Ranking', desc: 'Evaluates 5 interview dimensions and ranks candidates via 40% resume, 40% interview, and 20% skills.' },
    { num: '05', title: 'HR Review & Hiring Decisions', desc: 'Human HR recruiters inspect scorecards, resumes, and recordings to record final hiring decisions.' },
  ];

  const features = [
    {
      num: '01',
      icon: FileText,
      title: 'AI-Based Resume Parsing',
      desc: 'Extracts clean, structured text and credentials from candidate PDF resumes reliably in seconds.'
    },
    {
      num: '02',
      icon: Sparkles,
      title: 'Automated Skill Extraction',
      desc: 'Identifies domain competencies, programming languages, frameworks, and tools against a 50+ skill taxonomy.'
    },
    {
      num: '03',
      icon: Target,
      title: 'Resume & Job Description Matching',
      desc: 'Computes semantic TF-IDF cosine similarity and required skill coverage between resumes and target roles.'
    },
    {
      num: '04',
      icon: ShieldCheck,
      title: 'Candidate Eligibility Screening',
      desc: 'Evaluates candidate role alignment upfront with optional blind-screening aliases (e.g., Candidate #401) to reduce bias.'
    },
    {
      num: '05',
      icon: Cpu,
      title: 'AI-Generated Interview Questions',
      desc: 'Generates dynamic role-calibrated questions spanning technical depth, problem solving, architecture, behavioral, and project experience.'
    },
    {
      num: '06',
      icon: Mic,
      title: 'Interactive Voice-Based Mock Interviews',
      desc: 'Captures natural spoken responses via Faster-Whisper Speech-to-Text alongside audio question playback.'
    },
    {
      num: '07',
      icon: MessageSquare,
      title: 'Text-Based AI Mock Interviews',
      desc: 'Provides structured real-time text entry and hybrid voice-to-text editing so every candidate can answer seamlessly.'
    },
    {
      num: '08',
      icon: Bot,
      title: 'AI Interview Performance Evaluation',
      desc: 'Grades every response objectively using lexical diversity checks and Rubric v2026.1 with actionable strengths and skill gaps.'
    },
    {
      num: '09',
      icon: Award,
      title: 'Candidate Scoring & Ranking',
      desc: 'Combines Resume Match (40%), Interview Score (40%), and Verified Skills (20%) into an explainable Top-5 Candidate Board.'
    },
    {
      num: '10',
      icon: BarChart3,
      title: 'HR Review & Hiring Decisions',
      desc: 'Recruiters exclusively confirm final Accept or Reject decisions with mandatory audit notes, analytics, and candidate alerts.'
    }
  ];

  const faqs = [
    {
      q: 'What is End-to-End?',
      a: 'End-to-End is an integrated AI recruitment platform automating PDF resume parsing, skill extraction, job-fit matching, interactive voice/text AI mock interviews, candidate ranking, and HR hiring review.'
    },
    {
      q: 'Does End-to-End automatically hire or reject candidates?',
      a: 'No. AI acts strictly as an assessment and recommendation engine. Final hiring decisions are exclusively confirmed by authorized HR recruiters with logged rationales.'
    },
    {
      q: 'How does candidate blind screening and matching work?',
      a: 'End-to-End computes semantic similarity and skill coverage against job descriptions while masking names into anonymized aliases (e.g., Candidate #401) to support fair eligibility screening.'
    },
    {
      q: 'What integrity features support mock interview sessions?',
      a: 'As supporting verification capabilities, sessions include webcam face checks, microphone audio testing, mandatory entire-screen sharing, chunked session recording, and continuous proctoring logs.'
    }
  ];

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col">
      <Navbar />

      {/* Hero Section */}
      <section className="relative overflow-hidden pt-16 pb-20 lg:pt-24 lg:pb-28 bg-gradient-to-b from-white via-brand-50/30 to-slate-50 border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center relative z-10">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-brand-50 border border-brand-200/80 text-brand-700 text-xs font-semibold mb-6">
            <Sparkles className="w-3.5 h-3.5 text-brand-600" />
            <span>AI-Powered Recruitment &amp; Mock Interview Platform</span>
          </div>

          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold text-slate-900 tracking-tight max-w-4xl mx-auto leading-tight mb-4">
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-brand-600 to-indigo-600">
              End-to-End
            </span>
          </h1>

          <p className="text-lg sm:text-xl font-bold text-slate-800 max-w-3xl mx-auto mb-3">
            Intelligent Resume Analysis, Smart Candidate Matching and AI-Powered Mock Interviews.
          </p>

          <p className="text-base sm:text-lg text-slate-600 max-w-3xl mx-auto mb-10 leading-relaxed">
            An intelligent AI-powered platform that simplifies the recruitment process through automated resume parsing, skill extraction, job matching, candidate evaluation, and interactive AI mock interviews.
          </p>

          {/* Dual Portal CTAs */}
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4 max-w-md mx-auto">
            <Link
              to="/candidate/register"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-brand-600 text-white font-semibold hover:bg-brand-700 shadow-lg shadow-brand-500/25 transition-all text-sm"
            >
              Candidate Portal
              <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              to="/hr/register"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl bg-slate-900 text-white font-semibold hover:bg-slate-800 shadow-md transition-all text-sm"
            >
              HR Recruiter Portal
              <ChevronRight className="w-4 h-4 text-slate-400" />
            </Link>
          </div>

          {/* Supporting Capabilities & Trust Guarantees */}
          <div className="mt-12 flex flex-wrap items-center justify-center gap-6 sm:gap-8 text-xs font-medium text-slate-500">
            <div className="flex items-center gap-1.5">
              <FileText className="w-4 h-4 text-brand-600" />
              <span>AI Resume Parsing &amp; Matching</span>
            </div>
            <div className="flex items-center gap-1.5">
              <Mic className="w-4 h-4 text-indigo-600" />
              <span>Voice &amp; Text Mock Interviews</span>
            </div>
            <div className="flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-emerald-600" />
              <span>Human-Controlled HR Decisions</span>
            </div>
            <div className="flex items-center gap-1.5">
              <Video className="w-4 h-4 text-slate-500" />
              <span>Supporting Webcam, Mic &amp; Screen Proctoring</span>
            </div>
          </div>
        </div>
      </section>

      {/* 5-Step Workflow Section */}
      <section className="py-20 bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-3xl mx-auto mb-16">
            <h2 className="text-xs uppercase tracking-wider font-bold text-brand-600 mb-2">End-to-End Workflow</h2>
            <p className="text-3xl font-bold text-slate-900 tracking-tight">From Resume Upload to Confirmed Hire</p>
            <p className="mt-3 text-slate-600 text-sm">
              Standardized resume parsing, eligibility matching, AI mock interviewing, and explainable HR review in one pipeline.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-5 gap-6">
            {steps.map((st) => (
              <div key={st.num} className="p-6 rounded-2xl bg-slate-50 border border-slate-200/80 relative flex flex-col justify-between hover:border-brand-300 transition-colors">
                <div>
                  <span className="text-3xl font-extrabold text-brand-600/30 mb-3 block">{st.num}</span>
                  <h3 className="text-base font-bold text-slate-900 mb-2">{st.title}</h3>
                  <p className="text-xs text-slate-600 leading-relaxed">{st.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 10 Main Capabilities Grid */}
      <section className="py-20 bg-slate-50 border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-3xl mx-auto mb-14">
            <h2 className="text-xs uppercase tracking-wider font-bold text-brand-600 mb-2">Platform Capabilities</h2>
            <p className="text-3xl font-bold text-slate-900 tracking-tight">10 Core Capabilities Powering End-to-End</p>
            <p className="mt-3 text-slate-600 text-sm">
              Complete end-to-end coverage from PDF skill extraction to interactive voice mock interviews and human hiring oversight.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-5">
            {features.map((f) => {
              const Icon = f.icon;
              return (
                <div key={f.num} className="p-6 rounded-2xl bg-white border border-slate-200 shadow-sm hover:shadow-md hover:border-brand-200 transition-all flex flex-col">
                  <div className="flex items-center justify-between mb-4">
                    <div className="w-10 h-10 rounded-xl bg-brand-50 text-brand-600 flex items-center justify-center">
                      <Icon className="w-5 h-5" />
                    </div>
                    <span className="text-xs font-extrabold text-brand-600/50 font-mono">{f.num}</span>
                  </div>
                  <h3 className="text-sm font-bold text-slate-900 mb-2 leading-snug">{f.title}</h3>
                  <p className="text-xs text-slate-600 leading-relaxed">{f.desc}</p>
                </div>
              );
            })}
          </div>

          {/* Supporting Proctoring Capabilities Banner */}
          <div className="mt-10 p-6 rounded-2xl bg-slate-900 text-slate-200 border border-slate-800 flex flex-col md:flex-row items-start md:items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="w-10 h-10 rounded-xl bg-brand-500/20 text-brand-300 flex items-center justify-center shrink-0">
                <Lock className="w-5 h-5" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-white">Supporting Integrity &amp; Proctoring Safeguards</h3>
                <p className="text-xs text-slate-400 mt-1 leading-relaxed">
                  Mock interviews are supported by pre-flight webcam verification, microphone audio testing, mandatory entire-screen sharing, chunked session recording, and continuous proctoring timelines for HR verification.
                </p>
              </div>
            </div>
            <Link
              to="/features"
              className="px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-500 text-white text-xs font-bold shrink-0 transition-colors"
            >
              Explore Full Architecture
            </Link>
          </div>
        </div>
      </section>

      {/* FAQ Section */}
      <section className="py-20 bg-white border-b border-slate-200">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center mb-14">
            <h2 className="text-xs uppercase tracking-wider font-bold text-brand-600 mb-2">Questions &amp; Answers</h2>
            <p className="text-3xl font-bold text-slate-900 tracking-tight">Frequently Asked Questions</p>
          </div>

          <div className="space-y-6">
            {faqs.map((faq, idx) => (
              <div key={idx} className="p-6 rounded-xl bg-slate-50 border border-slate-200/80">
                <h3 className="text-base font-semibold text-slate-900 mb-2 flex items-center gap-2">
                  <HelpCircle className="w-4 h-4 text-brand-600 shrink-0" />
                  {faq.q}
                </h3>
                <p className="text-sm text-slate-600 leading-relaxed pl-6">{faq.a}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Final CTA Banner */}
      <section className="py-16 bg-gradient-to-r from-brand-900 via-indigo-900 to-slate-900 text-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
          <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight mb-4">
            Ready to Transform Hiring with End-to-End?
          </h2>
          <p className="text-slate-300 max-w-xl mx-auto mb-8 text-sm">
            Experience End-to-End for automated resume analysis, interactive voice mock interviews, and transparent HR hiring decisions.
          </p>
          <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              to="/candidate/register"
              className="px-6 py-3 rounded-xl bg-white text-brand-900 font-bold hover:bg-slate-100 transition-all text-sm"
            >
              Sign Up as Candidate
            </Link>
            <Link
              to="/hr/register"
              className="px-6 py-3 rounded-xl bg-brand-600 text-white font-bold hover:bg-brand-500 transition-all text-sm border border-brand-400/30"
            >
              Onboard Organization (HR)
            </Link>
          </div>
        </div>
      </section>

      <Footer />
    </div>
  );
}

