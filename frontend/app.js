"use strict";

// Configure this to the FastAPI server URL if the frontend is hosted separately.
const API_BASE_URL = window.SKILLGAP_API_BASE_URL || "http://127.0.0.1:8002";
if (window.pdfjsLib) {
  pdfjsLib.GlobalWorkerOptions.workerSrc =
    "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js";
}
const $ = id => document.getElementById(id);
const uploadZone = $("uploadZone"),
  resumeFile = $("resumeFile"),
  uploadIdle = $("uploadIdle"),
  uploadDone = $("uploadDone"),
  doneName = $("doneName");

let currentFile = null;
let lastAnalysisState = null;
let activeQuizState = null;

uploadZone.addEventListener("click", e => {
  if (e.target.id !== "doneClear") resumeFile.click();
});
uploadZone.addEventListener("keydown", e => {
  if (e.key === "Enter" || e.key === " ") {
    e.preventDefault();
    resumeFile.click();
  }
});
resumeFile.addEventListener("change", e => setFile(e.target.files[0]));
uploadZone.addEventListener("dragover", e => {
  e.preventDefault();
  uploadZone.classList.add("drag-over");
});
uploadZone.addEventListener("dragleave", () => uploadZone.classList.remove("drag-over"));
uploadZone.addEventListener("drop", e => {
  e.preventDefault();
  uploadZone.classList.remove("drag-over");
  const f = e.dataTransfer.files[0];
  if (f && (f.type === "application/pdf" || f.name.toLowerCase().endsWith(".pdf"))) setFile(f);
  else toast("Please choose a PDF file.");
});
$("doneClear").addEventListener("click", e => {
  e.stopPropagation();
  clearFile();
});

