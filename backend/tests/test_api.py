"""Backend unit and endpoint tests for SkillGap AI."""

import io
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
import pytest

from app.llm_client import GrokAPIError, get_provider_status
from app.main import app
from app.schemas import SkillAssessment
from app.scoring import SCORE_LABEL, compute_readiness_score

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert isinstance(data["grok_configured"], bool)
    assert data["grok_configured"] == data["llm_configured"]


def test_deterministic_scoring_overrides_match_values() -> None:
    skills = [
        SkillAssessment(
            name="Python",
            importance="critical",  # weight 3
            status="matched",       # 1.0 -> 3.0
            match_value=0.1,
            candidate_evidence="Built APIs",
            requirement="Python",
            explanation="Strong match",
        ),
        SkillAssessment(
            name="NLP",
            importance="important",  # weight 2
            status="partial",        # 0.5 -> 1.0
            match_value=0.9,
            candidate_evidence="TF-IDF notebook",
            requirement="Modern NLP",
            explanation="Partial match",
        ),
        SkillAssessment(
            name="PyTorch",
            importance="critical",   # weight 3
            status="unverified",     # 0.0 -> 0.0 (conservative)
            match_value=0.8,
            candidate_evidence="Listed in skills",
            requirement="Deep learning",
            explanation="Unverified keyword",
        ),
        SkillAssessment(
            name="Cloud",
            importance="nice_to_have",  # weight 1
            status="missing",           # 0.0 -> 0.0
            match_value=0.0,
            candidate_evidence="",
            requirement="AWS or GCP",
            explanation="Not demonstrated",
        ),
    ]
    score, normalized, breakdown = compute_readiness_score(skills)
    assert score == 44
    assert [s.match_value for s in normalized] == [1.0, 0.5, 0.0, 0.0]
    assert breakdown.total_weight == 9
    assert breakdown.achieved_weight == 4.0
    assert breakdown.unverified_count == 1
    assert "not a hiring prediction" in SCORE_LABEL.lower()


def test_scoring_rejects_empty_skills() -> None:
    with pytest.raises(ValueError, match="No job requirements"):
        compute_readiness_score([])


def test_analyze_missing_xai_key_returns_503_without_silent_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    response = client.post(
        "/api/analyze",
        json={
            "target_role": "Software Engineer",
            "candidate_profile": "Built REST APIs with Python and FastAPI for 2 years.",
            "job_description": "",
            "demo_mode": False,
        },
    )
    assert response.status_code == 503
    assert "XAI_API_KEY" in response.json()["detail"]


def test_provider_detection_distinguishes_groq_gsk_and_xai_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("XAI_MODEL", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)

    monkeypatch.setenv("XAI_API_KEY", "gsk_test_example_key")
    ok_groq, label_groq = get_provider_status()
    assert ok_groq is True
    assert label_groq == "groq:openai/gpt-oss-120b"

    monkeypatch.setenv("XAI_API_KEY", "xai-test-example-key")
    ok_xai, label_xai = get_provider_status()
    assert ok_xai is True
    assert label_xai == "grok:grok-4.3"


