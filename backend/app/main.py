"""FastAPI entrypoint for SkillGap AI."""

import io
import os
import re
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import numpy as np
from pypdf import PdfReader
from pypdf.errors import PdfReadError
import pypdfium2 as pdfium

from .analyzer import AnalysisExecutionError, InputQualityError, analyze_skill_gap
from .assessment import (
    AssessmentError,
    evaluate_skill_assessment,
    generate_skill_assessment,
)
from .llm_client import GrokAPIError, get_provider_status
from .resume_tailor import ResumeTailorError, tailor_resume_for_role
from .schemas import (
    MAX_TEXT_LENGTH,
    AnalyzeRequest,
    AnalyzeResponse,
    AssessmentEvaluateRequest,
    AssessmentEvaluateResponse,
    AssessmentGenerateRequest,
    AssessmentGenerateResponse,
    HealthResponse,
    PdfExtractResponse,
    TailorResumeRequest,
    TailorResumeResponse,
)

MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 25
MAX_OCR_PAGES = 10
MIN_TEXT_CHARS_BEFORE_OCR = 40

_ocr_engine: Any = None


def _get_ocr_engine() -> Any:
    """Lazily initialize RapidOCR once when a scanned PDF requires OCR."""
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR

        _ocr_engine = RapidOCR()
    return _ocr_engine


def _clean_extracted_text(raw: str) -> str:
    lines = [line.rstrip() for line in raw.splitlines()]
    joined = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", joined).strip()


def _reconstruct_ocr_lines(ocr_result: list[Any]) -> str:
    """Sort RapidOCR detections top-to-bottom and group boxes on the same line."""
    items: list[tuple[float, float, str]] = []
    for entry in ocr_result:
        if not entry or len(entry) < 2:
            continue
        box, text = entry[0], entry[1]
        if not isinstance(text, str) or not text.strip():
            continue
        xs = [pt[0] for pt in box]
        ys = [pt[1] for pt in box]
        y_mid = sum(ys) / len(ys)
        x_left = min(xs)
        items.append((y_mid, x_left, text.strip()))

    if not items:
        return ""

    items.sort(key=lambda item: (item[0], item[1]))
    lines: list[list[tuple[float, float, str]]] = []
    line_tolerance_px = 14.0

    for item in items:
        if not lines:
            lines.append([item])
            continue
        prev_y = sum(x[0] for x in lines[-1]) / len(lines[-1])
        if abs(item[0] - prev_y) <= line_tolerance_px:
            lines[-1].append(item)
        else:
            lines.append([item])

    output_lines: list[str] = []
    for line in lines:
        line.sort(key=lambda item: item[1])
        output_lines.append(" ".join(item[2] for item in line))
    return "\n".join(output_lines)


def _extract_text_via_ocr(raw_bytes: bytes) -> str:
    """Render PDF pages with pypdfium2 and run local RapidOCR fallback."""
    engine = _get_ocr_engine()
    pdf_doc = pdfium.PdfDocument(raw_bytes)
    page_texts: list[str] = []
    try:
        page_limit = min(len(pdf_doc), MAX_OCR_PAGES)
        for idx in range(page_limit):
            page = pdf_doc[idx]
            bitmap = page.render(scale=2.0)
            pil_image = bitmap.to_pil().convert("RGB")
            img_array = np.array(pil_image)
            result, _ = engine(img_array)
            if result:
                page_text = _reconstruct_ocr_lines(result)
                if page_text.strip():
                    page_texts.append(page_text.strip())
    finally:
        pdf_doc.close()

    return _clean_extracted_text("\n\n".join(page_texts))


app = FastAPI(
    title="SkillGap AI API",
    version="0.2.0",
    description="Grok-powered career competency gap analyzer and learning resource advisor.",
)

