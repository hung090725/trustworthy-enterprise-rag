# TUẦN 2 – BỘ 5 PROMPT MẪU, THỰC HÀNH SO SÁNH PROMPT & TỰ KIỂM TRA

- **Dự án:** Trustworthy Enterprise RAG Platform
- **Đối tượng học (Module):** `Document Ingestion & Chunking Module`
- **Track:** Backend – AI Engineering
- **Dữ liệu sử dụng:** Dữ liệu giả lập `ABC Corporation` ([`data/mock_documents/`](../../data/mock_documents/)) và mã nguồn khung trong [`app/`](../../app/) & [`tests/`](../../tests/).

---

## PHẦN A: THỰC HÀNH BƯỚC 1 — SO SÁNH 3 CẤP ĐỘ PROMPT (TỆ – KHÁ – TỐT)

**Tác vụ:** Đọc hiểu luồng xử lý của API `POST /api/v1/ingestion/upload` trên 3 phiên chat tách biệt hoàn toàn (không dùng chung Context Window).

| Cấp độ & Prompt | Kết quả AI trả về (Tóm tắt thực tế) | Nhận xét |
|---|---|---|
| **1. TỆ**<br>`"Giải thích chức năng upload tài liệu trong dự án."` | Trả về văn xuôi gạch đầu dòng 3 mục lớn; liệt kê endpoint `POST /api/v1/ingestion/upload`, 6 bước kiểm tra và kết quả; chỉ ghi số dòng ở đầu hàm (`app/api/routes.py:106-157`) và `tests/test_api.py:107-125`. | Thiếu vai trò, bối cảnh/file chỉ định, định dạng bảng và ràng buộc số dòng từng bước; không nêu chỗ "Chưa rõ" và không chỉ ra chi tiết `await file.read()` nạp RAM trước khi check dung lượng. |
| **2. KHÁ**<br>`"Giải thích luồng xử lý của API POST /api/v1/ingestion/upload trong Document Ingestion & Chunking Module cho thực tập sinh AI Engineer mới vào dự án."` | Chia 6 bước dễ hiểu cho thực tập sinh kèm số dòng trong `app/api/routes.py` (`122–124`, `126–134`, `136–143`, `145–148`, `150–156`, `157`) và thêm mục kiến trúc (*In-Memory*, *Separation of Concerns*, *Fail-fast*). | Đã rõ đối tượng đọc và endpoint; nhưng vẫn thiếu định dạng bảng, thiếu số dòng chi tiết bên `cleaner.py`/`chunker.py`, chưa có quy tắc ghi `"Chưa rõ"` và chưa cảnh báo việc đọc toàn bộ file vào RAM trước khi check dung lượng. |
| **3. TỐT**<br>*(Đủ 6 phần: Vai trò Senior Backend AI Engineer, Bối cảnh 8 file (`routes.py`, `schemas.py`, `pipeline.py`, `cleaner.py`, `chunker.py`, `config.py`, `exceptions.py`, `main.py`), Nhiệm vụ tối đa 8 bước, Ràng buộc `file:hàm:dòng` + `"Chưa rõ"`, Bảng 4 cột, Few-shot)* | Trả về bảng 4 cột đúng **8 bước** xuyên suốt `routes.py` $\rightarrow$ `config.py` $\rightarrow$ `pipeline.py` $\rightarrow$ `cleaner.py` $\rightarrow$ `chunker.py` $\rightarrow$ `schemas.py` $\rightarrow$ `main.py`; chỉ rõ `await file.read()` nạp RAM trước (`routes.py:136`) trước khi check size (`L140`), `len(text)` đếm ký tự (`chunker.py:86`) và ghi `"Chưa rõ"` với giá trị `.env`. | Đạt chuẩn 6 phần Tuần 2: cô đọng, bám sát từng dòng code, phân tách mã HTTP lỗi rõ ràng và phát hiện ngay điểm cần tối ưu về bộ nhớ. |

---

## PHẦN B: BÀI TẬP BẮT BUỘC 1 — BỘ 5 PROMPT MẪU HOÀN CHỈNH (NỀN VIẾT SKILL TUẦN 3)

