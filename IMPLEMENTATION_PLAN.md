# SkillGap AI — Implementation Plan

## Architecture & Execution Principles

1. **Follow the 5-step user journey end to end:** Upload Resume (PDF + OCR fallback / manual) -> Choose Target Job Domain (+ optional JD) -> Analyze via Grok API -> Structured Gap Dashboard -> Learning Resource Recommendations.
2. **Isolate Grok in `backend/app/llm_client.py`:** Read `XAI_API_KEY` from environment, validate structured JSON responses against Pydantic schemas, retry once on invalid JSON, and surface clear recoverable errors on missing keys, timeouts, rate limits, or upstream failures.
3. **Never silently fall back on Grok failure:** Demo mode is strictly opt-in (`demo_mode: true`) and visibly badged in the UI as **not Grok-powered**.
4. **Deterministic backend scoring:** `scoring.py` always computes `readiness_score` and enforces the exact coverage disclaimer.
5. **No fabricated links:** Learning resources with unconfirmed URLs must be flagged `is_search_suggestion: true` with a search query rather than guessing URLs.

## Implementation Phases

### Phase 1 — Documentation & Contract Alignment
- Update `context.md`, `PROJECT.md`, `TECHNICAL_ARCHITECTURE.md`, and `IMPLEMENTATION_PLAN.md`.
- Freeze updated Pydantic schemas (`PdfExtractResponse`, `AnalyzeRequest` with optional `job_description` & `demo_mode`, `LearningResource`, `AnalyzeResponse` with `candidate_skills` & `job_requirements_source`).

### Phase 2 — Backend Upgrade
- Install `pypdfium2`, `pillow`, and `rapidocr-onnxruntime` in `backend/.venv`.
- Upgrade `POST /api/extract-pdf` in `backend/app/main.py` with structure-preserving text cleanup and OCR fallback for scanned/image-based PDFs.
- Refactor `backend/app/llm_client.py` specifically for xAI Grok (`XAI_API_KEY`, `https://api.x.ai/v1`, structured JSON output, explicit error types for missing key / rate limit / timeout / auth / upstream).
- Update `backend/app/analyzer.py`:
  - Supplementary role-specific requirement baselines when `job_description` is omitted.
  - Grok prompt enforcing untrusted-data boundaries, `candidate_skills` extraction, gap rationale, and honest learning resources (`url` vs `is_search_suggestion`).
  - Strict separation between Grok mode (`demo_mode=False`) and explicit opt-in Demo Mode (`demo_mode=True`).
- Expand `backend/tests/test_api.py` covering OCR fallback, optional job description, Grok structured output + error states (missing key, 429, timeout, invalid JSON), and explicit Demo Mode.

### Phase 3 — Frontend Upgrade
- Preserve existing visual design system (`frontend/src/index.css`) and export utilities (`reportExport.ts`).
- Update `InputForm.tsx`:
  - Resume PDF upload displaying extraction method (`PDF Text` vs `OCR Fallback`) + manual text editing.
  - Target role selector dropdown/chips (`Software Engineer`, `Data Analyst`, `Machine Learning Engineer`, `DevOps Engineer`, `Full-Stack Developer`, `Custom`) + editable job title.
  - Optional job description textarea with clear helper copy explaining role baseline behavior when left blank.
  - Recoverable error alert featuring a one-click **"Try Offline Demo Mode (Not Grok-powered)"** button when Grok is unconfigured or unavailable, plus a Demo Mode toggle/button when `XAI_API_KEY` is unset.
- Update `ResultsDashboard.tsx` & `Roadmap.tsx`:
  - Clear Grok vs Demo Mode banner (`Demo Mode — Not Grok-powered`).
  - Identified **Candidate Skills** tag section from resume.
  - Exact Requirement Coverage Estimate disclaimer.
  - Learning resource cards per priority gap showing title, provider, verified direct link OR explicit **Search Suggestion** badge, learning activity, and practical deliverable.

### Phase 4 — Verification
- Run `backend/.venv/Scripts/python.exe -m pytest -v`.
- Run `npm run build` in `frontend/`.
- Restart backend and frontend servers connected together and verify live behavior.
