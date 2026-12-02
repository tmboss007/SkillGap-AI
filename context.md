# SkillGap AI — Persistent Development Context

> Read this file before making changes. It is the shared source of truth for AI coding assistants and team members when context switches.

## Project in one sentence
SkillGap AI compares evidence in a candidate profile with competencies in a target job description, explains gaps, and produces a prioritized learning roadmap.

## Current objective
Deliver a working hackathon MVP within **3 hours**. Prioritize a complete, reliable end-to-end flow over breadth or polish.

## Product guardrails
- This is career guidance, not a hiring decision or employability verdict.
- “Missing” means **not demonstrated in the supplied profile**, not proof the person lacks the skill.
- Never infer skill mastery from a keyword alone.
- Use `unverified` when evidence is insufficient.
- Do not invent candidate experience, job requirements, credentials, or learning resources.
- Do not use protected traits in assessment.
- Do not persist resume/profile text in the MVP.

## MVP scope
Required: target role + candidate profile text + job description → analysis → matched/partial/missing/unverified skills → transparent weighted coverage estimate → prioritized roadmap.
Optional only after required flow works: PDF extraction, evidence snippets, project recommendation, charts.
Out of scope: auth, database, scraping, model training, multi-agent system, general chatbot.

## Default stack and architecture
- Frontend: React + Vite + TypeScript.
- Backend: Python + FastAPI.
- AI: one server-side LLM provider adapter.
- No database.
- One endpoint: `POST /api/analyze`.
- Backend validates model output and computes score deterministically.
- Frontend must have sample/demo input and retain form data on errors.

## Score policy
Importance weights: critical=3, important=2, nice_to_have=1.
Match values: matched=1.0, partial=0.5, missing=0.0, unverified=0.0 (conservative).
`score = weighted match sum / total weight * 100`.
Label it **“Requirement coverage estimate—not a hiring prediction.”**
Never trust an LLM-generated score.

## API contract
Request fields:
- `target_role: string`
- `candidate_profile: string`
- `job_description: string`

Response fields:
- `target_role`
- `summary`
- `readiness_score` (backend-computed integer 0–100)
- `score_label`
- `skills[]` (name, importance, status, match_value, candidate_evidence, requirement, explanation)
- `roadmap[]` (order, title, skills, activity, deliverable)
- `project_recommendation` (title, description, skills_covered)

Freeze this contract early. If changing it, update frontend, backend, and this file together.

## Development workflow
1. Check current repo state before editing.
2. Read this file and the relevant spec/architecture section.
3. Make focused changes; do not rewrite unrelated files.
4. Keep frontend and backend contracts synchronized.
5. Run the smallest relevant test/build after changes.
6. Update this file’s **Current status / decisions** section when a durable decision changes.
7. Communicate exact files changed, commands run, and blockers to teammates.

## Collaboration rules
- Assign file ownership; avoid concurrent edits to the same file.
- Use small commits or clearly named changes.
- Do not change dependencies or stack without team agreement.
- Never commit `.env`, API keys, tokens, or private resume data.
- If blocked for 10 minutes, report the blocker and use the fallback plan.
- No new features during final 20 minutes.

## Current status / decisions
- Initial baseline documents created.
- Stack is a default recommendation and should be confirmed at kickoff.
- Provider/model remains undecided until available credentials are checked.
- Demo must work with fixture data if API access is unavailable.
- Update this section as implementation proceeds.

## Quick start (fill in when implementation is confirmed)
- Backend command: `uvicorn app.main:app --reload --port 8000`
- Frontend command: `npm run dev`
- Required environment variables: `LLM_API_KEY`, `LLM_MODEL`, `FRONTEND_ORIGIN`
- Demo path: load sample → analyze → inspect gaps → inspect roadmap
