# SkillGap AI — Technical Architecture

## 1. Architecture Decision

- **Frontend:** React + Vite + TypeScript single-page dashboard preserving a clean, accessible career-intelligence UI.
- **Backend:** Python + FastAPI + Pydantic modular monolith.
- **PDF & OCR Ingestion:** `pypdf` for text-based PDFs, falling back to `pypdfium2` page rendering + `rapidocr-onnxruntime` OCR for scanned/image-based PDFs.
- **AI Provider:** **xAI Grok API** (`https://api.x.ai/v1/chat/completions`, authenticated via `XAI_API_KEY`) isolated in `backend/app/llm_client.py` using structured JSON output.

## 2. System Diagram

```text
Browser (React + Vite)
  ├─ 1. Resume PDF upload OR manual profile text
  ├─ 2. Target role selector / custom role + optional job description
  ├─ 3. Loading & recoverable error states (plus explicit opt-in Demo Mode)
  └─ 4. Gap dashboard + deterministic score + Grok learning resources
       |                                      |
       | POST /api/extract-pdf                | POST /api/analyze
       v                                      v
FastAPI Backend
  ├─ pdf_extractor (in main.py / helper):
  │    ├─ pypdf text extraction (structure-preserving)
  │    └─ pypdfium2 + rapidocr-onnxruntime OCR fallback
  ├─ analyzer.py:
  │    ├─ Supplementary role requirements baseline (when JD omitted)
  │    ├─ Untrusted-data prompt builder
  │    ├─ Grok structured JSON call + schema validation + 1 repair retry
  │    └─ Explicit opt-in Demo Mode (never silent fallback on Grok failure)
  ├─ llm_client.py:
  │    └─ Isolated xAI Grok API client (XAI_API_KEY, timeout, rate limit & error mapping)
  └─ scoring.py:
       └─ Deterministic weighted coverage calculation
```

## 3. Repository Layout

```text
SkillGap AI/
├── context.md
├── README.md
├── PROJECT.md
├── TECHNICAL_ARCHITECTURE.md
├── IMPLEMENTATION_PLAN.md
├── .gitignore
├── .env.example
├── frontend/
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       ├── App.tsx
│       ├── api.ts
│       ├── types.ts
│       ├── sampleData.ts
│       ├── index.css
│       ├── utils/
│       │   └── reportExport.ts
│       └── components/
│           ├── InputForm.tsx
│           ├── ResultsDashboard.tsx
│           ├── SkillList.tsx
│           └── Roadmap.tsx
└── backend/
    ├── requirements.txt
    ├── app/
    │   ├── main.py
    │   ├── schemas.py
    │   ├── analyzer.py
    │   ├── scoring.py
    │   └── llm_client.py
    └── tests/
        └── test_api.py
```

## 4. API Contracts

### `POST /api/extract-pdf`
Accepts multipart `.pdf` (`<= 5 MB`). Returns:
```json
{
  "filename": "resume.pdf",
  "page_count": 1,
  "character_count": 1850,
  "truncated": false,
  "ocr_used": false,
  "extraction_method": "pdf_text",
  "extracted_text": "..."
}
```

### `POST /api/assessment/generate`
Generates a targeted multiple-choice cross-verification quiz from the candidate's `matched`, `unverified`, and `partial` skills. Uses HMAC-signed `question_token` values so answers are not exposed to the browser before submission.

### `POST /api/assessment/evaluate`
Verifies submitted answers against `question_token`s, updates skill verification statuses deterministically (`scoring.py`), recalculates `verified_readiness_score` + `score_delta`, and returns per-question explanations.

### `POST /api/resume/tailor`
Generates an evidence-grounded, ATS-tailored resume from the candidate's real experience, education, and verified skills aligned with the target role/job description—explicitly listing omitted missing skills rather than fabricating experience, with Markdown export and print-ready formatting.

### `POST /api/analyze`

Request:
```json
{
  "target_role": "Machine Learning Engineer",
  "candidate_profile": "Education...\nProjects...",
  "job_description": "",
  "demo_mode": false
}
```
- `job_description` is optional. When blank, backend supplies a supplementary role-specific baseline for `target_role` and Grok analyzes against those expectations.
- `demo_mode` defaults to `false`. When `false` and `XAI_API_KEY` is missing or Grok fails, the backend returns a clear HTTP error rather than silently substituting heuristic results.

Response:
```json
{
  "target_role": "Machine Learning Engineer",
  "job_requirements_source": "role_baseline",
  "summary": "...",
  "candidate_skills": ["Python", "SQL", "Pandas", "Scikit-learn"],
  "readiness_score": 47,
  "score_label": "This is an estimate of requirement coverage based on the information provided, not a hiring prediction.",
  "skills": [
    {
      "name": "Python",
      "importance": "critical",
      "status": "matched",
      "match_value": 1.0,
      "candidate_evidence": "Built a Python classification project",
      "requirement": "Strong Python programming",
      "explanation": "..."
    }
  ],
  "roadmap": [
    {
      "order": 1,
      "skill": "FastAPI Model Serving",
      "title": "Build a validated model-serving API",
      "why_it_matters": "Production ML roles require packaging models behind reliable HTTP APIs.",
      "skills": ["FastAPI", "Pydantic"],
      "resources": [
        {
          "title": "FastAPI Official Tutorial",
          "provider": "FastAPI Documentation",
          "url": "https://fastapi.tiangolo.com/tutorial/",
          "is_search_suggestion": false,
          "search_query": null
        }
      ],
      "activity": "...",
      "deliverable": "A tested inference endpoint"
    }
  ],
  "project_recommendation": {
    "title": "...",
    "description": "...",
    "skills_covered": ["FastAPI", "Docker"]
  },
  "analysis_mode": "grok_ai",
  "mode_notice": null,
  "score_breakdown": {
    "total_weight": 19,
    "achieved_weight": 9.0,
    "matched_count": 3,
    "partial_count": 1,
    "missing_count": 3,
    "unverified_count": 1
  }
}
```

## 5. Grok Integration & Failure Handling

- `llm_client.py` connects to `https://api.x.ai/v1/chat/completions` using `XAI_API_KEY` and `XAI_MODEL` (default `grok-4.3`), requesting structured JSON (`response_format`).
- Prompt rules require Grok NOT to invent URLs: if a direct URL cannot be verified with high confidence, set `url: null`, `is_search_suggestion: true`, and supply a specific `search_query`.
- Error mapping:
  - Missing `XAI_API_KEY` (with `demo_mode=false`): HTTP `503` telling the user how to configure `XAI_API_KEY` or explicitly launch Demo Mode.
  - Rate limit (`429`): HTTP `429` recoverable error.
  - Timeout: HTTP `504` recoverable error.
  - Auth failure / upstream error / invalid JSON after 1 repair retry: HTTP `502` recoverable error without exposing API keys or stack traces.

## 6. Environment Configuration

`.env.example`:
```env
XAI_API_KEY=
XAI_MODEL=grok-4.3
XAI_BASE_URL=https://api.x.ai/v1
XAI_TIMEOUT_SECONDS=45
FRONTEND_ORIGIN=http://localhost:5173
```
Never commit `.env`.