function setFile(file) {
  if (!file) return;
  if (!(file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")))
    return toast("Please choose a PDF file.");
  if (file.size > 10 * 1024 * 1024) return toast("PDF must be 10 MB or smaller.");
  currentFile = file;
  doneName.textContent = file.name.length > 36 ? file.name.slice(0, 33) + "…" : file.name;
  uploadIdle.style.display = "none";
  uploadDone.style.display = "flex";
  clearError();
}

function clearFile() {
  currentFile = null;
  resumeFile.value = "";
  uploadIdle.style.display = "";
  uploadDone.style.display = "none";
}

document.querySelectorAll(".qr-chip").forEach(chip =>
  chip.addEventListener("click", () => {
    $("roleInput").value = chip.dataset.role;
    document.querySelectorAll(".qr-chip").forEach(c => c.classList.toggle("active", c === chip));
  }),
);
$("analyzeBtn").addEventListener("click", () => runAnalysis(false));
$("btnBack").addEventListener("click", () => {
  $("stateIdle").style.display = "";
  $("stateLoading").style.display = "none";
  $("stateResults").style.display = "none";
});
$("jumpToQuizBtn").addEventListener("click", () => {
  $("assessmentSection").scrollIntoView({ behavior: "smooth", block: "start" });
  if (!activeQuizState && $("quizResults").style.display === "none") {
    startVerificationQuiz(lastAnalysisState?.analysis_mode === "demo_mode");
  }
});
$("jumpToTailorBtn").addEventListener("click", () => {
  $("tailoredResumeSection").scrollIntoView({ behavior: "smooth", block: "start" });
  if ($("tailorOutput").style.display === "none") {
    generateTailoredResume(lastAnalysisState?.analysis_mode === "demo_mode");
  }
});
$("startQuizBtn").addEventListener("click", () => {
  startVerificationQuiz(lastAnalysisState?.analysis_mode === "demo_mode");
});
$("tailorResumeBtn").addEventListener("click", () => {
  generateTailoredResume(lastAnalysisState?.analysis_mode === "demo_mode");
});

async function runAnalysis(demoMode = false) {
  clearError();
  const role = $("roleInput").value.trim();
  const pasted = $("profileText").value.trim();
  if (!currentFile && !pasted)
    return showError("Upload a PDF resume or paste your resume/profile text first.");
  if (!role) return showError("Enter the job title or domain you want to apply for.");
  const button = $("analyzeBtn");
  button.disabled = true;
  showLoading(currentFile ? "Extracting resume text (PDF / OCR)…" : "Preparing profile…");
  try {
    const resumeText = currentFile ? await extractPDF(currentFile) : pasted;
    if (!resumeText.trim())
      throw new Error(
        "No readable text was found. Try a clearer PDF or paste your resume text manually.",
      );
    if (currentFile && !$("profileText").value.trim()) {
      $("profileText").value = resumeText;
    }
    showLoading(
      demoMode
        ? "Running offline Demo Mode analysis (not Grok-powered)…"
        : "Analyzing competencies and learning resources with AI…",
    );
    const jobDescription = $("jobDescription").value.trim() || "";
    const response = await fetch(`${API_BASE_URL}/api/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        candidate_profile: resumeText,
        resume_text: resumeText,
        target_role: role,
        job_description: jobDescription,
        demo_mode: Boolean(demoMode),
      }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(
        payload.detail || payload.message || `Analysis request failed (${response.status}).`,
      );
    }
    renderResults(payload, resumeText, jobDescription);
  } catch (err) {
    console.error(err);
    showIdle();
    const message =
      err instanceof TypeError
        ? `Could not connect to the SkillGap AI backend at ${API_BASE_URL}. Make sure FastAPI is running and CORS allows this frontend.`
        : err.message || "Analysis failed. Please try again.";
    showError(message, !demoMode);
  } finally {
    button.disabled = false;
  }
}

async function extractPDF(file) {
  let browserText = "";
  if (window.pdfjsLib) {
    try {
      const pdf = await pdfjsLib.getDocument({ data: await file.arrayBuffer() }).promise;
      const pages = [];
      for (let i = 1; i <= pdf.numPages; i++) {
        const page = await pdf.getPage(i),
          content = await page.getTextContent();
        let line = "",
          lines = [];
        for (const item of content.items) {
          const text = (item.str || "").trim();
          if (!text) continue;
          if (line && item.hasEOL) {
            lines.push(line);
            line = "";
          }
          line += (line ? " " : "") + text;
          if (item.hasEOL) {
            lines.push(line);
            line = "";
          }
        }
        if (line) lines.push(line);
        pages.push(lines.join("\n"));
      }
      browserText = pages.join("\n\n").trim();
    } catch (err) {
      console.warn("Browser PDF.js extraction failed, falling back to backend OCR:", err);
    }
  }

  if (browserText.replace(/\s+/g, "").length >= 40) {
    return browserText;
  }
  showLoading("Running backend PDF / OCR text extraction…");
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${API_BASE_URL}/api/extract-pdf`, {
    method: "POST",
    body: formData,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(
      data.detail || "Could not extract readable text from this PDF. Please paste text manually.",
    );
  }
  return (data.extracted_text || "").trim();
}

function renderSkillsSection(competencies) {
  const buckets = { matched: [], partial: [], missing: [], unverified: [] };
  competencies.forEach(item => {
    const status = normalizeStatus(item.status || item.match_status);
    (buckets[status] || buckets.unverified).push(item);
  });
  fillTags("Matched", buckets.matched);
  fillTags("Partial", buckets.partial);
  fillTags("Missing", buckets.missing);
  fillTags("Unverified", buckets.unverified);

  const details = $("detailsList");
  details.replaceChildren();
  competencies.forEach(item => {
    const card = document.createElement("article");
    card.className = "detail-item";
    const title = document.createElement("h3");
    title.textContent = item.skill || item.competency || item.name || "Requirement";
    const st = normalizeStatus(item.status || item.match_status);
    const status = document.createElement("span");
    status.className = `status-pill status-${st}`;
    status.textContent =
      st === "missing" ? "Not demonstrated" : st === "partial" ? "Partial" : st;
    const why = document.createElement("p");
    why.textContent = item.gap_explanation || item.explanation || item.why_it_matters || "";
    const evText = item.candidate_evidence || item.evidence;
    const evidence = document.createElement("p");
    evidence.className = "evidence";
    evidence.textContent = evText
      ? `Resume evidence: ${evText}`
      : item.evidence_citations
        ? `Resume evidence: ${[].concat(item.evidence_citations).join("; ")}`
        : "Not demonstrated in the supplied resume.";
    card.append(title, status, why, evidence);
    details.append(card);
  });
}

function renderResults(data, resumeText = "", jobDescription = "") {
  showResults();
  const role = data.target_role || data.role || $("roleInput").value.trim();
  const sourceLabel =
    data.job_requirements_source === "role_baseline"
      ? " · Target role baseline"
      : " · Supplied job posting";
  $("resultsFor").textContent = `Analysis for: ${role}${sourceLabel}`;

  const score =
    data.readiness_score ?? data.requirement_coverage_estimate ?? data.coverage_score ?? data.score;
  const scoreNum =
    typeof score === "object" && score !== null
      ? score.value ?? score.score ?? score.percentage
      : score;
  $("scoreBig").textContent = scoreNum == null ? "—" : `${Math.round(Number(scoreNum))}%`;
  $("scoreBar").style.width = `${Math.max(0, Math.min(100, Number(scoreNum) || 0))}%`;
  $("scoreComparison").style.display = "none";

  const isDemo = data.analysis_mode === "demo" || data.analysis_mode === "demo_mode";
  $("scoreGrade").textContent = isDemo
    ? "Demo Mode (Offline · Not Grok-powered)"
    : "Live AI Requirement Coverage";
  $("summaryText").textContent =
    data.summary ||
    data.candidate_summary ||
    "Analysis completed. Review the skill details and learning roadmap below.";

  const candidateSkills = data.candidate_skills || [];
  const csCard = $("candidateSkillsCard");
  const csBox = $("tagsCandidateSkills");
  if (candidateSkills.length > 0) {
    csCard.style.display = "";
    $("cntCandidateSkills").textContent = candidateSkills.length;
    csBox.replaceChildren();
    candidateSkills.forEach(skill => {
      const tag = document.createElement("span");
      tag.className = "tag tag-neutral";
      tag.textContent = skill;
      csBox.append(tag);
    });
  } else {
    csCard.style.display = "none";
  }

  const competencies =
    data.skills || data.competencies || data.skills_analysis || data.skill_analysis || [];
  renderSkillsSection(competencies);

  lastAnalysisState = {
    target_role: role,
    skills: competencies,
    candidate_profile: resumeText,
    job_description: jobDescription,
    analysis_mode: data.analysis_mode || "grok_ai",
    initial_score: Math.round(Number(scoreNum) || 0),
  };
  resetQuizUI();
  resetTailorUI();

  const roadmap = $("roadmapList");
  roadmap.replaceChildren();
  (data.roadmap || data.learning_roadmap || data.learning_resources || []).forEach(
    (item, index) => {
      const el = document.createElement("article");
      el.className = "rm-item";
      const content = document.createElement("div");
      content.className = "rm-text";
      const heading = document.createElement("strong");
      const label =
        item.skill && item.title && item.skill !== item.title
          ? `${item.skill} — ${item.title}`
          : item.skill || item.title || "Learning step";
      heading.textContent = `${index + 1}. ${label}`;
      const why = document.createElement("p");
      why.textContent = item.why_it_matters || item.reason || "";
      const activity = document.createElement("p");
      activity.textContent = item.learning_activity || item.activity || item.description || "";
      content.append(heading, why, activity);

      const resources = item.resources || (item.resource ? [item.resource] : []);
      resources.forEach(resource => {
        const resRow = document.createElement("div");
        resRow.className = "rm-resource-row";
        const provider = resource.provider ? ` (${resource.provider})` : "";
        if (resource.url && !resource.is_search_suggestion) {
          const link = document.createElement("a");
          link.textContent = `${resource.title || "Learning resource"}${provider} ↗`;
          link.href = resource.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          resRow.append(link);
        } else {
          const badge = document.createElement("span");
          badge.className = "search-badge";
          badge.textContent = "Search Suggestion";
          const query =
            resource.search_query ||
            `${resource.title || ""} ${resource.provider || ""}`.trim();
          const searchLink = document.createElement("a");
          searchLink.textContent = `${resource.title || query}${provider} ↗`;
          searchLink.href = `https://www.google.com/search?q=${encodeURIComponent(query)}`;
          searchLink.target = "_blank";
          searchLink.rel = "noopener noreferrer";
          resRow.append(badge, searchLink);
        }
        content.append(resRow);
      });

      const deliverableText = item.deliverable || item.practical_deliverable;
      if (deliverableText) {
        const deliverable = document.createElement("p");
        deliverable.textContent = `Deliverable: ${deliverableText}`;
        content.append(deliverable);
      }
      el.append(content);
      roadmap.append(el);
    },
  );

  const project = data.project_recommendation || data.project || null;
  const projectSkills = project?.skills_covered || project?.skills;
  $("projectRecommendation").textContent = project
    ? typeof project === "string"
      ? project
      : `${project.title || "Suggested project"}${project.description ? ` — ${project.description}` : ""}${projectSkills?.length ? ` Skills: ${[].concat(projectSkills).join(", ")}` : ""}`
    : "No project recommendation was returned.";

  if (isDemo) {
    showError(
      data.mode_notice ||
        "This result is from clearly labeled Demo Mode (not Grok-powered analysis).",
      false,
    );
  }
}

/* ── Skill Cross-Verification Assessment ─────────────────── */

function resetQuizUI() {
  activeQuizState = null;
  $("quizErrorBox").hidden = true;
  $("quizErrorBox").replaceChildren();
  $("quizLoading").style.display = "none";
  $("quizContainer").style.display = "none";
  $("quizContainer").replaceChildren();
  $("quizResults").style.display = "none";
  $("quizResults").replaceChildren();
  $("startQuizBtn").textContent = "Generate Verification Test →";
  $("startQuizBtn").disabled = false;
}

function showQuizError(message, offerDemoQuiz = false) {
  const box = $("quizErrorBox");
  box.replaceChildren();
  const msg = document.createElement("div");
  msg.textContent = message;
  box.append(msg);
  if (offerDemoQuiz) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn-demo-recover";
    btn.textContent = "Generate Demo Verification Test (Not Grok-powered)";
    btn.addEventListener("click", () => startVerificationQuiz(true));
    box.append(btn);
  }
  box.hidden = false;
}

async function startVerificationQuiz(demoMode = false) {
  if (!lastAnalysisState || !lastAnalysisState.skills.length) return;
  $("quizErrorBox").hidden = true;
  $("quizResults").style.display = "none";
  $("quizContainer").style.display = "none";
  $("quizLoading").style.display = "";
  $("quizLoadingMsg").textContent = demoMode
    ? "Preparing offline Demo verification questions…"
    : "Generating cross-verification questions for your matching skills…";
  $("startQuizBtn").disabled = true;

  try {
    const res = await fetch(`${API_BASE_URL}/api/assessment/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_role: lastAnalysisState.target_role,
        skills: lastAnalysisState.skills,
        candidate_profile: lastAnalysisState.candidate_profile,
        job_description: lastAnalysisState.job_description,
        demo_mode: Boolean(demoMode),
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Could not generate verification test (${res.status}).`);
    }
    activeQuizState = {
      questions: data.questions || [],
      answers: {},
      analysis_mode: data.analysis_mode,
    };
    renderQuizQuestions(data);
  } catch (err) {
    console.error(err);
    showQuizError(err.message || "Failed to generate verification test.", !demoMode);
  } finally {
    $("quizLoading").style.display = "none";
    $("startQuizBtn").disabled = false;
  }
}

function renderQuizQuestions(data) {
  const container = $("quizContainer");
  container.replaceChildren();

  if (data.analysis_mode === "demo_mode") {
    const notice = document.createElement("div");
    notice.className = "quiz-demo-banner";
    notice.textContent =
      "Demo Assessment Mode (Offline · Not Grok-powered) — generated from local verification bank.";
    container.append(notice);
  }

  const intro = document.createElement("p");
  intro.className = "quiz-intro";
  intro.textContent = `Answer ${data.questions.length} targeted question(s) across: ${data.tested_skills.join(", ")}.`;
  container.append(intro);

  const letters = ["A", "B", "C", "D"];

  data.questions.forEach((q, idx) => {
    const card = document.createElement("article");
    card.className = "quiz-q-card";

    const head = document.createElement("div");
    head.className = "quiz-q-head";

    const meta = document.createElement("div");
    meta.className = "quiz-q-meta";

    const skillBadge = document.createElement("span");
    skillBadge.className = "tag tag-neutral";
    skillBadge.textContent = q.skill_name;

    const statusBadge = document.createElement("span");
    const st = normalizeStatus(q.skill_status);
    statusBadge.className = `status-pill status-${st}`;
    statusBadge.textContent = `Resume: ${st}`;

    const diffBadge = document.createElement("span");
    diffBadge.className = "quiz-diff-pill";
    diffBadge.textContent = q.difficulty;

    meta.append(skillBadge, statusBadge, diffBadge);
    head.append(meta);

    const prompt = document.createElement("p");
    prompt.className = "quiz-q-text";
    prompt.textContent = `Q${idx + 1}. ${q.question}`;

    const optList = document.createElement("div");
    optList.className = "quiz-options";

    q.options.forEach((optText, optIdx) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "quiz-option-btn";
      btn.dataset.qid = q.id;
      btn.dataset.optIdx = String(optIdx);

      const letterSpan = document.createElement("span");
      letterSpan.className = "quiz-opt-letter";
      letterSpan.textContent = letters[optIdx];

      const textSpan = document.createElement("span");
      textSpan.textContent = optText;

      btn.append(letterSpan, textSpan);
      btn.addEventListener("click", () => {
        activeQuizState.answers[q.id] = optIdx;
        optList.querySelectorAll(".quiz-option-btn").forEach((el, i) => {
          el.classList.toggle("is-selected", i === optIdx);
        });
        $("quizErrorBox").hidden = true;
      });
      optList.append(btn);
    });

    card.append(head, prompt, optList);
    container.append(card);
  });

  const submitBtn = document.createElement("button");
  submitBtn.type = "button";
  submitBtn.id = "submitQuizBtn";
  submitBtn.className = "btn-run";
  submitBtn.innerHTML = "Submit Assessment &amp; Recalculate Score <span>→</span>";
  submitBtn.addEventListener("click", submitVerificationQuiz);
  container.append(submitBtn);

  container.style.display = "";
  $("startQuizBtn").textContent = "Regenerate Test";
}

async function submitVerificationQuiz() {
  if (!activeQuizState || !lastAnalysisState) return;
  const unanswered = activeQuizState.questions.filter(
    q => activeQuizState.answers[q.id] === undefined,
  );
  if (unanswered.length > 0) {
    showQuizError(
      `Please answer all questions before submitting (${unanswered.length} remaining).`,
      false,
    );
    return;
  }

  const submitBtn = $("submitQuizBtn");
  submitBtn.disabled = true;
  $("quizErrorBox").hidden = true;

  try {
    const payload = {
      target_role: lastAnalysisState.target_role,
      skills: lastAnalysisState.skills,
      answers: activeQuizState.questions.map(q => ({
        id: q.id,
        skill_name: q.skill_name,
        selected_index: activeQuizState.answers[q.id],
        question_token: q.question_token,
      })),
    };

    const res = await fetch(`${API_BASE_URL}/api/assessment/evaluate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Failed to evaluate assessment (${res.status}).`);
    }
    renderQuizEvaluation(data);
  } catch (err) {
    console.error(err);
    showQuizError(err.message || "Could not evaluate your submission.", false);
  } finally {
    submitBtn.disabled = false;
  }
}

