"""Phase 4 Document Ingestion Engineering tests.

Covers:
- security_scan: filename sanitization, magic-byte signatures, executable rejection, zip-bomb & zip-slip guards, extracted text limit
- multi-format loaders: Markdown, HTML (script/style stripping), CSV (header preservation), PDF page limit guard
- chunk_structured_document: fixed / recursive / structure_aware with section headings, PDF page markers, SHA-256 hash
- DocumentRepository.save_ingested_document: atomic creation of DocumentVersion, linked DocumentChunk.version_id, ChunkEmbedding, and IngestionJob
"""

import io
from pathlib import Path
import uuid
import zipfile

from fastapi.testclient import TestClient
from openpyxl import Workbook
from pypdf import PdfWriter
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.exceptions import (
    DocumentReadError,
    EmptyDocumentError,
    InvalidChunkConfigError,
    PayloadTooLargeError,
)
from app.db.models import (
    Base,
    ChunkEmbedding,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
    Tenant,
)
from app.db.repository import DocumentRepository
from app.ingestion import (
    CsvDocumentLoader,
    DocumentLoaderFactory,
    HtmlDocumentLoader,
    IngestionPipeline,
    MarkdownDocumentLoader,
    XlsxDocumentLoader,
    check_extracted_text_limit,
    check_zip_archive_safety,
    chunk_structured_document,
    extract_text_from_bytes,
    sanitize_filename,
    verify_file_signature,
)
from main import app


def _make_zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def _make_blank_pdf_bytes(num_pages: int) -> bytes:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


class TestSecurityScan:
    """Tests for app/ingestion/security_scan.py."""

    def test_sanitize_filename_strips_paths_and_control_chars(self) -> None:
        assert sanitize_filename("../../secret\\policy.txt") == "policy.txt"
        assert sanitize_filename("report\r\n_v1.md") == "report_v1.md"

    @pytest.mark.parametrize("bad_name", [None, "", "   ", ".", "..", "evil\x00.txt", "a" * 256 + ".txt"])
    def test_sanitize_filename_rejects_invalid_names(self, bad_name: str | None) -> None:
        with pytest.raises(DocumentReadError):
            sanitize_filename(bad_name)

    def test_verify_file_signature_rejects_executable_disguised_as_txt(self) -> None:
        with pytest.raises(DocumentReadError, match="Executable content signature"):
            verify_file_signature(b"MZ\x90\x00fake-exe", ".txt", "note.txt")
        with pytest.raises(DocumentReadError, match="Executable content signature"):
            verify_file_signature(b"\x7fELFfake-linux", ".md", "readme.md")

    def test_verify_file_signature_rejects_binary_nul_in_text_file(self) -> None:
        with pytest.raises(DocumentReadError, match="Binary content detected"):
            verify_file_signature(b"hello\x00world", ".txt", "bad.txt")

    def test_verify_file_signature_rejects_fake_pdf_and_fake_docx(self) -> None:
        with pytest.raises(DocumentReadError, match="PDF file signature"):
            verify_file_signature(b"plain text pretending to be pdf", ".pdf", "fake.pdf")
        with pytest.raises(DocumentReadError, match="DOCX/ZIP file signature"):
            verify_file_signature(b"not a zip archive", ".docx", "fake.docx")

    def test_check_zip_archive_safety_blocks_zip_slip(self) -> None:
        zip_bytes = _make_zip_bytes({"../evil.txt": b"boom"})
        with pytest.raises(DocumentReadError, match="Unsafe archive entry path"):
            check_zip_archive_safety(zip_bytes, "slip.docx")

    def test_check_zip_archive_safety_blocks_high_ratio_and_uncompressed_limit(self) -> None:
        repetitive = b"A" * 50_000
        zip_bytes = _make_zip_bytes({"word/document.xml": repetitive})
        with pytest.raises(PayloadTooLargeError, match="compression ratio"):
            check_zip_archive_safety(zip_bytes, "bomb.docx", max_ratio=5.0)
        with pytest.raises(PayloadTooLargeError, match="uncompressed content"):
            check_zip_archive_safety(zip_bytes, "big.docx", max_uncompressed_bytes=10_000)

    def test_check_zip_archive_safety_blocks_too_many_entries(self) -> None:
        entries = {f"f{i}.xml": b"x" for i in range(5)}
        zip_bytes = _make_zip_bytes(entries)
        with pytest.raises(PayloadTooLargeError, match="too many entries"):
            check_zip_archive_safety(zip_bytes, "many.docx", max_files=3)

    def test_check_extracted_text_limit(self) -> None:
        with pytest.raises(PayloadTooLargeError, match="Extracted text"):
            check_extracted_text_limit("x" * 101, "huge.txt", max_chars=100)


