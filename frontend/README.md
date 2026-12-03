# SkillGap AI — Frontend

Vanilla HTML, CSS, and JavaScript frontend for the SkillGap AI resume-to-job gap analysis workflow.

## Included
- PDF upload, drag-and-drop, validation, and client-side text extraction with PDF.js.
- Manual resume/profile text fallback.
- Target job title/domain and optional job description input.
- POST request to the FastAPI backend at `/api/analyze`.
- Structured results: coverage estimate, matched/partial/missing/unverified competencies, evidence, learning roadmap/resources, and project recommendation.
- Recoverable inline API/error states; user inputs are retained after a failed request.

## Run
1. Start the FastAPI backend on `http://localhost:8000` (or configure another URL below).
2. Serve this folder using a local static server, for example `python -m http.server 5500` from this directory.
3. Open `http://localhost:5500` in your browser.

For local development, PDF.js and Google Fonts are loaded from CDNs, so an internet connection is required for those assets.

## Backend configuration
The default API base URL is `http://localhost:8000`. To override it, set this before `app.js` loads:

```html
<script>window.SKILLGAP_API_BASE_URL = "http://localhost:8000";</script>
<script src="app.js"></script>
```

The frontend sends JSON with this shape:

```json
{
  "resume_text": "Extracted or pasted resume text",
  "target_role": "Machine Learning Engineer",
  "job_description": "Optional job posting text"
}
```

Expected endpoint: `POST /api/analyze`. The UI accepts the response fields `requirement_coverage_estimate` (or `coverage_score`/`score`), `competencies` (or `skills_analysis`), `roadmap` (or `learning_roadmap`/`learning_resources`), and `project_recommendation`. See the project backend schemas for the canonical contract and adjust the response mapping in `app.js` if needed.

## Privacy note
Resume text is extracted in the browser, then sent to the configured backend for analysis. The frontend does not persist the resume or API key. Ensure the backend's privacy and retention behavior matches the product's privacy statements.
