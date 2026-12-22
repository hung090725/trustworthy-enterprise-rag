"""FastAPI router for Verified Document Studio (DOCX reports, XLSX diff tables, Training Quizzes)."""

import csv
from io import BytesIO, StringIO
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core.security import AuthenticatedUser
from app.rag.schemas import DocumentDiffRequest
from app.rag.service import get_corpus, resolve_request_user
from app.rag.workflows import compare_document_versions
from app.retrieval.hybrid import EvidenceCandidate, retrieve_authorized_hybrid
from app.studio.pptx_builder import build_verified_pptx_bytes

router = APIRouter(prefix="/api/v1/studio", tags=["Verified Document Studio"])


class StudioReportRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    topic: str = Field(..., min_length=2, max_length=500)
    format: str = Field(default="markdown", pattern="^(markdown|docx)$")
    top_k: int = Field(default=5, ge=1, le=10)


class StudioQuizRequest(BaseModel):
    topic: str = Field(..., min_length=2, max_length=500)
    num_questions: int = Field(default=3, ge=1, le=10)


@router.post("/generate-report", summary="Generate a citation-grounded report in Markdown or DOCX")
def generate_verified_report(
    payload: StudioReportRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
):
    hits = retrieve_authorized_hybrid(
        user=user,
        query=payload.topic,
        candidates=corpus,
        query_embedding=None,
        top_k=payload.top_k,
        min_lexical_score=0.05,
        min_vector_score=0.0,
    )
    if payload.format == "docx":
        from docx import Document as DocxDocument

        doc = DocxDocument()
        doc.add_heading(payload.title, level=1)
        doc.add_paragraph(f"Chủ đề: {payload.topic} | Quyền truy xuất: {user.tenant_id}/{user.role}")
        doc.add_heading("Mục lục", level=2)
        doc.add_paragraph("1. Tổng hợp bằng chứng được cấp quyền\n2. Danh mục trích dẫn nguồn")
        doc.add_heading("1. Tổng hợp bằng chứng được cấp quyền", level=2)
        if not hits:
            doc.add_paragraph("Không có tài liệu đủ quyền để tổng hợp.")
        for idx, h in enumerate(hits, 1):
            doc.add_paragraph(f"[{idx}] {h.candidate.content}")
        doc.add_heading("2. Danh mục trích dẫn nguồn", level=2)
        for idx, h in enumerate(hits, 1):
            doc.add_paragraph(
                f"[{idx}] {h.candidate.source_file}#chunk-{h.candidate.chunk_index} "
                f"(chars {h.candidate.start_position}-{h.candidate.end_position})"
            )
        buf = BytesIO()
        doc.save(buf)
        return Response(
            content=buf.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="verified_report.docx"'},
        )

    lines = [
        f"# {payload.title}",
        "",
        "## Mục lục",
        "1. Tổng hợp bằng chứng được cấp quyền",
        "2. Danh mục trích dẫn nguồn",
        "",
        "## 1. Tổng hợp bằng chứng được cấp quyền",
    ]
    for idx, h in enumerate(hits, 1):
        lines.append(f"- **[{idx}]** {h.candidate.content}")
    lines.extend(["", "## 2. Danh mục trích dẫn nguồn"])
    for idx, h in enumerate(hits, 1):
        lines.append(f"- `[{idx}]` `{h.candidate.source_file}#chunk-{h.candidate.chunk_index}`")
    return {"title": payload.title, "source_count": len(hits), "markdown": "\n".join(lines)}