_raw_origins = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173")
_allowed_origins = [
    origin.strip() for origin in _raw_origins.split(",") if origin.strip()
] or ["http://localhost:5173"]
for _extra_origin in (
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
):
    if _extra_origin not in _allowed_origins:
        _allowed_origins.append(_extra_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return concise, user-friendly validation errors without leaking internals."""
    messages: list[str] = []
    for err in exc.errors():
        msg = err.get("msg", "Invalid input.")
        if msg.startswith("Value error, "):
            msg = msg.removeprefix("Value error, ")
        messages.append(msg)
    detail = " ".join(dict.fromkeys(messages)) or "Please check your input fields."
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": detail},
    )


@app.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Report backend readiness and whether XAI_API_KEY is configured."""
    configured, provider = get_provider_status()
    return HealthResponse(
        status="ok",
        grok_configured=configured,
        llm_configured=configured,
        provider=provider,
    )


@app.post("/api/analyze", response_model=AnalyzeResponse)
async def analyze(request: AnalyzeRequest) -> AnalyzeResponse:
    """Compare candidate resume evidence against target role and optional JD."""
    try:
        return await analyze_skill_gap(request)
    except InputQualityError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except GrokAPIError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except AnalysisExecutionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@app.post("/api/extract-pdf", response_model=PdfExtractResponse)
async def extract_pdf(file: UploadFile = File(...)) -> PdfExtractResponse:
    """Extract text in-memory from PDF using pypdf, with OCR fallback for scanned PDFs."""
    filename = (file.filename or "resume.pdf").strip()
    is_pdf_name = filename.lower().endswith(".pdf")
    is_pdf_mime = (file.content_type or "").lower() in (
        "application/pdf",
        "application/x-pdf",
        "application/octet-stream",
        "",
    )
    if not is_pdf_name and file.content_type != "application/pdf":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please upload a valid .pdf file, or enter your resume text manually.",
        )

    raw_bytes = await file.read(MAX_PDF_BYTES + 1)
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The uploaded PDF file is empty. Please paste your resume text instead.",
        )
    if len(raw_bytes) > MAX_PDF_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="PDF file exceeds the 5 MB limit. Please upload a smaller PDF or paste your resume text.",
        )
    if not is_pdf_mime and not raw_bytes.startswith(b"%PDF"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Please upload a PDF or paste your resume text.",
        )

    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
        if reader.is_encrypted:
            try:
                decrypted = reader.decrypt("")
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This PDF is password-protected. Please paste your resume text instead.",
                ) from exc
            if not decrypted:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="This PDF is password-protected. Please paste your resume text instead.",
                )

        page_count = len(reader.pages)
        extracted_pages: list[str] = []
        for page in reader.pages[:MAX_PDF_PAGES]:
            page_text = page.extract_text() or ""
            if page_text.strip():
                extracted_pages.append(page_text.strip())
    except HTTPException:
        raise
    except (PdfReadError, Exception) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not read this PDF file. Please paste your resume text instead.",
        ) from exc

    cleaned = _clean_extracted_text("\n\n".join(extracted_pages))
    ocr_used = False
    extraction_method = "pdf_text"

    # Fallback to OCR if PDF text extraction yielded empty or sparse scanned content.
    non_ws_len = len(re.sub(r"\s+", "", cleaned))
    if non_ws_len < MIN_TEXT_CHARS_BEFORE_OCR:
        try:
            ocr_text = _extract_text_via_ocr(raw_bytes)
        except Exception:
            ocr_text = ""
        if len(re.sub(r"\s+", "", ocr_text)) > non_ws_len:
            cleaned = ocr_text
            ocr_used = True
            extraction_method = "ocr"

    if not cleaned:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "No readable text was found in this PDF even after OCR. "
                "Please enter or paste your resume text manually."
            ),
        )

    truncated = len(cleaned) > MAX_TEXT_LENGTH
    final_text = cleaned[:MAX_TEXT_LENGTH].rstrip() if truncated else cleaned
    return PdfExtractResponse(
        filename=filename,
        page_count=max(1, page_count),
        character_count=len(final_text),
        truncated=truncated,
        ocr_used=ocr_used,
        extraction_method=extraction_method,  # type: ignore[arg-type]
        extracted_text=final_text,
    )


@app.post("/api/assessment/generate", response_model=AssessmentGenerateResponse)
async def assessment_generate(
    request: AssessmentGenerateRequest,
) -> AssessmentGenerateResponse:
    """Generate a targeted skill cross-verification quiz from gap analysis results."""
    try:
        return await generate_skill_assessment(request)
    except GrokAPIError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc
    except AssessmentError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@app.post("/api/assessment/evaluate", response_model=AssessmentEvaluateResponse)
async def assessment_evaluate(
    request: AssessmentEvaluateRequest,
) -> AssessmentEvaluateResponse:
    """Grade verification quiz answers deterministically and recompute coverage score."""
    try:
        return evaluate_skill_assessment(request)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@app.post("/api/resume/tailor", response_model=TailorResumeResponse)
async def resume_tailor(request: TailorResumeRequest) -> TailorResumeResponse:
    """Generate an honest, JD-tailored resume grounded strictly in candidate evidence."""
    try:
        return await tailor_resume_for_role(request)
    except InputQualityError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except GrokAPIError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc
    except ResumeTailorError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