def test_analyze_explicit_demo_mode_ml_sample_and_optional_jd() -> None:
    payload = {
        "target_role": "Machine Learning Engineer",
        "resume_text": (
            "Education: B.E. Computer Science.\n"
            "Projects: Built a Python classification project using Scikit-learn and Pandas; "
            "created a basic TF-IDF NLP sentiment notebook; queried SQL tables.\n"
            "Skills: Python, SQL, Pandas, Scikit-learn, PyTorch."
        ),
        "job_description": None,
        "demo_mode": True,
    }
    response = client.post("/api/analyze", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["target_role"] == "Machine Learning Engineer"
    assert data["job_requirements_source"] == "role_baseline"
    assert data["analysis_mode"] == "demo_mode"
    assert "not a grok-powered analysis" in data["mode_notice"].lower()
    assert (
        data["score_label"]
        == "This is an estimate of requirement coverage based on the information provided, not a hiring prediction."
    )
    assert len(data["candidate_skills"]) >= 3
    statuses = {s["status"] for s in data["skills"]}
    assert statuses == {"matched", "partial", "missing", "unverified"}
    assert len(data["roadmap"]) >= 3
    assert data["roadmap"][0]["resources"][0]["is_search_suggestion"] is True
    assert data["project_recommendation"]["title"]


def test_analyze_validation_errors() -> None:
    empty_res = client.post(
        "/api/analyze",
        json={"target_role": "   ", "candidate_profile": "", "job_description": ""},
    )
    assert empty_res.status_code == 422
    assert "Target role" in empty_res.json()["detail"]

    brief_jd_res = client.post(
        "/api/analyze",
        json={
            "target_role": "Data Engineer",
            "candidate_profile": "Built ETL pipelines in Python and SQL for 2 years.",
            "job_description": "Need help",
            "demo_mode": True,
        },
    )
    assert brief_jd_res.status_code == 400
    assert "fuller job description" in brief_jd_res.json()["detail"]


def test_analyze_grok_ai_retry_resources_and_deterministic_score() -> None:
    valid_grok_json = """{
      "summary": "Solid Python foundation; missing Docker.",
      "candidate_skills": ["Python", "ETL Pipelines"],
      "skills": [
        {
          "name": "Python",
          "importance": "critical",
          "status": "matched",
          "candidate_evidence": "Built Python ETL pipeline",
          "requirement": "Strong Python programming",
          "explanation": "Clearly supported by pipeline project."
        },
        {
          "name": "Docker",
          "importance": "important",
          "status": "missing",
          "candidate_evidence": "",
          "requirement": "Containerize services with Docker",
          "explanation": "Not demonstrated in the supplied resume."
        }
      ],
      "roadmap": [
        {
          "order": 1,
          "skill": "Docker",
          "title": "Containerize an API",
          "why_it_matters": "Containers keep deployments consistent.",
          "skills": ["Docker"],
          "resources": [
            {
              "title": "Docker Official Getting Started",
              "provider": "Docker Docs",
              "url": "https://docs.docker.com/get-started/",
              "is_search_suggestion": false,
              "search_query": null
            },
            {
              "title": "Container Best Practices",
              "provider": "Community Guide",
              "url": "not-a-valid-url",
              "is_search_suggestion": false,
              "search_query": null
            }
          ],
          "activity": "Write a Dockerfile for a Python service",
          "deliverable": "Working Docker image"
        }
      ],
      "project_recommendation": {
        "title": "Containerized Data API",
        "description": "Package Python service in Docker.",
        "skills_covered": ["Python", "Docker"]
      }
    }"""

    with patch(
        "app.analyzer.generate_structured_json",
        new=AsyncMock(side_effect=["{bad json", valid_grok_json]),
    ) as mock_grok:
        response = client.post(
            "/api/analyze",
            json={
                "target_role": "Backend Engineer",
                "candidate_profile": "Built Python ETL pipeline for analytics.",
                "job_description": "Must know Python and Docker containerization.",
                "demo_mode": False,
            },
        )
    assert response.status_code == 200
    assert mock_grok.await_count == 2
    data = response.json()
    assert data["analysis_mode"] == "grok_ai"
    assert data["mode_notice"] is None
    assert data["job_requirements_source"] == "job_description"
    assert data["candidate_skills"] == ["Python", "ETL Pipelines"]
    assert data["readiness_score"] == 60
    res_list = data["roadmap"][0]["resources"]
    assert res_list[0]["url"] == "https://docs.docker.com/get-started/"
    assert res_list[0]["is_search_suggestion"] is False
    assert res_list[1]["url"] is None
    assert res_list[1]["is_search_suggestion"] is True


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (429, "Grok API rate limit reached. Please wait a moment and try again."),
        (504, "Grok API timed out while analyzing the resume. Please try again."),
    ],
)
def test_analyze_grok_errors_are_not_silently_replaced(
    status_code: int, message: str
) -> None:
    with patch(
        "app.analyzer.generate_structured_json",
        new=AsyncMock(side_effect=GrokAPIError(message, status_code=status_code)),
    ):
        response = client.post(
            "/api/analyze",
            json={
                "target_role": "Backend Engineer",
                "candidate_profile": "Built Python ETL pipeline for analytics.",
                "job_description": "",
                "demo_mode": False,
            },
        )
    assert response.status_code == status_code
    assert message in response.json()["detail"]


def _make_text_pdf_bytes(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)

    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )

    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)

    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def _make_scanned_image_pdf_bytes(lines: list[str]) -> bytes:
    img = Image.new("RGB", (900, 400), color="white")
    draw = ImageDraw.Draw(img)
    y = 40
    for line in lines:
        draw.text((40, y), line, fill="black")
        y += 50
    buf = io.BytesIO()
    img.save(buf, format="PDF")
    return buf.getvalue()