function renderQuizEvaluation(data) {
  $("quizContainer").style.display = "none";
  const box = $("quizResults");
  box.replaceChildren();

  // Update main dashboard score & skill statuses dynamically!
  $("scoreBig").textContent = `${data.verified_readiness_score}%`;
  $("scoreBar").style.width = `${Math.max(0, Math.min(100, data.verified_readiness_score))}%`;
  $("scoreGrade").textContent =
    lastAnalysisState?.analysis_mode === "demo_mode"
      ? "Demo Mode · Cross-Verified Coverage"
      : "Cross-Verified Requirement Coverage";

  const deltaSign = data.score_delta > 0 ? `+${data.score_delta}` : `${data.score_delta}`;
  const compEl = $("scoreComparison");
  compEl.textContent = `Initial resume score: ${data.initial_readiness_score}% → Verified score: ${data.verified_readiness_score}% (${deltaSign}%)`;
  compEl.className = `score-comparison ${
    data.score_delta > 0 ? "delta-up" : data.score_delta < 0 ? "delta-down" : "delta-flat"
  }`;
  compEl.style.display = "";

  if (Array.isArray(data.updated_skills) && data.updated_skills.length > 0) {
    lastAnalysisState.skills = data.updated_skills;
    renderSkillsSection(data.updated_skills);
  }

  // Summary banner inside assessment card
  const banner = document.createElement("div");
  banner.className = "quiz-summary-banner";
  const scoreLine = document.createElement("div");
  scoreLine.className = "quiz-summary-score";
  scoreLine.textContent = `Quiz Score: ${data.correct_count}/${data.total_questions} (${data.quiz_score_percent}%) · Verified Coverage: ${data.verified_readiness_score}% (${deltaSign}% vs resume estimate)`;
  const feedbackLine = document.createElement("p");
  feedbackLine.className = "quiz-summary-feedback";
  feedbackLine.textContent = data.overall_feedback;
  banner.append(scoreLine, feedbackLine);
  box.append(banner);

  // Per-skill verification outcomes
  if (Array.isArray(data.skill_verifications) && data.skill_verifications.length > 0) {
    const svTitle = document.createElement("h4");
    svTitle.className = "quiz-subhead";
    svTitle.textContent = "Skill Cross-Verification Outcomes";
    box.append(svTitle);

    const svList = document.createElement("div");
    svList.className = "sv-list";
    data.skill_verifications.forEach(sv => {
      const row = document.createElement("div");
      row.className = "sv-row";
      const name = document.createElement("strong");
      name.textContent = sv.skill_name;

      const transition = document.createElement("span");
      transition.className = "sv-transition";
      transition.textContent = `${sv.previous_status} → ${sv.verified_status} (${sv.correct_count}/${sv.total_count})`;

      const note = document.createElement("p");
      note.className = "sv-note";
      note.textContent = sv.note;

      row.append(name, transition, note);
      svList.append(row);
    });
    box.append(svList);
  }

  // Answer review
  const revTitle = document.createElement("h4");
  revTitle.className = "quiz-subhead";
  revTitle.textContent = "Question Review";
  box.append(revTitle);

  const revList = document.createElement("div");
  revList.className = "qr-review-list";
  data.question_results.forEach((qr, idx) => {
    const item = document.createElement("div");
    item.className = `qr-review-item ${qr.is_correct ? "is-correct" : "is-wrong"}`;
    const head = document.createElement("div");
    head.className = "qr-review-head";
    head.textContent = `Q${idx + 1} (${qr.skill_name}) — ${qr.is_correct ? "Correct" : "Incorrect"}`;
    const qText = document.createElement("p");
    qText.className = "qr-review-q";
    qText.textContent = qr.question;
    const exp = document.createElement("p");
    exp.className = "qr-review-exp";
    exp.textContent = qr.explanation;
    item.append(head, qText, exp);
    revList.append(item);
  });
  box.append(revList);

  box.style.display = "";
  $("startQuizBtn").textContent = "Retake Verification Test →";
}

