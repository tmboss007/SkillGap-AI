# SkillGap AI — 3-Hour Implementation Plan

## Operating rules

1. **Build a working vertical slice first.** Form → API → result display.
2. Use mock data immediately so frontend work never waits for AI.
3. Freeze the request/response contract by minute 20.
4. One person owns integration and the shared branch.
5. Do not add features until the P0 checklist works.
6. If a task is blocked for 10 minutes, use the fallback and continue.
7. Keep the final 20 minutes for integration, testing, and demo rehearsal.

## Team split

For 3 people:
- **Developer A — Frontend:** input form, loading/error states, dashboard.
- **Developer B — Backend/LLM:** FastAPI endpoint, prompt, provider call, validation.
- **Developer C — Assessment/integration:** scoring, schemas, sample data, testing, integration support.

For 4 people:
- A: frontend form
- B: dashboard/results
- C: backend + LLM
- D: scoring/schema, sample data, integration/testing

One person must be designated integration owner. Avoid multiple people editing the same files.

## Timeline

### 00:00–00:10 — Kickoff
- Confirm stack and provider access.
- Create repository and folders.
- Assign owners.
- Agree on API contract below.
- Add `context.md`, `.gitignore`, `.env.example`.

**Checkpoint:** Everyone can state their deliverable and file ownership.

### 00:10–00:25 — Skeleton and mock
- Frontend creates form and renders hardcoded sample results.
- Backend creates FastAPI app, health endpoint, request/response schemas.
- Assessment owner writes deterministic scoring function and sample fixture.

**Checkpoint:** UI is visible; backend starts; schema is frozen.

### 00:25–00:55 — First vertical slice
- Frontend submits form to `POST /api/analyze`.
- Backend initially returns fixture response.
- Render score, statuses, roadmap.
- Verify CORS and local run commands.

**Checkpoint:** End-to-end works without an LLM.

### 00:55–01:35 — AI integration
- Implement provider call server-side.
- Extract job requirements and candidate evidence.
- Validate structured output.
- Compute score in backend.
- Add timeout and one retry for invalid JSON.

**Checkpoint:** Real analysis works for one sample input. If provider integration is blocked, keep the fixture path and improve the deterministic demo.

### 01:35–02:05 — Product completeness
- Add evidence snippets and clear status language.
- Add project recommendation.
- Add input validation and helpful errors.
- Add PDF upload only if pasted-text flow is stable; otherwise skip.

**Checkpoint:** All P0 features work; no new architecture.

### 02:05–02:30 — Integration and bug fixing
- Test empty inputs, long inputs, provider error, and a second job role.
- Fix UI/backend mismatches.
- Confirm score is deterministic and visible with caveat.
- Confirm API key is not in frontend or Git.

**Checkpoint:** Demo flow succeeds twice consecutively.

### 02:30–02:45 — Visual polish
- Improve spacing, hierarchy, status labels, responsive layout.
- Ensure loading indicator and error state are clear.
- Remove dead buttons and unfinished sections.

### 02:45–03:00 — Demo rehearsal and freeze
- Stop feature development.
- Run from a clean start.
- Rehearse a 2-minute demo.
- Prepare backup screenshots or fixture mode.
- Confirm all team members know the explanation.

## API contract (freeze early)

Request:
```json
{
  "target_role": "Machine Learning Engineer",
  "candidate_profile": "...",
  "job_description": "..."
}
```

Response:
```json
{
  "target_role": "...",
  "summary": "...",
  "readiness_score": 0,
  "score_label": "Requirement coverage estimate",
  "skills": [],
  "roadmap": [],
  "project_recommendation": {}
}
```

Skill object:
```json
{
  "name": "Docker",
  "importance": "important",
  "status": "missing",
  "match_value": 0,
  "candidate_evidence": "",
  "requirement": "Containerization experience",
  "explanation": "..."
}
```

## P0 completion checklist

- [ ] Target role, candidate profile, job description fields exist.
- [ ] Sample input button works.
- [ ] Analyze button calls backend.
- [ ] Backend returns valid structured results.
- [ ] Skill statuses render.
- [ ] Score computed by code, not model.
- [ ] Roadmap is prioritized and actionable.
- [ ] Loading and error states work.
- [ ] Demo can run without PDF upload.
- [ ] Setup instructions are accurate.

## Cut line / fallback order

If behind schedule, cut in this order:
1. PDF upload.
2. Charts (use simple progress bars).
3. Evidence excerpts (retain concise explanations).
4. Project recommendation (keep roadmap).
5. Live LLM (use clearly labeled demo fixture).

Never cut:
- Working end-to-end flow.
- Skill gap categories.
- Honest score labeling.
- A clear explanation of what the system does.

## Demo script (about 2 minutes)

1. “A degree and a job listing do not guarantee that the candidate has the required competencies.”
2. Load sample candidate and target job.
3. Run analysis.
4. Show matched skills and evidence.
5. Show missing/partial/unverified requirements.
6. Explain that the score is weighted requirement coverage, not a hiring prediction.
7. Show the ordered roadmap and project that develops multiple gaps.
8. Close: “SkillGap AI turns a static mismatch into an actionable learning path.”

## After the hackathon (not MVP)
- Skill verification quiz.
- Saved progress and multiple career paths.
- Curated course links.
- Resume parsing improvements.
- Skill taxonomy and dependency graph.
- Feedback loop to improve recommendations.