def test_extract_pdf_text_mode() -> None:
    pdf_bytes = _make_text_pdf_bytes(
        "Built FastAPI microservices and Python ML pipelines with Docker"
    )
    response = client.post(
        "/api/extract-pdf",
        files={"file": ("resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "resume.pdf"
    assert data["ocr_used"] is False
    assert data["extraction_method"] == "pdf_text"
    assert "FastAPI" in data["extracted_text"]


def test_extract_pdf_ocr_fallback_for_scanned_pdf() -> None:
    scanned_pdf = _make_scanned_image_pdf_bytes(
        ["SKILLS", "Python SQL Docker FastAPI", "Built REST APIs"]
    )
    response = client.post(
        "/api/extract-pdf",
        files={"file": ("scanned_resume.pdf", scanned_pdf, "application/pdf")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ocr_used"] is True
    assert data["extraction_method"] == "ocr"
    assert len(data["extracted_text"]) > 10


def test_extract_pdf_rejects_non_pdf_and_corrupt_files() -> None:
    non_pdf = client.post(
        "/api/extract-pdf",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert non_pdf.status_code == 400
    assert "enter your resume text" in non_pdf.json()["detail"].lower()

    corrupt_pdf = client.post(
        "/api/extract-pdf",
        files={"file": ("broken.pdf", b"not actually a pdf", "application/pdf")},
    )
    assert corrupt_pdf.status_code == 400
    assert "paste your resume text" in corrupt_pdf.json()["detail"].lower()


def test_assessment_generate_and_evaluate_updates_score_deterministically() -> None:
    skills = [
        {
            "name": "Python",
            "importance": "critical",   # 3
            "status": "matched",        # 1.0 -> 3.0
            "match_value": 1.0,
            "candidate_evidence": "Built Python APIs",
            "requirement": "Strong Python",
            "explanation": "Matched",
        },
        {
            "name": "PyTorch",
            "importance": "critical",   # 3
            "status": "unverified",     # 0.0 -> 0.0
            "match_value": 0.0,
            "candidate_evidence": "Listed in skills",
            "requirement": "PyTorch modeling",
            "explanation": "Unverified",
        },
        {
            "name": "Docker",
            "importance": "important",  # 2
            "status": "missing",        # 0.0 -> 0.0
            "match_value": 0.0,
            "candidate_evidence": "",
            "requirement": "Containerization",
            "explanation": "Missing",
        },
    ]
    # Initial score: 3 / 8 = 38%

    gen_res = client.post(
        "/api/assessment/generate",
        json={
            "target_role": "Machine Learning Engineer",
            "skills": skills,
            "demo_mode": True,
        },
    )
    assert gen_res.status_code == 200
    gen_data = gen_res.json()
    assert gen_data["analysis_mode"] == "demo_mode"
    assert set(gen_data["tested_skills"]) == {"Python", "PyTorch"}
    for q in gen_data["questions"]:
        assert "correct_index" not in q
        assert len(q["options"]) == 4

    # Answer Python WRONG (index 1) and PyTorch RIGHT (index 0 in demo bank)
    answers = []
    for q in gen_data["questions"]:
        selected = 1 if q["skill_name"] == "Python" else 0
        answers.append(
            {
                "id": q["id"],
                "skill_name": q["skill_name"],
                "selected_index": selected,
                "question_token": q["question_token"],
            }
        )

    eval_res = client.post(
        "/api/assessment/evaluate",
        json={
            "target_role": "Machine Learning Engineer",
            "skills": skills,
            "answers": answers,
        },
    )
    assert eval_res.status_code == 200
    ev = eval_res.json()
    assert ev["initial_readiness_score"] == 38
    # Python downgraded matched -> unverified (0), PyTorch promoted unverified -> matched (3) => still 3/8 = 38%
    assert ev["verified_readiness_score"] == 38
    statuses_by_name = {s["name"]: s["status"] for s in ev["updated_skills"]}
    assert statuses_by_name["Python"] == "unverified"
    assert statuses_by_name["PyTorch"] == "matched"


def test_assessment_evaluate_rejects_tampered_token() -> None:
    res = client.post(
        "/api/assessment/evaluate",
        json={
            "target_role": "Software Engineer",
            "skills": [
                {
                    "name": "Python",
                    "importance": "critical",
                    "status": "matched",
                    "match_value": 1.0,
                    "candidate_evidence": "Built scripts",
                    "requirement": "Python",
                    "explanation": "Matched",
                }
            ],
            "answers": [
                {
                    "id": "q1",
                    "skill_name": "Python",
                    "selected_index": 0,
                    "question_token": "tampered.token",
                }
            ],
        },
    )
    assert res.status_code == 400


def test_assessment_generate_live_ai_mocked() -> None:
    ai_quiz_json = """{
      "questions": [
        {
          "skill_name": "FastAPI",
          "difficulty": "applied",
          "question": "Which HTTP status code does FastAPI return automatically on Pydantic validation errors?",
          "options": ["422", "200", "301", "503"],
          "correct_index": 0,
          "explanation": "FastAPI returns 422 Unprocessable Content on invalid request bodies."
        }
      ]
    }"""
    with patch(
        "app.assessment.generate_structured_json",
        new=AsyncMock(return_value=ai_quiz_json),
    ):
        res = client.post(
            "/api/assessment/generate",
            json={
                "target_role": "Backend Engineer",
                "skills": [
                    {
                        "name": "FastAPI",
                        "importance": "critical",
                        "status": "matched",
                        "match_value": 1.0,
                        "candidate_evidence": "Built FastAPI service",
                        "requirement": "FastAPI APIs",
                        "explanation": "Matched",
                    }
                ],
                "demo_mode": False,
            },
        )
    assert res.status_code == 200
    assert res.json()["analysis_mode"] == "grok_ai"
    assert res.json()["questions"][0]["skill_name"] == "FastAPI"


def test_tailor_resume_demo_mode_omits_missing_skills() -> None:
    res = client.post(
        "/api/resume/tailor",
        json={
            "target_role": "Full-Stack Developer",
            "resume_text": (
                "Alex Rivera\n"
                "Education: B.E. Computer Science, 2026\n"
                "Projects:\n"
                "- Built responsive web apps using React and TypeScript for a campus portal.\n"
                "Skills: React, TypeScript, Git"
            ),
            "job_description": "Need React, TypeScript, Docker, and Kubernetes.",
            "skills": [
                {
                    "name": "React",
                    "importance": "critical",
                    "status": "matched",
                    "match_value": 1.0,
                    "candidate_evidence": "Built React apps",
                    "requirement": "React",
                    "explanation": "Matched",
                },
                {
                    "name": "Docker",
                    "importance": "important",
                    "status": "missing",
                    "match_value": 0.0,
                    "candidate_evidence": "",
                    "requirement": "Docker",
                    "explanation": "Not demonstrated",
                },
            ],
            "demo_mode": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["header_name"] == "Alex Rivera"
    assert "React" in data["prioritized_skills"]
    assert "Docker" in data["omitted_missing_skills"]
    assert "## Professional Summary" in data["markdown_resume"]


def test_tailor_resume_live_ai_mocked() -> None:
    tailored_json = """{
      "header_name": "Alex Rivera",
      "contact_line": "alex@example.com",
      "professional_summary": "Computer Science graduate targeting Backend Engineer roles with hands-on Python and FastAPI experience.",
      "prioritized_skills": ["Python", "FastAPI", "SQL"],
      "experience_and_projects": [
        {
          "heading": "REST API Service",
          "subtitle": "Python, FastAPI",
          "bullets": ["Built typed FastAPI endpoints with Pydantic validation and pytest checks."]
        }
      ],
      "education": ["B.E. Computer Science (2026)"],
      "matched_keywords": ["Python", "FastAPI"],
      "omitted_missing_skills": ["Kubernetes"],
      "tailoring_notes": ["Add latency or request throughput metrics if measured."]
    }"""
    with patch(
        "app.resume_tailor.generate_structured_json",
        new=AsyncMock(return_value=tailored_json),
    ):
        res = client.post(
            "/api/resume/tailor",
            json={
                "target_role": "Backend Engineer",
                "candidate_profile": "Alex Rivera\nalex@example.com\nBuilt FastAPI service in Python.",
                "job_description": "Require Python, FastAPI, and Kubernetes.",
                "demo_mode": False,
            },
        )
    assert res.status_code == 200
    data = res.json()
    assert data["analysis_mode"] == "grok_ai"
    assert data["matched_keywords"] == ["Python", "FastAPI"]
    assert data["omitted_missing_skills"] == ["Kubernetes"]
    assert "# Alex Rivera" in data["markdown_resume"]
