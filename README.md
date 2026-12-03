# SkillGap AI

**SkillGap AI** is a full-stack career competency diagnostic, skill verification, and ATS-tailored resume platform built with **FastAPI** and a **vanilla HTML/CSS/JS** frontend.

> **Disclaimer:** *This is an estimate of requirement coverage based on the information provided, not a hiring prediction.*

---

## Core Features

1. **PDF Resume Upload + OCR Fallback (`POST /api/extract-pdf`):**
   - Extracts resume text in-browser via PDF.js and automatically falls back to backend `pypdf` + `pypdfium2` + `rapidocr-onnxruntime` OCR for scanned or image-based PDFs.
   - Supports manual resume/profile pasting and editing.
2. **Target Job Domain & Optional Job Description (`POST /api/analyze`):**
   - Quick-pick job domain chips (`SWE`, `DS`, `VLSI`, `MLE`, `DevOps`, `Frontend`, `Backend`, `DA`) or custom role title.
   - Uses a pasted job description as the primary source of requirements, or falls back to role-specific baselines when left blank.
3. **AI-Powered Gap Analysis (`backend/app/llm_client.py`, `analyzer.py`):**
   - Auto-detects `xai-` (**xAI Grok**, `https://api.x.ai/v1`) and `gsk_` (**Groq**, `https://api.groq.com/openai/v1`) keys from `XAI_API_KEY` in `backend/.env`.
   - Identifies `candidate_skills`, classifies requirements into `matched`, `partial`, `missing` (*not demonstrated in resume*), and `unverified` (bare keywords without project proof), and recommends learning resources (with explicit **Search Suggestion** badges when direct URLs aren't confirmed) plus a practical project.
   - Surfaces recoverable HTTP errors rather than silently substituting heuristic output; includes an explicit opt-in **Demo Mode (Offline, Not Grok-powered)**.
4. **Deterministic Weighted Coverage Scoring (`backend/app/scoring.py`):**
   - Computes `readiness_score` (`0–100`) in backend code (`critical = 3`, `important = 2`, `nice_to_have = 1`; `matched = 1.0`, `partial = 0.5`, `missing = 0.0`, `unverified = 0.0`).
5. **Skill Cross-Verification Assessment (`POST /api/assessment/generate`, `/api/assessment/evaluate`):**
   - Generates targeted scenario/applied MCQs on the candidate's `matched`, `unverified`, and `partial` skills using HMAC-signed `question_token`s.
   - Evaluates answers deterministically, promotes verified skills or flags unconfirmed claims, and recalculates the **Verified Coverage Score**.
6. **Evidence-Grounded ATS Resume Tailor (`POST /api/resume/tailor`):**
   - Generates a role-targeted resume using only factual experience, education, and verified skills—explicitly listing omitted missing skills rather than fabricating experience—with **Copy Markdown**, **Download (.md)**, and **Print / Save PDF**.

---

## Local Setup & Run

### 1. Configure Environment

Copy `.env.example` to `backend/.env`:

```env
XAI_API_KEY=your_api_key_here
FRONTEND_ORIGIN=http://localhost:5173,http://localhost:5174
```

### 2. Start Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8002
```

### 3. Start Frontend (Static Server)

```powershell
cd frontend
..\backend\.venv\Scripts\python.exe -m http.server 5174 --bind 0.0.0.0
```

Open **`http://localhost:5174/`** in your browser. *(To point at a different backend port, set `window.SKILLGAP_API_BASE_URL` before `app.js` loads.)*

---

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
