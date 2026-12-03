# SkillGap AI — Project Specification

> **Purpose:** Deliver a focused, reliable career competency diagnostic and learning-resource platform powered by the xAI Grok API.
> **Product principle:** Compare demonstrated resume evidence against target job requirements, explain gaps honestly, and recommend credible next-step resources without making hiring predictions.

## 1. Problem

Graduates may have degrees, certificates, and academic projects, yet lack competencies expected by employers. SkillGap AI analyzes a candidate's actual resume evidence against a target job role and optional job posting, identifies gaps, and recommends tailored learning resources and practical projects.

## 2. Core User Flow

1. **Upload Resume**
   - Upload a resume as a PDF (`POST /api/extract-pdf`), using `pypdf` for text-based PDFs and local OCR (`pypdfium2` + `rapidocr-onnxruntime`) as fallback for scanned/image-based PDFs.
   - Preserve structural headings (`Skills`, `Education`, `Experience`, `Projects`) where possible.
   - Provide a manual text-entry/edit textarea when a user prefers to paste or refine extracted text.

2. **Choose Target Job Domain**
   - Select a target role domain (`Software Engineer`, `Data Analyst`, `Machine Learning Engineer`, `DevOps Engineer`, `Full-Stack Developer`) or enter a custom job title.
   - Optionally paste a job description.
   - If a job description is provided, use it as the primary source of requirements; otherwise, use the selected target role and a supplementary role-specific requirements baseline.

3. **Analyze Candidate Skills (Grok API)**
   - Send resume text, target role, and optional job description to FastAPI `POST /api/analyze`.
   - Call the **xAI Grok API** (`XAI_API_KEY`) server-side to identify demonstrated candidate skills/tools/projects and compare them against job requirements.
   - Treat resume and job description inputs strictly as untrusted data.
   - Distinguish *"not demonstrated in the resume"* from *"candidate does not have this skill"*.

4. **Show a Structured Gap Analysis**
   - Target job title, requirements source indicator, and brief role summary.
   - Candidate skills identified from the resume.
   - Skills categorized into `matched`, `partial`, `missing` (not demonstrated in resume), and `unverified` (could not be confidently assessed).
   - Supporting evidence from the resume and why each gap matters for the target role.
   - Deterministic **Requirement Coverage Estimate** with the disclaimer:
     *“This is an estimate of requirement coverage based on the information provided, not a hiring prediction.”*

5. **Recommend Learning Resources**
   - Use the Grok API to recommend learning resources tailored to the candidate’s identified gaps and target role.
   - For each priority gap, provide:
     - Skill to learn
     - Why it matters for the target role
     - Recommended learning resource(s) with title, provider, and direct URL when confirmed — or explicitly labeled as a **search suggestion** when a reliable URL cannot be confirmed (never fabricate URLs)
     - Suggested learning activity
     - Practical deliverable or project to demonstrate the skill
   - Recommend a practical capstone project combining multiple priority skills.

6. **Cross-Verify Skills via Targeted Assessment**
   - Generate a targeted quiz from the gap analysis (`matched`, `unverified`, and `partial` skills) tailored to the candidate's resume and target role.
   - Evaluate candidate answers deterministically on the backend, update skill verification statuses (confirming `matched`, promoting verified `unverified`/`partial` skills, or flagging failed claims as `unverified`), and recompute the **Requirement Coverage Estimate**.

## 3. Scope & Guardrails

### In Scope
- Single-page React + Vite + TypeScript dashboard connected to FastAPI.
- PDF upload with text extraction + OCR fallback, plus manual editing.
- Target domain presets + custom role title + optional job description.
- Grok API (`XAI_API_KEY`) isolated in `backend/app/llm_client.py` with structured JSON validation and retry-once repair.
- Clear, recoverable errors for missing `XAI_API_KEY`, timeouts, rate limits, and invalid responses — never silently replacing failed Grok calls with heuristic output.
- Explicit, opt-in **Demo Mode** clearly labeled in the UI as **not a Grok-powered analysis**.
- Session-only exports (Copy Roadmap, Markdown Report download, Print/PDF) and interactive roadmap checklist.

### Out of Scope
- Authentication, user accounts, database persistence, live job scraping, model training, general-purpose career chatbot.

## 4. Assessment Semantics & Deterministic Scoring

- `matched` (`1.0`): evidence in resume supports required competency at the expected level.
- `partial` (`0.5`): related evidence exists, but scope or depth is below the requirement.
- `missing` (`0.0`): not demonstrated in the supplied resume.
- `unverified` (`0.0` conservative): skill is listed or mentioned without sufficient context/proof to verify proficiency.

Weights: `critical = 3`, `important = 2`, `nice_to_have = 1`.
Formula: `readiness_score = round(sum(weight * match_value) / sum(weight) * 100)`.

## 5. Privacy and Safety

- Process uploaded PDFs and resume text in memory only; never persist or log resume/JD text.
- Keep `XAI_API_KEY` exclusively in backend environment variables.
- Do not use protected traits or claim hiring probability.
