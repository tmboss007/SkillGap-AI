"""Pydantic request and response schemas for SkillGap AI."""

from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator

ImportanceLevel = Literal["critical", "important", "nice_to_have"]
SkillStatus = Literal["matched", "partial", "missing", "unverified"]
AnalysisMode = Literal["grok_ai", "demo_mode"]
RequirementsSource = Literal["job_description", "role_baseline"]
ExtractionMethod = Literal["pdf_text", "ocr"]
DifficultyLevel = Literal["foundational", "applied", "scenario"]

MAX_ROLE_LENGTH = 150
MAX_TEXT_LENGTH = 12_000


class AnalyzeRequest(BaseModel):
    """Input payload for POST /api/analyze."""

    target_role: str = Field(..., description="Selected or custom target job role.")
    candidate_profile: str = Field(..., description="Extracted or pasted resume/profile text.")
    job_description: str = Field(
        default="",
        description="Optional job posting text. When omitted, uses role baseline.",
    )
    demo_mode: bool = Field(
        default=False,
        description="Explicit opt-in flag for offline Demo Mode (not Grok-powered).",
    )

    @model_validator(mode="before")
    @classmethod
    def accept_resume_text_alias(cls, data: Any) -> Any:
        if isinstance(data, dict):
            normalized = dict(data)
            if not normalized.get("candidate_profile") and normalized.get("resume_text"):
                normalized["candidate_profile"] = normalized["resume_text"]
            if normalized.get("job_description") is None:
                normalized["job_description"] = ""
            return normalized
        return data

    @field_validator("target_role")
    @classmethod
    def validate_target_role(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Target role is required.")
        if len(cleaned) > MAX_ROLE_LENGTH:
            raise ValueError(f"Target role must be {MAX_ROLE_LENGTH} characters or fewer.")
        return cleaned

    @field_validator("candidate_profile")
    @classmethod
    def validate_candidate_profile(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Candidate resume or profile text is required.")
        if len(cleaned) > MAX_TEXT_LENGTH:
            raise ValueError(f"Candidate profile must be {MAX_TEXT_LENGTH:,} characters or fewer.")
        return cleaned

    @field_validator("job_description")
    @classmethod
    def validate_job_description(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) > MAX_TEXT_LENGTH:
            raise ValueError(f"Job description must be {MAX_TEXT_LENGTH:,} characters or fewer.")
        return cleaned


class SkillAssessment(BaseModel):
    """Assessment of a single job requirement against resume evidence."""

    name: str
    importance: ImportanceLevel
    status: SkillStatus
    match_value: float = Field(..., ge=0.0, le=1.0)
    candidate_evidence: str = ""
    requirement: str
    explanation: str


class LearningResource(BaseModel):
    """Credible learning resource or explicit search suggestion."""

    title: str
    provider: str
    url: str | None = None
    is_search_suggestion: bool = False
    search_query: str | None = None

    @field_validator("url", mode="before")
    @classmethod
    def validate_http_url(cls, value: str | None) -> str | None:
        if not value or not isinstance(value, str):
            return None
        cleaned = value.strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme in ("http", "https") and parsed.netloc:
            return cleaned
        return None


class RoadmapStep(BaseModel):
    """Ordered priority-gap learning step with resources and deliverable."""

    order: int = Field(..., ge=1)
    skill: str = ""
    title: str
    why_it_matters: str = ""
    skills: list[str] = Field(default_factory=list)
    resources: list[LearningResource] = Field(default_factory=list)
    activity: str
    deliverable: str


class ProjectRecommendation(BaseModel):
    """Practical capstone project combining multiple priority skills."""

    title: str
    description: str
    skills_covered: list[str] = Field(default_factory=list)


class ScoreBreakdown(BaseModel):
    """Transparent breakdown of deterministic readiness score computation."""

    total_weight: int
    achieved_weight: float
    matched_count: int
    partial_count: int
    missing_count: int
    unverified_count: int


class AnalyzeResponse(BaseModel):
    """Structured skill-gap assessment and learning resource response."""

    target_role: str
    job_requirements_source: RequirementsSource
    summary: str
    candidate_skills: list[str] = Field(default_factory=list)
    readiness_score: int = Field(..., ge=0, le=100)
    score_label: str = (
        "This is an estimate of requirement coverage based on the information "
        "provided, not a hiring prediction."
    )
    skills: list[SkillAssessment]
    roadmap: list[RoadmapStep]
    project_recommendation: ProjectRecommendation | None = None
    analysis_mode: AnalysisMode = "grok_ai"
    mode_notice: str | None = None
    score_breakdown: ScoreBreakdown | None = None


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    grok_configured: bool
    llm_configured: bool
    provider: str | None = None


class PdfExtractResponse(BaseModel):
    """Extracted resume text returned from in-memory PDF/OCR parsing."""

    filename: str
    page_count: int = Field(..., ge=1)
    character_count: int = Field(..., ge=1)
    truncated: bool = False
    ocr_used: bool = False
    extraction_method: ExtractionMethod = "pdf_text"
    extracted_text: str


class AssessmentGenerateRequest(BaseModel):
    """Input payload for POST /api/assessment/generate."""

    target_role: str
    skills: list[SkillAssessment] = Field(..., min_length=1)
    candidate_profile: str = ""
    job_description: str = ""
    demo_mode: bool = False

    @model_validator(mode="before")
    @classmethod
    def normalize_inputs(cls, data: Any) -> Any:
        if isinstance(data, dict):
            normalized = dict(data)
            if not normalized.get("candidate_profile") and normalized.get("resume_text"):
                normalized["candidate_profile"] = normalized["resume_text"]
            if normalized.get("job_description") is None:
                normalized["job_description"] = ""
            return normalized
        return data

    @field_validator("target_role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Target role is required.")
        return cleaned[:MAX_ROLE_LENGTH]

    @field_validator("candidate_profile", "job_description")
    @classmethod
    def cap_text(cls, value: str) -> str:
        return value.strip()[:MAX_TEXT_LENGTH]


class AssessmentQuestion(BaseModel):
    """Single multiple-choice skill verification question."""

    id: str
    skill_name: str
    skill_status: SkillStatus
    difficulty: DifficultyLevel = "applied"
    question: str
    options: list[str] = Field(..., min_length=4, max_length=4)
    question_token: str


class AssessmentGenerateResponse(BaseModel):
    """Generated skill cross-verification quiz."""

    target_role: str
    analysis_mode: AnalysisMode
    mode_notice: str | None = None
    tested_skills: list[str]
    questions: list[AssessmentQuestion]


class AssessmentSubmissionItem(BaseModel):
    """Submitted answer for one verification question."""

    id: str
    skill_name: str
    selected_index: int = Field(..., ge=-1, le=3)
    question_token: str


class AssessmentEvaluateRequest(BaseModel):
    """Input payload for POST /api/assessment/evaluate."""

    target_role: str
    skills: list[SkillAssessment] = Field(..., min_length=1)
    answers: list[AssessmentSubmissionItem] = Field(..., min_length=1)


class QuestionResult(BaseModel):
    """Graded feedback for one submitted question."""

    id: str
    skill_name: str
    question: str
    selected_index: int
    correct_index: int
    is_correct: bool
    explanation: str


class SkillVerificationSummary(BaseModel):
    """Per-skill cross-verification outcome."""

    skill_name: str
    previous_status: SkillStatus
    verified_status: SkillStatus
    correct_count: int
    total_count: int
    note: str


class AssessmentEvaluateResponse(BaseModel):
    """Re-evaluated readiness score and detailed verification feedback."""

    target_role: str
    initial_readiness_score: int = Field(..., ge=0, le=100)
    verified_readiness_score: int = Field(..., ge=0, le=100)
    score_delta: int
    score_label: str
    quiz_score_percent: int = Field(..., ge=0, le=100)
    correct_count: int
    total_questions: int
    overall_feedback: str
    question_results: list[QuestionResult]
    skill_verifications: list[SkillVerificationSummary]
    updated_skills: list[SkillAssessment]
    updated_breakdown: ScoreBreakdown


class TailoredSectionItem(BaseModel):
    """Experience or project entry in the tailored resume."""

    heading: str
    subtitle: str = ""
    bullets: list[str] = Field(default_factory=list)


class TailorResumeRequest(BaseModel):
    """Input payload for POST /api/resume/tailor."""

    target_role: str
    candidate_profile: str
    job_description: str = ""
    skills: list[SkillAssessment] = Field(default_factory=list)
    demo_mode: bool = False

    @model_validator(mode="before")
    @classmethod
    def normalize_inputs(cls, data: Any) -> Any:
        if isinstance(data, dict):
            normalized = dict(data)
            if not normalized.get("candidate_profile") and normalized.get("resume_text"):
                normalized["candidate_profile"] = normalized["resume_text"]
            if normalized.get("job_description") is None:
                normalized["job_description"] = ""
            return normalized
        return data

    @field_validator("target_role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Target role is required.")
        return cleaned[:MAX_ROLE_LENGTH]

    @field_validator("candidate_profile")
    @classmethod
    def validate_profile(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Candidate resume text is required.")
        return cleaned[:MAX_TEXT_LENGTH]

    @field_validator("job_description")
    @classmethod
    def cap_jd(cls, value: str) -> str:
        return value.strip()[:MAX_TEXT_LENGTH]


class TailorResumeResponse(BaseModel):
    """Evidence-grounded, ATS-tailored resume output."""

    target_role: str
    analysis_mode: AnalysisMode
    mode_notice: str | None = None
    header_name: str
    contact_line: str = ""
    professional_summary: str
    prioritized_skills: list[str] = Field(default_factory=list)
    experience_and_projects: list[TailoredSectionItem] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    matched_keywords: list[str] = Field(default_factory=list)
    omitted_missing_skills: list[str] = Field(default_factory=list)
    tailoring_notes: list[str] = Field(default_factory=list)
    markdown_resume: str