/* ── ATS-Tailored Resume Builder ─────────────────────────── */

function resetTailorUI() {
  $("tailorErrorBox").hidden = true;
  $("tailorErrorBox").replaceChildren();
  $("tailorLoading").style.display = "none";
  $("tailorOutput").style.display = "none";
  $("tailorOutput").replaceChildren();
  $("tailorResumeBtn").textContent = "Generate Tailored Resume →";
  $("tailorResumeBtn").disabled = false;
}

function showTailorError(message, offerDemo = false) {
  const box = $("tailorErrorBox");
  box.replaceChildren();
  const msg = document.createElement("div");
  msg.textContent = message;
  box.append(msg);
  if (offerDemo) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn-demo-recover";
    btn.textContent = "Generate Demo Tailored Resume (Not Grok-powered)";
    btn.addEventListener("click", () => generateTailoredResume(true));
    box.append(btn);
  }
  box.hidden = false;
}

async function generateTailoredResume(demoMode = false) {
  if (!lastAnalysisState || !lastAnalysisState.candidate_profile) return;
  $("tailorErrorBox").hidden = true;
  $("tailorOutput").style.display = "none";
  $("tailorLoading").style.display = "";
  $("tailorLoadingMsg").textContent = demoMode
    ? "Building offline Demo tailored resume…"
    : "Reframing verified experience and projects for your target job…";
  $("tailorResumeBtn").disabled = true;

  try {
    const res = await fetch(`${API_BASE_URL}/api/resume/tailor`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_role: lastAnalysisState.target_role,
        candidate_profile: lastAnalysisState.candidate_profile,
        job_description: lastAnalysisState.job_description,
        skills: lastAnalysisState.skills,
        demo_mode: Boolean(demoMode),
      }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Could not generate tailored resume (${res.status}).`);
    }
    renderTailoredResume(data);
  } catch (err) {
    console.error(err);
    showTailorError(err.message || "Failed to generate tailored resume.", !demoMode);
  } finally {
    $("tailorLoading").style.display = "none";
    $("tailorResumeBtn").disabled = false;
  }
}

function renderTailoredResume(data) {
  const container = $("tailorOutput");
  container.replaceChildren();

  if (data.analysis_mode === "demo_mode") {
    const notice = document.createElement("div");
    notice.className = "quiz-demo-banner";
    notice.textContent =
      "Demo Mode Resume (Offline · Not Grok-powered) — structured from your supplied profile without fabrication.";
    container.append(notice);
  }

  // Action bar
  const actions = document.createElement("div");
  actions.className = "tailor-actions";

  const copyBtn = document.createElement("button");
  copyBtn.type = "button";
  copyBtn.className = "btn-tailor-action";
  copyBtn.textContent = "Copy Resume (Markdown)";
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(data.markdown_resume || "");
      copyBtn.textContent = "Copied!";
      setTimeout(() => (copyBtn.textContent = "Copy Resume (Markdown)"), 2200);
    } catch {
      downloadMarkdownFile("tailored-resume.md", data.markdown_resume || "");
    }
  });

  const dlBtn = document.createElement("button");
  dlBtn.type = "button";
  dlBtn.className = "btn-tailor-action";
  dlBtn.textContent = "Download Resume (.md)";
  dlBtn.addEventListener("click", () => {
    const slug = (data.target_role || "role")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "");
    downloadMarkdownFile(`tailored-resume-${slug}.md`, data.markdown_resume || "");
  });

  const printBtn = document.createElement("button");
  printBtn.type = "button";
  printBtn.className = "btn-tailor-action primary";
  printBtn.textContent = "Print / Save Resume PDF";
  printBtn.addEventListener("click", () => {
    document.body.classList.add("printing-resume");
    window.print();
    setTimeout(() => document.body.classList.remove("printing-resume"), 500);
  });

  actions.append(copyBtn, dlBtn, printBtn);
  container.append(actions);

  // Keyword & Honesty Alignment Strip
  const metaGrid = document.createElement("div");
  metaGrid.className = "tailor-meta-grid";

  const kwCard = document.createElement("div");
  kwCard.className = "tailor-meta-box";
  const kwHead = document.createElement("div");
  kwHead.className = "tailor-meta-head green";
  kwHead.textContent = "ATS Keywords Surfaced (Verified / Evidenced)";
  const kwTags = document.createElement("div");
  kwTags.className = "tags-box";
  (data.matched_keywords || []).forEach(kw => {
    const t = document.createElement("span");
    t.className = "tag tag-green";
    t.textContent = kw;
    kwTags.append(t);
  });
  if (!data.matched_keywords?.length) {
    const empty = document.createElement("span");
    empty.className = "sv-note";
    empty.textContent = "Aligned using candidate's core strengths.";
    kwTags.append(empty);
  }
  kwCard.append(kwHead, kwTags);

  const omCard = document.createElement("div");
  omCard.className = "tailor-meta-box";
  const omHead = document.createElement("div");
  omHead.className = "tailor-meta-head red";
  omHead.textContent = "Intentionally Omitted (Not Fabricated)";
  const omTags = document.createElement("div");
  omTags.className = "tags-box";
  (data.omitted_missing_skills || []).forEach(sk => {
    const t = document.createElement("span");
    t.className = "tag tag-red";
    t.textContent = sk;
    omTags.append(t);
  });
  if (!data.omitted_missing_skills?.length) {
    const empty = document.createElement("span");
    empty.className = "sv-note";
    empty.textContent = "No unsubstantiated gaps needed omission.";
    omTags.append(empty);
  }
  omCard.append(omHead, omTags);

  metaGrid.append(kwCard, omCard);
  container.append(metaGrid);

  // Crisp formatted resume preview sheet
  const sheet = document.createElement("div");
  sheet.className = "resume-sheet";
  sheet.id = "printableResumeSheet";

  const rHeader = document.createElement("div");
  rHeader.className = "rs-header";
  const rName = document.createElement("h2");
  rName.textContent = data.header_name || "Candidate";
  const rRole = document.createElement("div");
  rRole.className = "rs-role";
  rRole.textContent = `Target Role: ${data.target_role}`;
  rHeader.append(rName, rRole);
  if (data.contact_line) {
    const rContact = document.createElement("div");
    rContact.className = "rs-contact";
    rContact.textContent = data.contact_line;
    rHeader.append(rContact);
  }
  sheet.append(rHeader);

  const sumSec = document.createElement("div");
  sumSec.className = "rs-section";
  const sumTitle = document.createElement("h3");
  sumTitle.textContent = "Professional Summary";
  const sumText = document.createElement("p");
  sumText.textContent = data.professional_summary || "";
  sumSec.append(sumTitle, sumText);
  sheet.append(sumSec);

  if (data.prioritized_skills?.length) {
    const skSec = document.createElement("div");
    skSec.className = "rs-section";
    const skTitle = document.createElement("h3");
    skTitle.textContent = "Technical Skills";
    const skText = document.createElement("p");
    skText.className = "rs-skills-line";
    skText.textContent = data.prioritized_skills.join(" · ");
    skSec.append(skTitle, skText);
    sheet.append(skSec);
  }

  if (data.experience_and_projects?.length) {
    const expSec = document.createElement("div");
    expSec.className = "rs-section";
    const expTitle = document.createElement("h3");
    expTitle.textContent = "Relevant Experience & Projects";
    expSec.append(expTitle);

    data.experience_and_projects.forEach(item => {
      const entry = document.createElement("div");
      entry.className = "rs-entry";
      const h = document.createElement("div");
      h.className = "rs-entry-head";
      const strong = document.createElement("strong");
      strong.textContent = item.heading;
      h.append(strong);
      if (item.subtitle) {
        const sub = document.createElement("span");
        sub.className = "rs-entry-sub";
        sub.textContent = item.subtitle;
        h.append(sub);
      }
      entry.append(h);
      if (item.bullets?.length) {
        const ul = document.createElement("ul");
        ul.className = "rs-bullets";
        item.bullets.forEach(b => {
          const li = document.createElement("li");
          li.textContent = b;
          ul.append(li);
        });
        entry.append(ul);
      }
      expSec.append(entry);
    });
    sheet.append(expSec);
  }

  if (data.education?.length) {
    const edSec = document.createElement("div");
    edSec.className = "rs-section";
    const edTitle = document.createElement("h3");
    edTitle.textContent = "Education";
    const ul = document.createElement("ul");
    ul.className = "rs-bullets";
    data.education.forEach(ed => {
      const li = document.createElement("li");
      li.textContent = ed;
      ul.append(li);
    });
    edSec.append(edTitle, ul);
    sheet.append(edSec);
  }

  container.append(sheet);

  if (data.tailoring_notes?.length) {
    const notesBox = document.createElement("div");
    notesBox.className = "tailor-notes";
    const nHead = document.createElement("h4");
    nHead.className = "quiz-subhead";
    nHead.textContent = "Tailoring Recommendations (Before Applying)";
    const ul = document.createElement("ul");
    ul.className = "tailor-notes-list";
    data.tailoring_notes.forEach(note => {
      const li = document.createElement("li");
      li.textContent = note;
      ul.append(li);
    });
    notesBox.append(nHead, ul);
    container.append(notesBox);
  }

  container.style.display = "";
  $("tailorResumeBtn").textContent = "Regenerate Tailored Resume";
}

function downloadMarkdownFile(filename, content) {
  const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

function normalizeStatus(s) {
  const x = String(s || "unverified")
    .toLowerCase()
    .replace(/[ -]/g, "_");
  return (
    {
      partially_matched: "partial",
      partially_match: "partial",
      not_demonstrated: "missing",
      not_found: "missing",
    }[x] || (["matched", "partial", "missing", "unverified"].includes(x) ? x : "unverified")
  );
}

function fillTags(suffix, items) {
  const key = suffix === "Partial" ? "Partial" : suffix;
  const box = $("tags" + key);
  const count = $("cnt" + key);
  box.replaceChildren();
  count.textContent = items.length;
  items.forEach(item => {
    const tag = document.createElement("span");
    tag.className = `tag tag-${({ Matched: "green", Partial: "amber", Missing: "red", Unverified: "blue" })[key]}`;
    tag.textContent = item.skill || item.competency || item.name || "Requirement";
    box.append(tag);
  });
}

function showLoading(message) {
  $("stateIdle").style.display = "none";
  $("stateResults").style.display = "none";
  $("stateLoading").style.display = "";
  $("loadingMsg").textContent = message;
}
function showIdle() {
  $("stateIdle").style.display = "";
  $("stateLoading").style.display = "none";
  $("stateResults").style.display = "none";
}
function showResults() {
  $("stateIdle").style.display = "none";
  $("stateLoading").style.display = "none";
  $("stateResults").style.display = "";
}

function showError(message, offerDemoFallback = false) {
  const box = $("errorBox");
  box.replaceChildren();
  const msgEl = document.createElement("div");
  msgEl.textContent = message;
  box.append(msgEl);
  if (offerDemoFallback) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn-demo-recover";
    btn.textContent = "Run Offline Demo Mode (Not Grok-powered)";
    btn.addEventListener("click", () => runAnalysis(true));
    box.append(btn);
  }
  box.hidden = false;
}

function clearError() {
  const box = $("errorBox");
  box.hidden = true;
  box.replaceChildren();
}

let toastTimer;
function toast(message) {
  const el = $("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3200);
}