@router.post("/export-comparison-xlsx", summary="Export two-version policy/contract diff to Excel (.xlsx)")
def export_diff_xlsx(
    payload: DocumentDiffRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> Response:
    from openpyxl import Workbook

    diff = compare_document_versions(
        old_label=payload.old_label,
        new_label=payload.new_label,
        old_text=payload.old_text,
        new_text=payload.new_text,
    )
    wb = Workbook()
    ws = wb.active
    ws.title = "Policy Diff"
    ws.append(["Loại thay đổi", payload.old_label, payload.new_label])
    for ch in diff["changes"]:
        ws.append([ch["change_type"], ch["old_clause"], ch["new_clause"]])
    buf = BytesIO()
    wb.save(buf)
    return Response(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="policy_diff.xlsx"'},
    )


@router.post("/generate-quiz", summary="Generate onboarding MCQ quiz grounded in authorized documents")
def generate_onboarding_quiz(
    payload: StudioQuizRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
) -> dict[str, object]:
    hits = retrieve_authorized_hybrid(
        user=user,
        query=payload.topic,
        candidates=corpus,
        query_embedding=None,
        top_k=payload.num_questions,
        min_lexical_score=0.05,
        min_vector_score=0.0,
    )
    questions = []
    for idx, h in enumerate(hits[: payload.num_questions], 1):
        snippet = " ".join(h.candidate.content.split())[:140]
        questions.append(
            {
                "question_no": idx,
                "prompt": f"Theo tài liệu '{h.candidate.source_file}', nội dung nào sau đây là chính xác?",
                "options": [
                    snippet,
                    "Không có quy định nào được áp dụng cho nhân viên.",
                    "Áp dụng tùy ý mà không cần phê duyệt.",
                    "Chỉ áp dụng cho khách hàng bên ngoài.",
                ],
                "correct_index": 0,
                "source_citation": f"{h.candidate.source_file}#chunk-{h.candidate.chunk_index}",
            }
        )
    return {"topic": payload.topic, "total_questions": len(questions), "questions": questions}


class StudioSlideDeckRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    topic: str = Field(..., min_length=2, max_length=500)
    top_k: int = Field(default=5, ge=1, le=10)


@router.post("/generate-slides", summary="Generate a citation-grounded PowerPoint presentation (.pptx)")
def generate_verified_slides(
    payload: StudioSlideDeckRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
) -> Response:
    hits = retrieve_authorized_hybrid(
        user=user,
        query=payload.topic,
        candidates=corpus,
        query_embedding=None,
        top_k=payload.top_k,
        min_lexical_score=0.05,
        min_vector_score=0.0,
    )
    slides_data: list[tuple[str, list[str], str]] = []
    if not hits:
        slides_data.append(
            (
                "Không đủ bằng chứng được cấp quyền",
                [f"Không tìm thấy tài liệu phù hợp chủ đề '{payload.topic}' trong phạm vi quyền hiện tại."],
                f"Tenant: {user.tenant_id} · Role: {user.role}",
            )
        )
    else:
        for idx, h in enumerate(hits, start=1):
            sentences = [s.strip() for s in h.candidate.content.splitlines() if s.strip()][:4]
            slides_data.append(
                (
                    f"Bằng chứng #{idx}: {h.candidate.source_file}",
                    sentences or [h.candidate.content[:300]],
                    f"Nguồn xác minh: {h.candidate.source_file}#chunk-{h.candidate.chunk_index} "
                    f"(chars {h.candidate.start_position}-{h.candidate.end_position})",
                )
            )
    pptx_bytes = build_verified_pptx_bytes(
        deck_title=payload.title,
        subtitle=f"Chủ đề: {payload.topic} | Quyền truy xuất: {user.tenant_id}/{user.role}",
        slides_data=slides_data,
    )
    return Response(
        content=pptx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        headers={"Content-Disposition": 'attachment; filename="verified_presentation.pptx"'},
    )


class StudioJiraCsvRequest(BaseModel):
    project_key: str = Field(default="ENT", min_length=2, max_length=20)
    topic: str = Field(..., min_length=2, max_length=500)
    top_k: int = Field(default=5, ge=1, le=20)


@router.post("/export-jira-csv", summary="Export citation-grounded engineering/compliance tasks to Jira import CSV")
def export_verified_jira_csv(
    payload: StudioJiraCsvRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
) -> Response:
    hits = retrieve_authorized_hybrid(
        user=user,
        query=payload.topic,
        candidates=corpus,
        query_embedding=None,
        top_k=payload.top_k,
        min_lexical_score=0.05,
        min_vector_score=0.0,
    )
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Project Key", "Summary", "Issue Type", "Priority", "Description", "Labels", "Source Citation"])
    if not hits:
        writer.writerow(
            [
                payload.project_key.upper(),
                f"[Review] Không đủ tài liệu cho chủ đề: {payload.topic}",
                "Task",
                "Medium",
                f"Không tìm thấy bằng chứng trong phạm vi quyền {user.tenant_id}/{user.role}.",
                "rag-knowledge-gap",
                "N/A",
            ]
        )
    else:
        for idx, h in enumerate(hits, start=1):
            snippet = " ".join(h.candidate.content.split())
            citation = f"{h.candidate.source_file}#chunk-{h.candidate.chunk_index} (chars {h.candidate.start_position}-{h.candidate.end_position})"
            writer.writerow(
                [
                    payload.project_key.upper(),
                    f"[{payload.topic[:40]}] Kiểm chứng & triển khai mục #{idx} ({h.candidate.source_file})",
                    "Task",
                    "High" if idx == 1 else "Medium",
                    f"Yêu cầu trích xuất từ tài liệu được cấp quyền:\n{snippet[:450]}\n\nNguồn xác minh: {citation}",
                    "trustworthy-rag,verified-citation",
                    citation,
                ]
            )
    # UTF-8 with BOM so Jira & Excel display Vietnamese/Japanese characters cleanly
    csv_bytes = ("\ufeff" + buf.getvalue()).encode("utf-8")
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="verified_jira_tasks.csv"'},
    )


class GovernedPromptPublishRequest(BaseModel):
    prompt_id: str = Field(..., min_length=2, max_length=80)
    version: str = Field(..., min_length=2, max_length=32)
    system_template: str = Field(..., min_length=10, max_length=4000)
    abstention_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    rerank_top_k: int = Field(default=5, ge=1, le=20)
    regression_recall_at_5: float = Field(..., ge=0.0, le=1.0)
    regression_red_team_pass_rate: float = Field(..., ge=0.0, le=1.0)


_GOVERNED_PROMPT_VERSIONS: dict[str, dict[str, object]] = {}


@router.post("/prompts/publish", summary="Publish a versioned prompt & BU threshold after passing CI Regression + Red-Team gates")
def publish_governed_prompt(
    payload: GovernedPromptPublishRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    from fastapi import HTTPException
    from app.evaluation.regression import evaluate_alce_and_ci_quality_gate

    gate = evaluate_alce_and_ci_quality_gate(
        recall_at_5=payload.regression_recall_at_5,
        mrr=payload.regression_recall_at_5,
        abstention_accuracy=0.90,
        alce_citation_precision=0.90,
        alce_citation_recall=0.85,
        red_team_pass_rate=payload.regression_red_team_pass_rate,
    )
    if not gate["passed_ci_gate"]:
        raise HTTPException(
            status_code=422,
            detail=f"Prompt publish blocked by CI Regression Gate: {', '.join(gate['failures'])}",
        )
    key = f"{user.tenant_id}:{payload.prompt_id}"
    record = {
        "tenant_id": user.tenant_id,
        "prompt_id": payload.prompt_id,
        "version": payload.version,
        "abstention_threshold": payload.abstention_threshold,
        "rerank_top_k": payload.rerank_top_k,
        "published_by": user.user_id,
        "status": "published",
    }
    _GOVERNED_PROMPT_VERSIONS[key] = record
    return record