### Prompt Mẫu 1 — Lập Bản đồ Module & Định vị Code (Áp dụng bài học 9PP)
1. **Nội dung Prompt:**
   > **[VAI TRÒ]** Bạn là Senior AI Backend Engineer.  
   > **[BỐI CẢNH]** Dự án Trustworthy Enterprise RAG Platform (Python/FastAPI), thư mục `app/` đính kèm.  
   > **[NHIỆM VỤ]** Định vị toàn bộ các file và hàm liên quan đến chức năng `"<TÊN CHỨC NĂNG>"` và giải thích ngắn gọn vai trò từng file.  
   > **[RÀNG BUỘC]** Chỉ dựa vào file đính kèm; ghi rõ `file:dòng`; tối đa 6 dòng; chỗ không chắc ghi `"Chưa rõ"`.  
   > **[ĐỊNH DẠNG]** Bảng: `File | Hàm/Lớp | Vai trò | Lý do liên quan (file:dòng)`.  
   > **[VÍ DỤ MẪU]** `| app/ingestion/cleaner.py | clean_text() | Chuẩn hóa Unicode NFC và thu gọn khoảng trắng | Được gọi bởi pipeline.py (dòng 66) |`
2. **Ví dụ đầu vào:** `<TÊN CHỨC NĂNG> = "Chuẩn hóa văn bản tiếng Việt và xử lý ký tự BOM"`
3. **Kết quả nhận được (Thực tế):**

| File | Hàm / Lớp | Vai trò | Lý do liên quan (`file:dòng`) |
|---|---|---|---|
| `app/ingestion/cleaner.py` | `clean_text()` | Chuẩn hóa Unicode NFC giữ dấu tiếng Việt, đồng bộ LF và thu gọn khoảng trắng | Thực thi `unicodedata.normalize("NFC", text)` (`cleaner.py:12-32`, L25); gọi tại `pipeline.py:66` |
| `app/ingestion/loader.py` | `TextDocumentLoader.load()` | Đọc tệp `.txt` từ đĩa bằng `utf-8-sig` để loại bỏ ký tự BOM | Đọc `encoding="utf-8-sig"` (`loader.py:74-75`); gọi qua `load_document()` tại `pipeline.py:43` |
| `app/api/routes.py` | `upload_and_ingest_document()` | Giải mã bytes tệp `.txt` upload qua API bằng `utf-8-sig` để xử lý BOM | Gọi `raw_bytes.decode("utf-8-sig")` (`routes.py:146`), gọi `process_raw_text()` (`routes.py:151`) |
| `app/ingestion/pipeline.py` | `IngestionPipeline` | Điều phối đọc tệp (đã bỏ BOM) và chuẩn hóa văn bản trước khi chunking | Gọi `load_document()` (`L43`) và `clean_text()` (`L66`); gọi tại `routes.py:173` |
| `app/ingestion/__init__.py` | Module exports (`__all__`) | Công bố `clean_text`, `TextDocumentLoader`, `load_document`, `IngestionPipeline` | Export thành phần ra ngoài package (`__init__.py:4-26`) |

4. **Nhận xét tốt hay chưa tốt:**
   - **Tốt:** Giới hạn `tối đa 6 dòng` + ví dụ mẫu giúp AI tìm trúng cả 2 nhánh xử lý BOM (`loader.py` và `routes.py`).
   - **Chưa tốt:** Cần nêu rõ phân tách nhánh đọc đĩa và nhánh upload khi câu hỏi liên quan nhiều endpoint.
