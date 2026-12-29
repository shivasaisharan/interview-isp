# End-to-End

> **Tagline:** *Intelligent Resume Analysis, Smart Candidate Matching and AI-Powered Mock Interviews.*

An intelligent AI-powered platform (**End-to-End**) that simplifies the recruitment process through automated resume parsing, skill extraction, job description matching, candidate evaluation, interactive voice and text AI mock interviews, and structured HR hiring review.

---

## 📌 Core Capabilities & Architecture

```
[ Candidate Applies ] ➔ [ AI Resume Parsing & Skill Extraction ] ➔ [ Resume-to-JD Matching ] ➔ [ Voice / Text AI Mock Interview ] ➔ [ Candidate Scoring & Top-5 Ranking ] ➔ [ HR Review & Final Hiring Decision ]
```

### Main Capabilities
1. **AI-Based Resume Parsing:** Extracts structured text from multi-page candidate PDF resumes.
2. **Automated Skill Extraction:** Identifies domain skills across a curated engineering and soft-skill taxonomy.
3. **Resume and Job Description Matching:** Computes semantic TF-IDF cosine similarity and required skill coverage.
4. **Candidate Eligibility Screening:** Evaluates role alignment with optional blind-screening aliases (`Candidate #401`).
5. **AI-Generated Interview Questions:** Produces dynamic technical, problem-solving, architecture, behavioral, and project questions.
6. **Interactive Voice-Based Mock Interviews:** Real-time speech capture using `Faster-Whisper` STT and audio playback via Web Speech TTS.
7. **Text-Based AI Mock Interviews:** Seamless structured text entry and fallback during voice sessions.
8. **AI Interview Performance Evaluation:** Five-dimensional scoring under Rubric `v2026.1` with strengths, skill gaps, and actionable guidance.
9. **Candidate Scoring and Ranking:** Standardized fit scoring (`40% Resume + 40% Interview + 20% Skills`) and explainable Top-5 ranking.
10. **HR Review and Hiring Decisions:** Exclusive recruiter control over Accept/Reject outcomes with mandatory notes and immutable audit trails.

*Supporting Proctoring Integrity:* Webcam verification, microphone level testing, mandatory entire-screen sharing (`displaySurface='monitor'`), chunked session recording, and continuous YOLOv8/OpenCV face & camera-obstruction monitoring.

* **AI Responsibility:** Objective resume matching, mock interview evaluation, and explainable candidate recommendations.
* **HR Responsibility:** Exclusive legal and operational authority over candidate selection, job offers, and final rejection determinations with mandatory audit rationales.

---

## 🚀 Quickstart Commands

### 1. Prerequisites
* **Python 3.10+** (tested on Python 3.13)
* **Node.js 18+** & **npm**

---

### 2. Run the Backend API Server

Open a terminal in the project root:

```bash
# Navigate to backend directory
cd backend

# If not already activated, activate the existing virtual environment:
# On Windows:
.\venv\Scripts\activate
# On Linux/macOS:
# source venv/bin/activate

# (Optional) If running for the first time in a fresh environment:
# pip install -r requirements.txt

# Start the FastAPI server:
python run.py
```
> The API server starts on **`http://localhost:8000`**.  
> Interactive Swagger API Documentation is accessible at **`http://localhost:8000/api/v1/docs`**.

---

### 3. Run the Frontend Client

Open a second terminal in the project root:

```bash
# Navigate to frontend directory
cd frontend

# (Optional) If running for the first time in a fresh environment:
# npm install

# Start Vite development server:
npm run dev
```
> The React client starts on **`http://localhost:5173`**.

---

### 4. Run the Automated Test Suite

Open a terminal in the project root:

```bash
# Execute the full automated pytest suite:
.\backend\venv\Scripts\pytest.exe .\backend\tests -v
```

All 9 automated tests verify:
- Candidate registration and independent login
- HR recruiter registration and organizational onboarding
- Strict portal and API role isolation (403 forbidden on cross-portal access)
- Blocked candidate attempts to trigger hiring decisions
- Candidate data, applications, and activity history persistence
- Complete end-to-end recruitment lifecycle (Job creation ➔ Application ➔ Interview ➔ Scoring ➔ Top-5 Board ➔ HR Selection)

---

## 🔑 Pre-Seeded Demo Accounts

The database seeds automatically upon server boot with realistic production records:

| Portal | Email | Password | Role / Details |
|---|---|---|---|
| **HR Recruiter Portal** | `hr@smartrecruit.io` | `recruiter123` | HR Admin at *Global Tech Solutions* |
| **Candidate Portal** | `alex.chen@example.com` | `candidate123` | Senior AI Engineer (Rank #1) |
| **Candidate Portal** | `elena.rostova@example.com` | `candidate123` | Full Stack Cloud Architect |
| **Candidate Portal** | `marcus.vance@example.com` | `candidate123` | Distributed Systems Engineer |

---

## 🛡️ Security & Multi-Tenant Isolation

1. **Dedicated Independent Portals:** Separate login endpoints (`/candidate/login` vs `/hr/login`). Role switching buttons are strictly prohibited.
2. **Backend Role Enforcement:** Fastapi dependencies verify JWT claims (`require_candidate` and `require_hr`). Client-side state manipulation cannot bypass access controls.
3. **Tenant Segregation:** All job postings, applicant records, and deliberations are scoped by `organization_id`. Recruiters from Tenant A cannot access Tenant B.
4. **Blind Screening Mode:** Masks candidate names and demographics into randomized aliases (`Candidate #401`) to eliminate unconscious screening bias.

---

## 📊 Scoring Rubric & Ranking Model

### Turn-by-Turn AI Interview Dimensions
* **Technical Correctness & Competence:** 35%
* **Problem-Solving & Analytical Reasoning:** 25%
* **Job-Related Application of Skills:** 20%
* **Communication Clarity & Articulation:** 10%
* **Project & Experience Relevance:** 10%

### Top-5 Candidate Ranking Formula
$$\text{Composite Score} = (0.40 \times \text{Resume Match}) + (0.40 \times \text{Interview Score}) + (0.20 \times \text{Required Skills Coverage})$$

* If fewer than 5 eligible candidates exist for an opening, End-to-End displays the available pool without fabricating records.

---

## 🐳 Docker Production Deployment

To run with PostgreSQL in containerized production:

```bash
docker-compose up --build -d
```
* **Frontend:** `http://localhost:5173`
* **Backend API:** `http://localhost:8000`
* **PostgreSQL Database:** `localhost:5432`