class TestMultiFormatLoaders:
    """Tests for MD, HTML, CSV loaders and hardened PDF page limit."""

    def test_markdown_loader(self, tmp_path: Path) -> None:
        md_file = tmp_path / "policy.md"
        md_file.write_text("# Nghỉ phép\nNhân viên có 12 ngày phép.", encoding="utf-8")
        doc = MarkdownDocumentLoader().load(md_file)
        assert doc.file_extension == ".md"
        assert "# Nghỉ phép" in doc.content

    def test_html_loader_strips_scripts_and_styles(self, tmp_path: Path) -> None:
        html_file = tmp_path / "handbook.html"
        html_file.write_text(
            "<html><head><style>.a{color:red}</style></head>"
            "<body><h1>Quy chế</h1><script>alert('xss')</script>"
            "<p>Bảo mật dữ liệu ABC Corp.</p></body></html>",
            encoding="utf-8",
        )
        doc = HtmlDocumentLoader().load(html_file)
        assert "# Quy chế" in doc.content
        assert "Bảo mật dữ liệu ABC Corp." in doc.content
        assert "alert" not in doc.content
        assert "color:red" not in doc.content

    def test_html_only_script_raises_empty_document(self) -> None:
        with pytest.raises(EmptyDocumentError):
            extract_text_from_bytes(b"<script>var x=1;</script>", ".html", "empty.html")

    def test_csv_loader_preserves_header_and_rows(self, tmp_path: Path) -> None:
        csv_file = tmp_path / "leave_table.csv"
        csv_file.write_text("PhongBan,SoNgayPhep\nHR,12\nIT,14\n", encoding="utf-8-sig")
        doc = CsvDocumentLoader().load(csv_file)
        assert "PhongBan | SoNgayPhep" in doc.content
        assert "HR | 12" in doc.content
        assert "IT | 14" in doc.content

    def test_pdf_page_limit_guard_blocks_oversized_page_count(self) -> None:
        pdf_bytes = _make_blank_pdf_bytes(num_pages=4)
        with pytest.raises(PayloadTooLargeError, match="maximum page limit"):
            extract_text_from_bytes(pdf_bytes, ".pdf", "many.pdf", max_pages=3)

    def test_factory_with_office_formats_registers_all_supported(self) -> None:
        factory = DocumentLoaderFactory.with_office_formats()
        for ext in (".txt", ".md", ".html", ".htm", ".csv", ".pdf", ".docx", ".xlsx"):
            loader = factory.get_loader(Path(f"sample{ext}"))
            assert ext in loader.supported_extensions

    def test_xlsx_loader_and_upload_endpoint(self, tmp_path: Path) -> None:
        wb = Workbook()
        ws = wb.active
        ws.title = "LeavePolicy"
        ws.append(["Role", "AnnualDays"])
        ws.append(["Employee", 12])
        xlsx_path = tmp_path / "policy.xlsx"
        wb.save(xlsx_path)

        doc = XlsxDocumentLoader().load(xlsx_path)
        assert doc.file_extension == ".xlsx"
        assert "## Sheet: LeavePolicy" in doc.content
        assert "Role | AnnualDays" in doc.content
        assert "Employee | 12" in doc.content

        client = TestClient(app)
        resp = client.post(
            "/api/v1/ingestion/upload",
            files={"file": ("policy.xlsx", xlsx_path.read_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"enable_office_formats": "true", "chunk_strategy": "structure_aware", "chunk_size": "200", "chunk_overlap": "20"},
        )
        assert resp.status_code == 200
        assert resp.json()["total_chunks"] >= 1

    def test_recursive_and_structure_aware_preserve_boundaries(self) -> None:
        text = (
            "# Mục 1\n"
            "Đoạn văn thứ nhất rất ngắn gọn.\n\n"
            "## Mục 2\n"
            "Hàng 1 | Giá trị A\n"
            "Hàng 2 | Giá trị B\n"
            "Hàng 3 | Giá trị C"
        )
        chunks = chunk_structured_document(text, "tbl.md", chunk_size=55, chunk_overlap=0, strategy="structure_aware")
        assert len(chunks) >= 2
        for c in chunks:
            assert text[c.start_position : c.end_position] == c.content
        # Heading ## Mục 2 should stay cleanly attached to its section instead of splitting mid-line
        assert any(c.section == "Mục 2" for c in chunks)

    def test_upload_endpoint_accepts_md_when_office_formats_enabled(self) -> None:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/ingestion/upload",
            files={"file": ("note.md", "# Title\nNội dung kiểm thử.".encode("utf-8"), "text/markdown")},
            data={"enable_office_formats": "true", "chunk_size": "200", "chunk_overlap": "20"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["source_file"] == "note.md"
        assert body["total_chunks"] == 1


class TestStructuredChunking:
    """Tests for chunk_structured_document()."""

    def test_structure_aware_tracks_headings_pages_and_sha256(self) -> None:
        text = (
            "[[PAGE:1]]\n"
            "# Chương 1\n"
            "Nội dung chương một rất rõ ràng về chính sách nghỉ phép.\n"
            "[[PAGE:2]]\n"
            "## Mục 2\n"
            "Nội dung mục hai về bảo mật thông tin doanh nghiệp ABC."
        )
        chunks = chunk_structured_document(
            text=text,
            source_file="policy.pdf",
            chunk_size=90,
            chunk_overlap=10,
            strategy="structure_aware",
        )
        assert len(chunks) >= 2
        assert chunks[0].page_number == 1
        assert chunks[0].strategy == "structure_aware"
        assert len(chunks[0].content_sha256) == 64
        assert any(c.page_number == 2 for c in chunks)
        assert any(c.section in {"Chương 1", "Mục 2"} for c in chunks)

    def test_fixed_strategy_omits_section_and_page_metadata(self) -> None:
        chunks = chunk_structured_document(
            text="# Header\nHello world content here.",
            source_file="doc.md",
            chunk_size=100,
            chunk_overlap=0,
            strategy="fixed",
        )
        assert len(chunks) == 1
        assert chunks[0].section is None
        assert chunks[0].page_number is None
        assert chunks[0].strategy == "fixed"
        assert len(chunks[0].content_sha256) == 64

    def test_invalid_strategy_raises(self) -> None:
        with pytest.raises(InvalidChunkConfigError, match="Unsupported chunking strategy"):
            chunk_structured_document("hello", "a.txt", 100, 10, strategy="magic")


class TestAtomicVersionedPersistence:
    """Tests DocumentRepository.save_ingested_document creates version, embeddings, and job atomically."""

    def test_save_ingested_document_creates_version_embeddings_and_job(self) -> None:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(bind=engine, future=True)

        raw_text = "[[PAGE:1]]\n# Bảo mật\nChính sách ABC Corp về bảo mật và kiểm soát truy cập tài liệu nội bộ."
        result = IngestionPipeline().process_raw_text(
            raw_text=raw_text,
            source_file="security.txt",
            chunk_size=200,
            chunk_overlap=20,
            chunk_strategy="structure_aware",
        )
        fake_vec = [0.01] * 768

        with SessionLocal() as session:
            tenant = Tenant(id=uuid.uuid4(), slug="abc-corp", name="ABC Corporation")
            session.add(tenant)
            session.flush()

            repo = DocumentRepository(session)
            doc, created = repo.save_ingested_document(
                tenant_id=tenant.id,
                result=result,
                raw_content_for_hash=raw_text,
                classification="internal",
                department="security",
                embeddings=[fake_vec for _ in result.chunks],
                request_id="phase4-test",
            )
            session.commit()

            assert created is True
            assert doc.status == "indexed"
            assert doc.current_version_no == 1

            versions = session.execute(select(DocumentVersion).where(DocumentVersion.document_id == doc.id)).scalars().all()
            assert len(versions) == 1
            version = versions[0]
            assert version.version_no == 1

            chunks = session.execute(select(DocumentChunk).where(DocumentChunk.document_id == doc.id)).scalars().all()
            assert len(chunks) == len(result.chunks)
            for chunk in chunks:
                assert chunk.version_id == version.id
                assert chunk.metadata_json["document_version_id"] == str(version.id)
                assert chunk.metadata_json["tenant_id"] == str(tenant.id)
                assert chunk.metadata_json["section"] == "Bảo mật"
                assert chunk.metadata_json["page_number"] == 1
                assert chunk.metadata_json["chunk_strategy"] == "structure_aware"
                assert chunk.metadata_json["source_location"].startswith("security.txt:")

            embs = session.execute(select(ChunkEmbedding)).scalars().all()
            assert len(embs) == len(result.chunks)
            assert embs[0].dimension == 768
            assert embs[0].vector_status == "ready"
            assert embs[0].is_active is True

            jobs = session.execute(select(IngestionJob).where(IngestionJob.document_id == doc.id)).scalars().all()
            assert len(jobs) == 1
            assert jobs[0].status == "completed"
            assert jobs[0].total_chunks == len(result.chunks)