5. **Minh chứng / Nguồn kiểm chứng:** Đối chiếu trực tiếp [`app/ingestion/cleaner.py`](../../app/ingestion/cleaner.py#L12-L32), [`app/ingestion/loader.py`](../../app/ingestion/loader.py#L74-L75), [`app/api/routes.py`](../../app/api/routes.py#L146), [`tests/test_loader.py`](../../tests/test_loader.py#L28-L36), [`tests/test_cleaner.py`](../../tests/test_cleaner.py#L24-L30).

---

### Prompt Mẫu 2 — Truy vết Luồng API End-to-End (Track Backend/Data)
1. **Nội dung Prompt:**
   > **[VAI TRÒ]** Bạn là Senior Python Backend Developer đang hướng dẫn thành viên mới.  
   > **[BỐI CẢNH]** Module Document Ingestion & Chunking (FastAPI + Pydantic) với 5 tệp: `app/api/routes.py`, `app/ingestion/pipeline.py`, `app/ingestion/loader.py`, `app/ingestion/cleaner.py`, `app/ingestion/chunker.py`.  
   > **[NHIỆM VỤ]** Truy vết một request gửi tới endpoint `<ENDPOINT>` đi qua lần lượt những lớp, hàm và schema dữ liệu nào cho đến khi trả về response.  
   > **[RÀNG BUỘC]** Tối đa 8 bước; mỗi bước bắt buộc có `file`, `tên hàm`, `dòng code`; không suy đoán ngoài 5 tệp đính kèm, thiếu thì ghi `"Chưa rõ"`.  
   > **[ĐỊNH DẠNG]** Bảng: `Bước | Lớp (API/Pipeline/Core) | File & Hàm (dòng) | Biến đổi dữ liệu`.  
   > **[VÍ DỤ MẪU]** `| 1 | API | app/api/routes.py :: ingest_document_file (dòng 94–103) | IngestFileRequest -> gọi process_file() |`
2. **Ví dụ đầu vào:** `<ENDPOINT> = "POST /api/v1/ingestion/file"`
3. **Kết quả nhận được (Thực tế):** Trả về đúng **8 bước** từ `ingest_document_file` (`routes.py:94-103`) $\rightarrow$ `_resolve_safe_document_path` (`routes.py:50-60`) $\rightarrow$ `IngestionPipeline.process_file` (`pipeline.py:32-49`) $\rightarrow$ `load_document` / `TextDocumentLoader.load` (`loader.py:46-91, 107-129`) $\rightarrow$ `process_raw_text` (`pipeline.py:51-85`) $\rightarrow$ `clean_text` (`cleaner.py:12-32`) $\rightarrow$ `chunk_text` (`chunker.py:19-136`) $\rightarrow$ `_to_ingest_response` (`routes.py:28-47, 103`). Mọi chi tiết thuộc `schemas.py`, `config.py`, `exceptions.py` đều được đánh dấu rõ **"Chưa rõ"**.
4. **Nhận xét tốt hay chưa tốt:**
   - **Tốt:** Khóa cứng 5 tệp + quy tắc `"Chưa rõ"` chặn hoàn toàn việc AI tự đoán giá trị cấu hình mặc định.
   - **Chưa tốt:** Nếu muốn xem luôn mã lỗi HTTP và định nghĩa Pydantic schema trong cùng một lượt, cần gắn kèm `app/api/schemas.py`, `app/core/exceptions.py`, `main.py`.
5. **Minh chứng / Nguồn kiểm chứng:** Đối chiếu trực tiếp 5 tệp trong `app/`; kiểm chứng chạy thực tế qua `test_ingest_mock_file_success` ([`tests/test_api.py`](../../tests/test_api.py#L34-L52)) và live HTTP `200 OK (chunks = 6)`.

---

### Prompt Mẫu 3 — Kiểm tra Giả định, Lỗi biên & Rủi ro Bảo mật (Audit Edge-cases)
1. **Nội dung Prompt:**
   > **[VAI TRÒ]** Bạn là Security & QA Engineer kiểm định mã nguồn theo OWASP LLM Top 10 (2025).  
   > **[BỐI CẢNH]** Các tệp `app/api/routes.py` và `app/ingestion/loader.py` của Document Ingestion & Chunking Module.  
   > **[NHIỆM VỤ]** Kiểm tra cách mã nguồn hiện tại xử lý tình huống biên/bảo mật: `"<TÌNH HUỐNG BIÊN>"`.  
   > **[RÀNG BUỘC]** Trích dẫn nguyên văn đoạn code chứng minh kèm tên file và số dòng; nêu rõ lỗ hổng hoặc điểm chưa tối ưu (nếu có); không tự bịa hàm bảo vệ không tồn tại. Chỗ không thấy ghi `"Chưa rõ"`.  
   > **[ĐỊNH DẠNG]** 3 mục ngắn: `(1) Hành vi thật trong code + trích đoạn`, `(2) Kết luận đạt/chưa đạt`, `(3) Đề xuất cải thiện tối đa 3 dòng`.  
   > **[VÍ DỤ MẪU]** `(1) Hành vi thật: app/api/routes.py dòng 136 gọi await file.read() trước khi kiểm tra dung lượng tại dòng 140 -> (2) Chưa tối ưu RAM -> (3) Đọc streaming theo chunk 64KB và dừng ngay khi vượt ngưỡng.`
2. **Ví dụ đầu vào:** `<TÌNH HUỐNG BIÊN> = "Tấn công Path Traversal bằng đường dẫn ../../.env trên POST /api/v1/ingestion/file"`
3. **Kết quả nhận được (Thực tế):**
   - **(1) Hành vi thật:** Trích đúng `routes.py:50-60, 96` (`_resolve_safe_document_path` kiểm tra `candidate.is_relative_to(base_dir)`) và `loader.py:39, 54-58, 121-129`; ghi `"Chưa rõ"` đối với `IngestFileRequest`, `settings.data_dir`, handler HTTP `403`.
   - **(2) Kết luận:** **Đạt** ở tầng API cho kịch bản `../../.env`, nhưng **Chưa đạt hoàn toàn về Defense-in-Depth** vì `loader.py` không tự giới hạn `allowed_dir` và `_resolve_safe_document_path` chưa kiểm tra `\x00` hay `candidate == base_dir`.
   - **(3) Đề xuất cải thiện:** Chặn `\x00` / `is_absolute()` / `candidate == base_dir` ở `_resolve_safe_document_path`; thêm kiểm tra `allowed_dir` trong `load_document()`; mở tệp qua file descriptor để giảm rủi ro TOCTOU.
4. **Nhận xét tốt hay chưa tốt:**
   - **Tốt:** Vai trò Security QA + ví dụ mẫu cụ thể giúp AI soi sâu đúng bản chất phòng thủ nhiều lớp thay vì kết luận chung chung.
   - **Chưa tốt:** Cần thống nhất đúng tên biến `<TÌNH HUỐNG BIÊN>` trong template gốc (tránh gõ nhầm `<TÌNH BIÊN HUỐNG>`).
5. **Minh chứng / Nguồn kiểm chứng:** Đối chiếu [`app/api/routes.py`](../../app/api/routes.py#L50-L60) & [`L96`](../../app/api/routes.py#L96); kiểm chứng HTTP `403 ACCESS_DENIED_PATH` qua [`tests/test_api.py`](../../tests/test_api.py#L66-L74) và live API probe.

---

### Prompt Mẫu 4 — Sinh Sơ đồ Luồng Có Dẫn Chứng Kiểm Chứng (Diagramming)
1. **Nội dung Prompt:**
   > **[VAI TRÒ]** Bạn là Technical Writer chuyên chuẩn hóa tài liệu kiến trúc phần mềm.  
   > **[BỐI CẢNH]** Mã nguồn đã kiểm chứng của chức năng `<TÊN CHỨC NĂNG>` trong thư mục `app/`.  
   > **[NHIỆM VỤ]** Chuyển luồng xử lý đã kiểm chứng thành sơ đồ Flowchart (bao gồm nhánh thành công và các nhánh lỗi chính).  
   > **[RÀNG BUỘC]** Mọi nút đều phải gắn nhãn `[file:dòng]`; tối đa 12 nút để sơ đồ gọn, dễ đọc; tuyệt đối không thêm bước ngoài mã nguồn thật.  
   > **[ĐỊNH DẠNG]** Khối code Mermaid (`flowchart TD`) kèm chú thích ngắn cho từng nhánh lỗi.  
   > **[VÍ DỤ MẪU]** `B["Kiểm tra đuôi .txt\nloader.py:39"] -->|Sai định dạng| E1["Raise UnsupportedFormatError"]`
2. **Ví dụ đầu vào:** `<TÊN CHỨC NĂNG> = "Chia đoạn văn bản có vùng chồng lấn trong chunker.py"`
3. **Kết quả nhận được (Thực tế):** Trả về sơ đồ `flowchart TD` đúng **12 nút** (`chunk_text` `L68` $\rightarrow$ `validate_chunk_config` `L21-28,81` $\rightarrow$ `E1/E2/E3` $\rightarrow$ kiểm tra rỗng `L83-84` trả `[]` $\rightarrow$ `L87-96` $\rightarrow$ vòng lặp `L31-48, 51-65, 102-136`) và phân biệt rõ `chunker.py:83-84` trả `[]` chứ không ném `EmptyDocumentError` như `pipeline.py:63-68`.
4. **Nhận xét tốt hay chưa tốt:**
   - **Tốt:** Giới hạn `tối đa 12 nút` giữ sơ đồ gọn gàng, bám sát từng dòng của `chunker.py`.
   - **Chưa tốt:** Ví dụ mẫu ban đầu dùng thẻ HTML `<br/>` dễ lỗi ở một số trình đọc Markdown/Mermaid strict; đã chỉnh sang dùng `\n` trong chuỗi ngoặc kép để an toàn hơn khi làm Skill Tuần 3.
5. **Minh chứng / Nguồn kiểm chứng:** Đối chiếu trực tiếp [`app/ingestion/chunker.py`](../../app/ingestion/chunker.py#L19-L136) và [`tests/test_chunker.py`](../../tests/test_chunker.py#L1-L101).

---

### Prompt Mẫu 5 — Đề xuất Kịch bản Unit Test Pytest (Review & Test Coverage)
1. **Nội dung Prompt:**
   > **[VAI TRÒ]** Bạn là Senior Automation QA Engineer chuyên Pytest cho hệ thống AI Backend.  
   > **[BỐI CẢNH]** Tệp mã nguồn `<FILE_CODE>` và tệp kiểm thử hiện có `<FILE_TEST>` trong dự án Trustworthy Enterprise RAG Platform (dùng dữ liệu giả lập ABC Corporation).  
   > **[NHIỆM VỤ]** Rà soát các test case hiện có và đề xuất tối đa 5 kịch bản kiểm thử biên còn thiếu (nếu có).  
   > **[RÀNG BUỘC]** Không viết trùng test case đã tồn tại trong `<FILE_TEST>`; mỗi đề xuất phải dẫn đúng dòng code nhánh điều kiện cần phủ; chỉ dùng dữ liệu giả lập, không dùng PII/token thật. Nếu độ phủ đã đủ thì ghi rõ `"Chưa phát hiện thiếu sót rõ rệt"`.  
   > **[ĐỊNH DẠNG]** Bảng: `Tên test case đề xuất | Nhánh code cần phủ (file:dòng) | Dữ liệu đầu vào giả lập | Kết quả kỳ vọng`.  
   > **[VÍ DỤ MẪU]** `| test_upload_rejects_oversized_file | app/api/routes.py:140 | File giả lập 6MB (vượt ngưỡng 5MB) | Trả mã lỗi HTTP 400 / DocumentReadError |`
2. **Ví dụ đầu vào:** `<FILE_CODE> = app/ingestion/chunker.py`, `<FILE_TEST> = tests/test_chunker.py`
3. **Kết quả nhận được (Thực tế — 5 kịch bản biên mới):**

| Tên test case đề xuất | Nhánh code cần phủ (`file:dòng`) | Dữ liệu đầu vào giả lập | Kết quả kỳ vọng |
|---|---|---|---|
| `test_chunk_zero_overlap_preserves_exact_content_without_gaps` | `chunker.py:123-124`, `42-46` | `"Quy trình phê duyệt nội bộ của ABC Corporation áp dụng từ tháng 01."`, `chunk_size=30, chunk_overlap=0` | `chunks[i+1].start_position == chunks[i].end_position` và ghép toàn bộ không mất ký tự |
| `test_chunk_invalid_non_integer_config_raises_error` | `chunker.py:21`, `23` | `(100.5, 20)`, `("100", 20)`, `(None, 0)`, `(100, 10.5)`, `(100, "20")` | Ném `InvalidChunkConfigError` (`status_code == 422`) |
| `test_chunk_exact_boundary_length_equals_chunk_size` | `chunker.py:87` | Chuỗi dài đúng `50` ký tự, `chunk_size=50, chunk_overlap=10` | Trả về đúng 1 `TextChunk` (`end_position == 50`) |
| `test_chunk_candidate_end_at_whitespace_keeps_exact_boundary` | `chunker.py:37-38` | Chuỗi có `\n` tại đúng vị trí `32`, `chunk_size=32, chunk_overlap=5` | Chunk đầu cắt chính xác `end_position == 32` |
| `test_chunk_max_valid_overlap_one_less_than_chunk_size_makes_progress` | `chunker.py:25`, `105`, `126` | Chuỗi `50` ký tự, `chunk_size=20, chunk_overlap=19` | Không lặp vô hạn, `start_position` tăng dần và phủ hết `len(text)` |

4. **Nhận xét tốt hay chưa tốt:**
   - **Tốt:** Quy tắc cấm trùng test cũ + bắt dẫn đúng dòng `if` giúp AI phát hiện chính xác 5 nhánh biên còn trống trong `tests/test_chunker.py`.
   - **Chưa tốt (đã sửa khi lưu mẫu):** Ví dụ mẫu ban đầu trong đề xuất ghi `"413 / DocumentReadError"` tại `routes.py:140`, nhưng kiểm chứng mã nguồn thật (`app/core/exceptions.py:40-44`) thì `DocumentReadError` trả **`400`**. Đã chỉnh lại thành `400 / DocumentReadError` trong bản mẫu trên.
5. **Minh chứng / Nguồn kiểm chứng:** Đối chiếu [`app/ingestion/chunker.py`](../../app/ingestion/chunker.py#L19-L136), [`tests/test_chunker.py`](../../tests/test_chunker.py#L1-L101), [`app/core/exceptions.py`](../../app/core/exceptions.py#L40-L44).

### Checklist tự chấm — Bài tập Bắt buộc 1
- [x] Đã làm đúng yêu cầu của đề bài
- [x] Có minh chứng hoặc nguồn kiểm chứng đi kèm
- [x] Không chứa token, dữ liệu khách hàng hay thông tin cá nhân

---

## PHẦN C: BÀI TẬP MỞ RỘNG (TÙY CHỌN) — CẢI TIẾN MỘT PROMPT TỆ (TRƯỚC / SAU)

- **TRƯỚC (Prompt tệ):** `"Giải thích code chunker.py giúp tôi."`
  - **Kết quả thực tế nhận được:** Trả lời dài (~70 dòng, 3 phần lớn), tự đọc thêm `pipeline.py`, `routes.py`, `exceptions.py`, `tests/test_chunker.py` dù không được yêu cầu; không tách riêng phần chưa có tokenizer/Embedding.
- **SAU (Prompt cải tiến chuẩn 6 phần Tuần 2):**
  > `"Bạn là Senior AI Backend Engineer. Dựa duy nhất vào tệp app/ingestion/chunker.py của dự án Trustworthy Enterprise RAG Platform, hãy giải thích cơ chế tính độ dài đoạn và cách xử lý ranh giới từ khi cắt văn bản. Trình bày tối đa 5 gạch đầu dòng, mỗi ý trích rõ tên hàm và số dòng code; tuyệt đối không suy đoán về tokenizer hay Embedding, chỗ nào không thấy trong file thì ghi 'Chưa rõ'. Ví dụ định dạng: - Hàm chunk_text() đếm độ dài bằng len(text) [chunker.py, dòng 86]."`
  - **Kết quả thực tế nhận được:** Trả về đúng **5 gạch đầu dòng** súc tích (`validate_chunk_config()` L19–28, `chunk_text()` L68–96 & L102–134, `_find_word_boundary_end()` L31–48, `_find_word_boundary_next_start()` L51–65), giữ đúng định dạng `[chunker.py, dòng ...]` và ghi rõ **"cơ chế tokenizer hay Embedding: Chưa rõ vì không có trong tệp"**.
- **Giải thích 6 thay đổi cụ thể:**
  1. Thêm **Vai trò** (`Senior AI Backend Engineer`) $\rightarrow$ nâng chiều sâu phân tích kỹ thuật.
  2. Thêm **Bối cảnh & gắn duy nhất 1 tệp** (`app/ingestion/chunker.py`) $\rightarrow$ khóa phạm vi, không kéo lan man sang các tệp khác.
  3. Thu hẹp **Nhiệm vụ** (chỉ tính độ dài & ranh giới từ) $\rightarrow$ tập trung đúng trọng tâm cần kiểm tra.
  4. Thêm **Ràng buộc & cho phép nói `"Chưa rõ"`** (tối đa 5 ý, cấm đoán tokenizer/Embedding) $\rightarrow$ chặn triệt để ảo giác nhầm ký tự thành token.
  5. Quy định **Định dạng & Bằng chứng** (`tên hàm + số dòng`) $\rightarrow$ dễ mở mã nguồn đối chiếu từng phát biểu.
  6. Thêm **Ví dụ mẫu Few-shot** $\rightarrow$ khóa chặt cấu trúc câu trả lời.

### Checklist tự chấm — Bài tập Mở rộng
- [x] Đã làm đúng yêu cầu của đề bài
- [x] Có minh chứng hoặc nguồn kiểm chứng đi kèm
- [x] Không chứa token, dữ liệu khách hàng hay thông tin cá nhân

---

## PHẦN D: TỰ KIỂM TRA TUẦN 2 (5/5 CÂU ĐÚNG) & SỔ GHI CHÚ

| Câu hỏi | Đáp án | Giải thích đối chiếu theo tài liệu Tuần 2 |
|---|---|---|
| **Câu 1.** Phần nào của prompt giúp AI đỡ phải đoán bối cảnh? | **B. Bối cảnh** | Bối cảnh nêu rõ dự án làm gì và tài liệu liên quan; thiếu bối cảnh AI sẽ tự đoán và dễ đoán sai. |
| **Câu 2.** Few-shot là gì? | **B. Đưa 1–2 ví dụ mẫu để AI bắt chước định dạng** | Few-shot cố định định dạng đầu ra; ví dụ càng sát thực tế thì kết quả càng ổn định. |
| **Câu 3.** Vì sao nên yêu cầu AI trích tên file và dòng code? | Để có **bằng chứng đối chiếu trực tiếp** với nguồn thật | Ý nào không trích được file/dòng code thì coi như chưa kiểm chứng; giúp phát hiện nhanh chỗ AI bịa hoặc suy diễn. |
| **Câu 4.** Câu *"chỗ nào không chắc ghi chưa rõ"* có tác dụng gì? | **B. Giảm việc AI đoán bừa** | Cho phép AI thừa nhận phần chưa biết giúp giảm đáng kể hallucination. |
| **Câu 5.** Kể tên 2 cách kiểm chứng câu trả lời của AI. | **(1) Đối chiếu nguồn** và **(2) Chạy thử** *(cùng Hỏi chéo / Mentor kiểm)* | Mở mã nguồn/tài liệu thật so từng dòng và chạy code/`pytest`/API thực tế; luôn dùng ít nhất 2 cách mỗi lần. |

### Sổ ghi chú cá nhân & Chuẩn bị Tuần 3 (Đủ 3 ý giáo trình)
- **Điều thấy hay & chuẩn bị Tuần 3:** Kết hợp `Few-shot` (cố định định dạng) + `Yêu cầu bằng chứng file:dòng` (cố định độ tin cậy) + `Hỏi nhiều lượt nhỏ` và `Hỏi chéo Agent độc lập` giúp phát hiện cả lỗi sai số dòng tinh vi nhất. Dùng Bộ 5 Prompt mẫu đã chỉnh sửa ở trên kèm `docs/module_map.md` làm nền đóng gói Skill tái sử dụng ở Tuần 3.
- **Câu hỏi gửi Mentor:** Nhờ anh Mentor chọn ngẫu nhiên 2–3 nút trên sơ đồ luồng `POST /api/v1/ingestion/upload` trong `So_Do_Luong_Chuc_Nang_Tuan2.md` (Hình 1) để kiểm chứng chéo với mã nguồn thật.
- **Chỗ còn chưa chắc:** Khi tối ưu chặn file upload quá dung lượng ở `/upload`, em còn phân vân nên đặt giới hạn đọc streaming 64KB ngay trong route FastAPI hay kết hợp thêm middleware kiểm tra `Content-Length` ở tầng Reverse Proxy/ASGI để chặn sớm ngay từ tầng mạng.
