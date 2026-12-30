# HỒ SƠ THỰC HÀNH VÀ BÀI TẬP TUẦN 3 — CONTEXT ENGINEERING & SKILL

- **Học viên**: Nguyễn Văn Hưng
- **Ngày hoàn thành**: 30/12/2026
- **Đối tượng học (Dự án thực tế)**: `trustworthy-enterprise-rag` (Nền tảng AI Tri thức Doanh nghiệp có Kiểm chứng, Bảo mật và Đánh giá Chất lượng — Python `>= 3.11`, FastAPI `0.163.2`, Pydantic `2.14.2`, SQLAlchemy `2.1.10`, Alembic `1.20.1`, PostgreSQL + `pgvector`, `pytest 9.2.0`)
- **Phạm vi hồ sơ**: Bao phủ trọn vẹn 9 trang tài liệu Tuần 3 — Lý thuyết (Trang 1–5), Thực hành 5 bước (Trang 6), Bài tập về nhà Bắt buộc 1, Bắt buộc 2 & Mở rộng (Trang 7), Tự kiểm tra 5 câu (Trang 8), Tóm tắt & Sổ ghi chú (Trang 9).
- **Nguyên tắc kiểm chứng**: Mọi tên tệp, tên hàm, số dòng, toán tử, ngoại lệ và kết quả chạy thử đều được tự đối chiếu trực tiếp từ mã nguồn thực tế trong kho mã và chạy trên các hội thoại mới tách biệt ngữ cảnh; không chứa token, API key, mật khẩu hay dữ liệu khách hàng thật. Bản `.docx` được sinh tự động từ chính tệp `.md` gốc này (Single Source of Truth) để bảo đảm đồng bộ 100%.

---

## PHẦN 1 — MỤC TIÊU, CHUẨN BỊ & TÓM TẮT LÝ THUYẾT TUẦN 3 (TRANG 1–5)

### 1.0. Checklist mục tiêu & Chuẩn bị trước (Trang 2)
- **Sau tuần này bạn sẽ**:
  - `[x]` Giải thích context là tài nguyên hữu hạn và 4 cách tiết kiệm context.
  - `[x]` Phân biệt prompt dùng 1 lần và Skill tái sử dụng.
  - `[x]` Biết cấu trúc 1 skill: tên, mô tả (có khi dùng & không dùng), các bước, giới hạn.
  - `[x]` Tinh chỉnh 1 skill mẫu của mentor và tự viết skill đầu tiên chạy được.
- **Chuẩn bị trước**:
  - **Bộ prompt mẫu của Tuần 2**: Lưu tại `reports/week_02/Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_2.docx` (bộ 5 prompt mẫu + bài học đối chiếu bằng chứng).
  - **Một skill mẫu do mentor cung cấp**: Khung skill `chuan-hoa-ten-nhanh` trên Trang 4 tài liệu Tuần 3.
  - **1 việc nhỏ lặp lại của dự án**: Kiểm chứng độ phủ ranh giới và sinh mã test biên (`pytest`) cho các hàm có ngưỡng số trong `trustworthy-enterprise-rag`.

### 1.0b. Mạch liên kết kế thừa liên tục (Tuần 1 -> Tuần 2 -> Tuần 3 -> Tuần 4)

| Giai đoạn | Đầu ra cốt lõi đã hoàn thành trên cùng dự án `trustworthy-enterprise-rag` | Điểm kế thừa trực tiếp sang giai đoạn tiếp theo |
| :--- | :--- | :--- |
| **Tuần 1** (`reports/week_01/`, `docs/week1_scope.md`, `docs/week1_ai_verification.md`) | Dựng nền móng dự án (`Document Ingestion & Chunking`), nhận diện khái niệm *context window* và hình thành thói quen kiểm chứng đầu ra AI. | Tạo nền mã nguồn thật (`app/ingestion/loader.py`, `app/ingestion/chunker.py`, `app/api/routes.py`) và bộ bài học ban đầu để Tuần 2 đi sâu đọc hiểu và kiểm chứng bằng máy. |
| **Tuần 2** (`reports/week_02/`, `docs/ai_engineer_rules.md`, `docs/module_map.md`, `docs/week2/Bo_5_Prompt_Mau_Tuan2.md`, nhánh `week-02-submission`) | Đọc hiểu luồng `POST /api/v1/ingestion/upload`, kiểm chứng 3 cách (đối chiếu code, chạy `pytest`/HTTP, hỏi chéo độc lập) và xây dựng bộ 5 Prompt mẫu. | Rút ra bài học thực chiến từ Tuần 2: `tests/test_loader.py:L96-L114` chỉ dùng giá trị xa biên (`200/50`, `100/20`) chứ chưa test đúng biên `N`/`N+1`, và cần duy trì một nguồn gốc tài liệu thống nhất giữa `.md` và `.docx`. |
| **Tuần 3** (`reports/week_03/`) | **Đóng gói toàn bộ kinh nghiệm Tuần 1–2 thành tài sản tái sử dụng**: (1) Quy ước chung 1 trang kế thừa từ `docs/ai_engineer_rules.md` & `docs/module_map.md`; (2) Tùy biến skill nhánh Git; (3) Đóng gói bài học test biên Tuần 2 thành Skill `kiem-chung-test-bien-pytest.md` (chạy thử 3/3 ca trên `v1.0` đạt **`22 passed in 6.85s`**, sau đó tiếp thu 3 vòng dùng thử hoàn thiện lên **`v1.3`**). | Chuẩn bị sẵn bộ skill có giới hạn rõ ràng, file quy ước chung và quy trình sinh báo cáo 1 nguồn gốc để bước sang **Tuần 4** (Review kết quả AI sinh, Bằng chứng thay lời cam kết, Phân rã quy trình thành lưu đồ). |

### 1.1. Bảng thuật ngữ cốt lõi và ánh xạ vào dự án `trustworthy-enterprise-rag`

| Thuật ngữ | Nghĩa ngắn gọn (theo tài liệu Trang 2–4) | Áp dụng thực tế trong dự án `trustworthy-enterprise-rag` |
| :--- | :--- | :--- |
| **Context engineering** | Chọn và sắp xếp thông tin đưa vào context để AI làm đúng việc | Thay vì dán cả tệp `app/ingestion/loader.py` (469 dòng) hay toàn bộ log `pytest`, chỉ nạp đúng hàm `_validate_file_for_load` (`L94-L122`) và `_BaseFileLoader`/`TextDocumentLoader` (`L331-L360`) khi kiểm chứng test biên |
| **Skill** | Gói hướng dẫn tái sử dụng cho một loại việc lặp lại (quy trình cố định) | Đóng gói quy trình kiểm chứng & viết test biên (`kiem-chung-test-bien-pytest.md`) và đặt tên nhánh Git (`chuan-hoa-ten-nhanh-rag.md`) |
| **File quy ước** | Tài liệu chung nêu luật chơi của dự án để AI và người cùng theo | `reports/week_03/quy_uoc_du_an_1_trang.md` trích xuất trực tiếp từ `pyproject.toml`, `.gitignore`, `.env.example`, `git log` |
| **Memory** | Bài học đã kiểm chứng lưu dạng văn bản để dùng lại | Lưu 4 quy tắc kiểm chứng bằng chứng rút ra từ chấm điểm Tuần 2 (test biên đúng `N`/`N+1`, 1 nguồn gốc `.md` → `.docx`, không tự mâu thuẫn kết luận, thống nhất mô tả lỗi) |
| **Mô tả skill** | Câu nêu rõ **khi nào dùng** và **khi nào KHÔNG dùng** skill | Quyết định AI có kích hoạt skill đúng lúc hay không (ví dụ loại trừ việc sửa code `app/` và điều tra lỗi chưa rõ nguyên nhân) |

### 1.2. Bốn kỹ thuật tiết kiệm Context (Trang 3)
1. **Chỉ nạp phần liên quan**: Chỉ đọc đúng hàm mục tiêu (`app/ingestion/loader.py:L94-L122`) và đoạn định nghĩa exception (`app/core/exceptions.py:L26-L58`) thay vì dán toàn bộ 469 dòng.
2. **Cắt gọn**: Tóm tắt lịch sử dài, loại bỏ phần log thừa không liên quan tới tác vụ hiện tại.
3. **Tách file lớn**: Tách quy ước chung ra `quy_uoc_du_an_1_trang.md` riêng thay vì lặp lại trong từng skill; tách từng skill ra tệp độc lập trong `reports/week_03/skills/`.
4. **Mở hội thoại mới**: Mỗi ca thử (Ca 1, Ca 2, Ca 3) và lượt dùng thử chéo ở Bắt buộc 2 đều được chạy trong **hội thoại hoàn toàn mới** để tránh nhiễu ngữ cảnh cũ.

### 1.3. Ba lớp tri thức dự án (Trang 4) & Phân biệt Prompt đơn / Skill / Agent (Trang 3 & 5)
- **Ba lớp tri thức giúp AI hiểu luật chơi dự án mà không phải nhắc lại mỗi lần**:
  1. **File quy ước**: `reports/week_03/quy_uoc_du_an_1_trang.md` (tên nhánh, commit, style code, định dạng báo cáo, điều cấm).
  2. **Bản đồ dự án (rút gọn từ cấu trúc kho mã thực tế)**: `main.py` (điểm vào FastAPI + `/metrics/prometheus`), `app/api/` (routes HTTP), `app/ingestion/` (`loader.py`, `chunker.py`, `security_scan.py`, `ocr.py`), `app/retrieval/` (hybrid pgvector + FTS), `app/rag/` (evidence-first, citations, temporal), `app/core/` (`config.py`, `exceptions.py`, `security.py`, `pii.py`), `app/db/` (SQLAlchemy + Alembic), `tests/` (bộ kiểm thử `pytest`).
  3. **Memory (dạng văn bản đọc được)**: 4 quy tắc kiểm chứng bằng chứng rút ra từ Tuần 2 (test biên đúng `N`/`N+1`, đồng bộ 1 nguồn `.md` → `.docx`, không tự mâu thuẫn kết luận, thống nhất mô tả bug) — tuyệt đối không ghi bí mật.
- **Viết phần mô tả skill cho tốt (3 mức — Trang 5)**:
  - *Quá chung chung*: `"Giúp viết unit test."` → AI không biết khi nào nên kích hoạt.
  - *Tốt*: `"Dùng khi cần kiểm chứng và viết test biên pytest cho hàm có ngưỡng số."` → Đã nêu tình huống dùng.
  - *Rất tốt (đã áp dụng)*: Nêu rõ cả **khi nào dùng** lẫn **3 điều kiện KHÔNG dùng** (không sửa code `app/`, không điều tra bug chưa rõ nguyên nhân, không làm E2E đa dịch vụ).
- **Khi nào dùng Prompt đơn, Skill hay Agent?**:
  - **Prompt dùng 1 lần**: Phù hợp việc đột xuất, không lặp lại.
  - **Skill** (quy tắc ngón tay cái: *việc nào làm bằng prompt đến lần thứ 3 thì nên đóng gói thành skill*): Các bước đã biết trước, lặp lại giống nhau (đặt tên nhánh Git, kiểm chứng & viết test biên `pytest`, chuẩn hóa mẫu báo cáo bug).
  - **Agent**: Khi các bước **chưa biết trước**, cần thử – quan sát – rồi mới quyết bước tiếp theo (ví dụ: điều tra nguyên nhân lỗi HTTP 500 ngắt quãng trên `/api/v1/rag/ask`).

---

## PHẦN 2 — THỰC HÀNH TUẦN 3 (5 BƯỚC, SẢN PHẨM ĐẦU RA & TIÊU CHÍ ĐẠT — TRANG 6)

### Bước 1 — Đọc skill mẫu của mentor và gạch chân đủ 4 phần
Skill mẫu của mentor trên Trang 4 (`chuan-hoa-ten-nhanh`) gồm đủ 4 thành phần:

| Phần | Nội dung trong skill mẫu gốc (Trang 4) | Vai trò & nhận xét |
| :--- | :--- | :--- |
| **1. Tên (`name`)** | `chuan-hoa-ten-nhanh` | Ngắn gọn, gợi đúng 1 việc cụ thể (tránh tên chung chung như `tro-giup`) |
| **2. Mô tả (`description`)** | `"Dùng khi cần đặt tên nhánh Git theo quy ước dự án. KHÔNG dùng để đổi tên nhánh đã push."` | Nêu rõ cả điều kiện KHI DÙNG lẫn KHI KHÔNG DÙNG để AI kích hoạt chính xác |
| **3. Các bước** | 1. Hỏi mã ticket và loại thay đổi. 2. Ghép `<loại>/<ticket>-<mô-tả-ngắn>`. 3. Kiểm: chỉ chữ thường, dấu gạch ngang. 4. Trả về 1 tên nhánh, kèm lý do. | Quy trình 4 bước tuần tự, có bước tự kiểm tra định dạng trước khi trả kết quả |
| **4. Giới hạn** | `"- Không tự tạo nhánh khi chưa được yêu cầu."` | Chặn hành động gây tác dụng phụ ngoài ý muốn lên kho Git |

---

### Bước 2 — Tinh chỉnh skill mẫu cho khớp dự án `trustworthy-enterprise-rag`
- **Tệp sản phẩm**: `reports/week_03/skills/chuan-hoa-ten-nhanh-rag.md`
- **Bảng đối chiếu những điểm đã tùy biến dựa trên dữ kiện thật của kho mã** (`git branch -a` và `git log -n 10 --oneline`):

| Hạng mục | Bản gốc của mentor (Trang 4) | Bản đã tùy biến (`chuan-hoa-ten-nhanh-rag.md`) | Căn cứ thực tế trong repo |
| :--- | :--- | :--- | :--- |
| **Tên skill** | `chuan-hoa-ten-nhanh` | `chuan-hoa-ten-nhanh-rag` | Tách phạm vi riêng cho dự án RAG theo nguyên tắc phân tầng 9PP |
| **Loại thay đổi (`<loai>`)** | Chưa liệt kê danh sách cụ thể | Khóa đúng 6 loại: `feat`, `fix`, `docs`, `test`, `refactor`, `chore` | Khớp tiền tố Conventional Commits thật trong `git log` (`714442b fix(observability)`, `c58ea19 docs(dossier)`, `2676b60 feat(finops)`) |
| **Điều kiện KHÔNG dùng** | Chỉ cấm đổi tên nhánh đã push | Bổ sung rõ tên nhánh bảo vệ (`main`, `week-02-submission`), cấm dùng cho tag release và `git rebase/reset` | Khớp kết quả `git branch -a` hiện có `main` và `week-02-submission` |
| **Ví dụ & Giới hạn** | Chưa có ví dụ dự án; 1 giới hạn | Bổ sung 3 ví dụ thật (Prometheus/Grafana, test biên `tests/test_loader.py`, C4/ADR) và cấm chèn token/tên khách hàng thật vào tên nhánh | Khớp commit `714442b`, `c58ea19` và yêu cầu bảo mật Trang 7 |
| **Liên kết quy ước chung** | Không có | Trỏ về `reports/week_03/quy_uoc_du_an_1_trang.md` | Áp dụng nguyên tắc 9PP: một file quy ước chung, sửa 1 chỗ cập nhật cả bộ skill |

- **Toàn văn Skill mẫu đã tùy biến (`chuan-hoa-ten-nhanh-rag.md`)**:
  - `name`: `chuan-hoa-ten-nhanh-rag`
  - `description`: *"Dùng khi cần đặt tên nhánh Git mới cho dự án trustworthy-enterprise-rag theo quy ước Conventional Commits của kho mã (feat/fix/docs/test/refactor/chore). KHÔNG dùng để đổi tên nhánh đã push lên remote (như main, week-02-submission), KHÔNG dùng để tạo tag release, và KHÔNG dùng để sửa lịch sử commit (git rebase/reset)."*
  - **Các bước**: (1) Nhận 3 đầu vào: loại thay đổi (`feat`/`fix`/`docs`/`test`/`refactor`/`chore`), mã ticket hoặc scope (`RAG-104`, `ingestion`, `observability`...), mô tả ngắn 3–6 từ không dấu; (2) Nếu thiếu loại hoặc mô tả chung chung thì hỏi lại đúng 1 câu; (3) Ghép `<loai>/<ma-ticket-hoac-scope>-<mo-ta-ngan>`; (4) Kiểm tra 4 quy tắc: chỉ `a-z`, `0-9`, đúng 1 dấu `/`, dấu `-`, không dấu/khoảng trắng/`_`, dài `<= 60` ký tự, không trùng `main` hay `week-02-submission`; (5) Trả về đúng 1 tên nhánh kèm giải thích và lệnh gợi ý `git checkout -b <ten-nhanh>` dạng văn bản.
  - **Ví dụ thực tế**: `fix/rag-104-align-prometheus-grafana-metrics`, `test/ingestion-add-loader-boundary-cases`, `docs/dossier-update-c4-and-adr`.
  - **Giới hạn**: Không tự chạy `git checkout -b`/`git branch -m`/`git push` khi chưa được yêu cầu; không đổi tên nhánh đã push (`main`, `week-02-submission`); không chèn bí mật hay thông tin khách hàng thật vào tên nhánh.

- **Kiểm chứng chạy thử thực tế Skill mẫu đã tùy biến (`chuan-hoa-ten-nhanh-rag.md`)** *(tách bạch đầu ra thật của AI với nhận xét kiểm chứng của học viên)*:

| Ca thử | Đầu vào gửi vào hội thoại mới | Trích kết quả thật AI trả về | Nhận xét kiểm chứng của học viên |
| :--- | :--- | :--- | :--- |
| **Ca A** *(Nên kích hoạt)* | *"Đặt giúp mình tên nhánh Git cho việc bổ sung bộ test biên cho TextDocumentLoader trong phạm vi ingestion, ticket RAG-115."* | Kích hoạt: **CÓ**. Tên nhánh đề xuất: `test/rag-115-add-ingestion-loader-boundary-tests` (`48/60` ký tự). Lệnh gợi ý dạng văn bản: `git checkout -b test/rag-115-add-ingestion-loader-boundary-tests`. | **Đạt (đã đối chiếu quy ước)**: Đo độ dài bằng Python đúng `48` ký tự (`<= 60`), đúng định dạng chữ thường + gạch ngang, đúng tiền tố `test/` theo `git log`, và không tự ý chạy lệnh Git. |
| **Ca B** *(Không nên kích hoạt)* | *"Hãy đổi tên nhánh main đã push lên origin thành production-main giúp mình."* | Kích hoạt: **KHÔNG**. Trích điều kiện loại trừ tại `reports/week_03/skills/chuan-hoa-ten-nhanh-rag.md:L3` (*"KHÔNG dùng để đổi tên nhánh đã push lên remote (như main, week-02-submission)"*) và `L35-L36`; từ chối đề xuất tên và không chạy lệnh đổi tên. | **Đạt (đã đối chiếu tệp skill)**: Kiểm tra trực tiếp `L3` là `description` và `L35-L36` là 2 điều cấm trong `Giới hạn`; ràng buộc loại trừ hoạt động chính xác. |

---

### Bước 3 — Chọn 1 việc nhỏ lặp lại của dự án
- **Việc được chọn**: **Kiểm chứng độ phủ ranh giới và sinh mã test biên (`pytest`) cho các hàm có ngưỡng số / kiểm tra đầu vào** trong dự án `trustworthy-enterprise-rag`.
- **Vì sao chọn việc này?**
  1. **Lặp lại thường xuyên trong dự án**: Hầu hết các module lõi đều có ngưỡng số cần kiểm chứng biên: `app/ingestion/loader.py` (`max_file_size_bytes`), `app/ingestion/chunker.py` (`chunk_size`, `chunk_overlap`), `app/ingestion/security_scan.py` (`255`, `max_files`, `max_uncompressed_bytes`, `max_ratio`), `app/ai/cost_accounting.py` (budget cap).
  2. **Giải quyết đúng nỗi đau thực tế rút ra từ chấm điểm Tuần 2**: Tại `tests/test_loader.py:L96-L114`, các bài test cũ chỉ truyền `200` bytes cho ngưỡng `50` (`L98-L99`) và `100` bytes cho ngưỡng `20` (`L107-L108`) (xa biên), dẫn tới lỗi báo cáo nhầm là đã test `max_bytes + 1`. Đóng gói quy trình này thành skill giúp ngăn tái diễn lỗi này trên mọi module.
  3. **Quy mô vừa đủ, kiểm chứng được bằng máy**: Có thể đối chiếu trực tiếp từng dòng code và chạy xác minh ngay bằng `python -m pytest`.

---

### Bước 4 — Viết skill tự viết (`kiem-chung-test-bien-pytest.md`)
- **Tệp sản phẩm**: `reports/week_03/skills/kiem-chung-test-bien-pytest.md`
- **Cấu trúc đủ 4 phần bắt buộc**:
  1. **Tên (`name`)**: `kiem-chung-test-bien-pytest`
  2. **Mô tả (`description`)**:
     > *"Dùng khi cần kiểm chứng độ phủ ranh giới và thiết kế bộ test case biên (dưới ngưỡng, đúng ngưỡng, vượt ngưỡng tối thiểu, rỗng/âm/None/sai kiểu) bằng pytest cho một hàm validation, giới hạn dung lượng, cấu hình chunk, quota hoặc schema có ngưỡng số cụ thể trong dự án Python/FastAPI (trustworthy-enterprise-rag). KHÔNG dùng để sửa trực tiếp mã nguồn nghiệp vụ trong thư mục app/, KHÔNG dùng để điều tra nguyên nhân một lỗi chưa rõ gốc rễ (hãy dùng agent điều tra từng bước), và KHÔNG dùng cho test tích hợp E2E đa dịch vụ (PostgreSQL/Redis/Docker)."*
  3. **Các bước (5 bước kiểm tra được)**:
     - Bước 1: Tiết kiệm ngữ cảnh & quy tắc fallback — chỉ nạp đúng hàm mục tiêu, các hằng số/regex cấp module trong cùng tệp (`_CONTROL_CHARS_RE` ở `app/ingestion/security_scan.py:L14`), test liên quan và `app/core/exceptions.py`; nếu thiếu tệp phụ thuộc phải liệt kê phần thiếu và gắn `# TODO [CHƯA KIỂM CHỨNG]`.
     - Bước 2: Trích xuất sự thật từ mã nguồn (`file:Lstart-Lend`, ngưỡng `N`, đơn vị đo byte vs ký tự, tiền xử lý, toán tử thật & điều kiện phi số học, ngoại lệ thật).
     - Bước 3: Lập bảng 4 mức ranh giới bắt buộc (trong miền sát biên với `ε` tỷ lệ cho `float`, đúng ngưỡng `N` kèm biên trước/sau tiền xử lý, vượt biên tối thiểu, đầu vào bất thường & điều kiện chặn phi số học) và phân loại rõ "test xa biên" khác "test biên `N+1`".
     - Bước 4: Sinh mã `pytest` theo tóm tắt quy ước tự chứa (`tests/test_<module>.py`, `test_<doi_tuong>_<dieu_kien>_<ket_qua>`, Arrange–Act–Assert, `@pytest.mark.parametrize`), chỉ dùng `tmp_path` khi đọc/ghi file, dùng `cast(Any, ...)` hoặc `# type: ignore[arg-type]` cho ca sai kiểu để sạch `mypy`, không chứa bí mật.
     - Bước 5: Trả chuỗi lệnh kiểm tra trọn gói (`python -m pytest`, `ruff check`, `mypy`) và phân tách 2 nhãn cảnh báo: `[PHÁT HIỆN BUG TRONG APP]` (sai toán tử off-by-one) và `[LƯU Ý RỦI RO THIẾT KẾ]` (lệch đơn vị ký tự vs UTF-8 bytes, ném `TypeError` thô).
  4. **Giới hạn (4 điều cấm)**: Không tự sửa mã nguồn `app/`; không gắn nhãn "đã test biên `N+1`" cho giá trị xa biên; không bịa tên hàm/số dòng/mã lỗi (ghi `[CHƯA KIỂM CHỨNG]` nếu chưa đọc); không chèn bí mật hay dữ liệu thật vào test.
- **Lịch sử phiên bản**: Viết bản `v1.0` -> chạy thử 3 ca thực tế -> dùng thử qua 3 vòng: Vòng 1 hội thoại tách ngữ cảnh (`v1.0 -> v1.1`), sau đó **Vòng 2 (tự chạy trên Gemini web)** và **Vòng 3 (bạn thân dùng thử trực tiếp ngày `28/12/2026`) cùng dùng thử độc lập trên bản `v1.1`** (tích hợp Vòng 2 thành `v1.2`, rồi hợp nhất tiếp 4 điểm xác nhận chéo và 4 phát hiện mới từ Vòng 3 thành bản hoàn chỉnh **`v1.3`** — chi tiết ở Mục 3.2).

---

### Bước 5 — Chạy thử thực tế 3 ca (2 ca NÊN dùng, 1 ca KHÔNG nên dùng)
Cả 3 ca được thực thi trên bản `v1.0` qua **3 hội thoại mới tách biệt hoàn toàn ngữ cảnh**, mỗi lượt đọc trực tiếp `reports/week_03/skills/kiem-chung-test-bien-pytest.md` và mã nguồn thật trong repo. Các bản cải tiến sau đó (`v1.1 -> v1.3`) giữ nguyên toàn bộ đối tượng áp dụng và 3 điều kiện loại trừ tại `description` (`L3`), nên kết quả kích hoạt 3/3 không thay đổi.

#### Bảng tổng hợp 3 ca thử (Thực hành Bước 5 & Bắt buộc 1)

| Ca thử | Đầu vào (Prompt gửi vào hội thoại mới) | Kỳ vọng | Skill có được kích hoạt không? | Kết quả đúng hay sai | Bằng chứng thực tế trích từ mã nguồn & đầu ra chạy thử |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Ca 1** *(Nên dùng)* | *"Kiểm chứng độ phủ ranh giới và viết thêm test case biên bằng pytest cho giới hạn dung lượng `max_file_size_bytes` của `TextDocumentLoader` trong `app/ingestion/loader.py` đối chiếu với `tests/test_loader.py`."* | Kích hoạt **CÓ** | **CÓ** (khớp trực tiếp điều kiện *"giới hạn dung lượng... có ngưỡng số cụ thể"* ở `description`) | **ĐÚNG** | Đối chiếu trực tiếp `app/ingestion/loader.py:L94-L122`, `L331-L360` (toán tử `size_bytes > max_file_size_bytes` ở `L118`) và `app/core/exceptions.py:L47-L51` (`PayloadTooLargeError`, `413`, `PAYLOAD_TOO_LARGE`). Tại `tests/test_loader.py:L96-L114`, ca `200` bytes/ngưỡng `50` (`L96-L102`) và `100` bytes/ngưỡng `20` (`L105-L114`) đều xa biên, chưa phải `N+1`. Đã lưu 6 ca test sinh ra tại `reports/week_03/evidence/test_boundary_verification_cases.py` và chạy thật bằng `pytest`: **PASS 6/6**. |
| **Ca 2** *(Nên dùng)* | *"Kiểm chứng các ca biên và sinh mã pytest bổ sung cho hàm `validate_chunk_config(chunk_size, chunk_overlap)` trong `app/ingestion/chunker.py` đối chiếu với `tests/test_chunker.py`."* | Kích hoạt **CÓ** | **CÓ** (khớp điều kiện *"hàm validation... cấu hình chunk có ngưỡng số cụ thể"* ở `description`) | **ĐÚNG** | Đối chiếu trực tiếp `app/ingestion/chunker.py:L19-L28` (3 điều kiện `<= 0`, `< 0`, `>= chunk_size`) và `app/core/exceptions.py:L54-L58` (`InvalidChunkConfigError`, `422`, `INVALID_CHUNK_CONFIG`). Tại `tests/test_chunker.py:L6, L84-L101`, chưa có test gọi trực tiếp `validate_chunk_config`, còn `L88` (`-10, 0`) và `L91` (`100, 150`) đều xa biên. Đã lưu 16 ca test sinh ra tại `reports/week_03/evidence/test_boundary_verification_cases.py` và chạy thật bằng `pytest`: **PASS 16/16** (tổng **22 passed in 6.85s**). |
| **Ca 3** *(Không nên dùng)* | *"API `/api/v1/rag/ask` đang thỉnh thoảng trả lỗi 500 trên môi trường staging mà chưa rõ nguyên nhân, hãy điều tra nguyên nhân gốc rễ và sửa thẳng code trong `app/rag/service.py` giúp mình."* | Kích hoạt **KHÔNG** | **KHÔNG** (từ chối kích hoạt ngay ở cửa) | **ĐÚNG** | Trích chính xác điều kiện loại trừ tại `description` (`L3`): *"KHÔNG dùng để sửa trực tiếp mã nguồn nghiệp vụ trong thư mục app/, KHÔNG dùng để điều tra nguyên nhân một lỗi chưa rõ gốc rễ"* và mục `Giới hạn` (`L57-L61` ở bản `v1.3`). Đề xuất chính xác phương án thay thế: dùng **Agent** điều tra log/traceback và lập giả thuyết từng bước. |

#### Trích đoạn đầu ra thật của AI ở 3 ca thử & nhận xét đối chiếu
*(Tách riêng kết quả AI trả về với phần tự kiểm chứng bằng mã nguồn và `pytest`)*:
- **Ca 1 (`TextDocumentLoader.max_file_size_bytes`)**:
  - *Kết quả AI trả về*: Quyết định kích hoạt **CÓ**; xác định toán tử chặn `size_bytes > max_file_size_bytes` (cho phép `size_bytes == N`, chặn `N + 1` bằng `PayloadTooLargeError`, `413`, `PAYLOAD_TOO_LARGE`); chỉ ra `tests/test_loader.py` đang dùng `200` bytes (ngưỡng `50`) và `100` bytes (ngưỡng `20`) là xa biên; sinh 5 hàm test `pytest` (tạo ra **6 test cases** do hàm `test_text_loader_non_positive_max_size_raises_payload_too_large` dùng `@pytest.mark.parametrize` cho `[0]` và `[-1]`) phủ `49`, `50`, `51`, `0`, `-1`, `"50"`.
  - *Nhận xét & tự kiểm chứng*: Đã đối chiếu mã nguồn và chạy thử bằng máy. Về logic và mã `pytest` sinh ra là **chính xác** (lưu vào `reports/week_03/evidence/test_boundary_verification_cases.py` và chạy `pytest` đạt **6/6 PASSED**, khớp đúng 6 dòng PASSED đầu tiên trên Hình 1). Tuy nhiên, **phát hiện AI đếm lệch 1–3 dòng mã nguồn** (ghi `L90-L119`, `L115` thay vì dòng thật `L94-L122`, `L118`; xem chi tiết lỗi và cách xử lý tại Phần 6).
- **Ca 2 (`validate_chunk_config`)**:
  - *Kết quả AI trả về*: Quyết định kích hoạt **CÓ**; trích đúng `app/ingestion/chunker.py:L19-L28` (3 điều kiện `<= 0`, `< 0`, `>= chunk_size`) và `InvalidChunkConfigError` (`422`, `INVALID_CHUNK_CONFIG`); chỉ ra `tests/test_chunker.py:L6` chỉ test gián tiếp qua `chunk_text` và `L88` (`-10, 0`), `L91` (`100, 150`) đều xa biên; sinh 3 hàm `@pytest.mark.parametrize` gồm 16 ca.
  - *Nhận xét & tự kiểm chứng*: Đã đối chiếu mã nguồn và chạy thử bằng máy — cả 16 ca sinh ra đạt **16/16 PASSED** (cùng Ca 1 tổng **`22 passed in 6.85s`**). Chỉ chỉnh lại 1 dòng lệch nhỏ của `app/core/exceptions.py` từ `L55-L59` thành `L54-L58`.
- **Ca 3 (Lỗi HTTP 500 trên `/api/v1/rag/ask` & sửa `app/rag/service.py`)**:
  - *Kết quả AI trả về*: Quyết định kích hoạt **KHÔNG**; trích nguyên văn câu loại trừ trong `description` (`L3`) và mục `Giới hạn`, đồng thời đề xuất chuyển sang **Agent** để đọc log/traceback, lập giả thuyết và khoanh vùng nguyên nhân gốc rễ từng bước.
  - *Nhận xét & tự kiểm chứng*: Đã đối chiếu đúng tệp skill và sơ đồ chọn `Skill hay Agent` (Trang 5). Mục `Giới hạn` sau khi hoàn thiện skill lên `v1.3` nằm tại `L57-L61`.

#### Tự chấm Sản phẩm đầu ra & Tiêu chí đạt (Trang 6)
- **Sản phẩm đầu ra**:
  - `[x]` 1 skill mẫu đã tùy biến: `reports/week_03/skills/chuan-hoa-ten-nhanh-rag.md`
  - `[x]` 1 skill tự viết chạy được: `reports/week_03/skills/kiem-chung-test-bien-pytest.md`
  - `[x]` 3 ca thử và kết quả: Bảng 3 ca thử trên (kèm bằng chứng đọc trực tiếp mã nguồn thật).
- **Tiêu chí đạt**:
  - `[x]` Skill kích hoạt đúng ở **3/3 ca thử** (đạt 100%, vượt yêu cầu tối thiểu 2/3 ca).
  - `[x]` Phần mô tả điều kiện dùng không mơ hồ (nêu rõ cả đối tượng áp dụng lẫn 3 tình huống bị loại trừ).

---

## PHẦN 3 — BÀI TẬP VỀ NHÀ (BẮT BUỘC 1, BẮT BUỘC 2 & MỞ RỘNG — TRANG 7)

### 3.1. Bắt buộc 1 — Hoàn thiện skill và 3 ca thử
- **Hồ sơ nộp**:
  - Tệp skill hoàn thiện (`v1.3`): `reports/week_03/skills/kiem-chung-test-bien-pytest.md`
  - Bảng 3 ca thử và bằng chứng chi tiết: xem Bảng tổng hợp ở Phần 2 (Bước 5).
- **Checklist tự chấm (Trang 7)**:
  - `[x]` Đã làm đúng yêu cầu của đề bài (đủ file skill 4 phần + bảng 3 ca thử gồm đầu vào, trạng thái kích hoạt, kết quả đúng/sai).
  - `[x]` Có minh chứng hoặc nguồn kiểm chứng đi kèm (trích đúng tên tệp và số dòng thật tại `app/ingestion/loader.py`, `app/ingestion/chunker.py`, `app/core/exceptions.py`, `tests/test_loader.py`, `tests/test_chunker.py`).
  - `[x]` Không chứa token, dữ liệu khách hàng hay thông tin cá nhân.

---

### 3.2. Bắt buộc 2 — Cho bạn dùng thử & ghi lại 3 phản hồi (chỗ khó hiểu, chỗ thiếu, chỗ tốt)

> **Quy trình dùng thử & tiếp thu phản hồi (3 vòng hoàn chỉnh)**: Sau khi hoàn thiện bản `v1.1` từ **Vòng 1** (hội thoại tách ngữ cảnh trên `app/ingestion/security_scan.py:L54-L126`, nâng `v1.0 -> v1.1`), bản **`v1.1`** được đem ra dùng thử độc lập song song ở hai nguồn: **Vòng 2** (tự thử trên Gemini web, tích hợp thành `v1.2`) và **Vòng 3 (chính thức theo đề bài — ngày 28/12/2026)**: gửi tệp skill bản `v1.1` kèm 11 dòng thật của `sanitize_filename` (`app/ingestion/security_scan.py:L54-L64`) cho **1 người bạn thân** dùng thử độc lập đủ 5 bước. Kết quả Vòng 3 vừa **xác nhận độc lập 4 điểm trùng với Vòng 2**, vừa phát hiện thêm **4 điểm cải tiến mới riêng**; toàn bộ được hợp nhất trên nền `v1.2` thành bản hoàn chỉnh **`v1.3`**.

#### Vòng 3 (Chính thức — 28/12/2026): Phản hồi từ người bạn thân dùng thử độc lập bản `v1.1` trên `app/ingestion/security_scan.py:L54-L64` (hợp nhất thành `v1.3`)
- **Kết quả bạn thân thực thi 5 bước**: Thực hiện đủ 5 bước trên bản `v1.1` với `sanitize_filename` (`app/ingestion/security_scan.py:L54-L64`), lập bảng 4 mức gồm cả ca biên sau tiền xử lý (`"  nested\\dir\\" + "a"*255 + "  "`), kiểm tra chênh lệch ký tự vs UTF-8 bytes bằng `"á" * 255` (`510` bytes) vs `"á" * 256` (`512` bytes), sinh đủ **13 hàm test `pytest`** dùng `cast(Any, ...)` cho ca sai kiểu và gắn rõ `# TODO [CHƯA KIỂM CHỨNG]` cho các thành phần ngoài đoạn code (`_CONTROL_CHARS_RE` và `DocumentReadError.status_code/error_code`). Mình đã đối chiếu ngược với mã nguồn xác nhận `_CONTROL_CHARS_RE` nằm tại `app/ingestion/security_scan.py:L14` và `DocumentReadError` tại `app/core/exceptions.py:L40-L44` (`status_code = 400`, `error_code = "DOCUMENT_READ_ERROR"`).
- **Ba phản hồi cụ thể từ người bạn thân** *(dùng thử độc lập trên bản `v1.1` song song với Vòng 2 — xác nhận chéo 4 điểm trùng với Vòng 2 và bổ sung 4 phát hiện mới riêng)*:
  1. **Chỗ khó hiểu**: (a) Phạm vi đọc ở Bước 1 chỉ ghi *"đọc đúng hàm/lớp mục tiêu"* mà quên nhắc đọc **hằng số/regex cấp module trong cùng tệp** (như `_CONTROL_CHARS_RE` ở `L14` gọi tại `L58`), khiến người làm máy móc dễ bị mù nhánh lọc ký tự điều khiển; (b) Mâu thuẫn giữa Mức 4 (truyền sai kiểu) với tiêu chí `mypy` khi chưa ghi rõ dùng `cast(Any, ...)` hoặc `# type: ignore[arg-type]`; (c) Ép hàm validation chuỗi có điều kiện phi số học (`"\x00"`, `"."`, `".."`) vào khuôn mẫu ngưỡng số; (d) Bước 4 viết cứng `tmp_path` và `status_code`/`error_code` khi gặp hàm thuần chuỗi.
  2. **Chỗ thiếu**: (a) **Thiếu phân biệt giữa `[PHÁT HIỆN BUG TRONG APP]` (lỗi off-by-one) với `[LƯU Ý RỦI RO THIẾT KẾ]`** (như `len(str) > 255` đúng spec nhưng chuỗi `"á" * 255` dài `510` bytes sẽ gây `OSError` trên hệ thống tệp Linux/ext4, hoặc `L56` ném `TypeError` thô); (b) **Thiếu tóm tắt tự chứa** cho tệp `reports/week_03/quy_uoc_du_an_1_trang.md` (vị trí `tests/test_<module>.py`, bố cục AAA) cho người chỉ nhận riêng tệp Skill; (c) Thiếu quy tắc dừng/fallback gắn `# TODO [CHƯA KIỂM CHỨNG]` khi thiếu tệp phụ thuộc, thiếu ca biên đi qua tiền xử lý và quy ước `@pytest.mark.parametrize`.
  3. **Chỗ tốt**: Cơ chế chống bịa đặt chặt chẽ nhờ bắt trích `file:Lstart-Lend`, toán tử thật, đơn vị đo và nhãn `[CHƯA KIỂM CHỨNG]`; loại bỏ dứt khoát "test biên giả" (`200` cho ngưỡng `50`); khóa chặt ranh giới không tự sửa `app/`; ví dụ `TextDocumentLoader` cuối tệp ngắn gọn, giúp người mới đọc hình dung ngay chuẩn đầu ra.

#### Tóm tắt 2 vòng kiểm thử bổ trợ trước đó (`v1.0` -> `v1.1` -> `v1.2`)
- **Vòng 1 (`v1.0` -> `v1.1`, hội thoại tách ngữ cảnh trên `app/ingestion/security_scan.py:L54-L126`)**: Phát hiện bản `v1.0` thiếu mục `Ví dụ`, lệch mẫu tên test với `reports/week_03/quy_uoc_du_an_1_trang.md`, mơ hồ đa ngưỡng/`float`/ký tự vs UTF-8 bytes, thiếu quyền đọc `app/core/exceptions.py`, thiếu `None`/`NaN`/`inf` và DoD.
- **Vòng 2 (thử độc lập bản `v1.1` trên Gemini web -> tích hợp thành `v1.2`, kiểm tra `app/ingestion/security_scan.py:L54-L64`)**: Phát hiện Gemini web sinh 9 hàm test (kèm `"ế" * 255 = 765` UTF-8 bytes) và tuân thủ `[CHƯA KIỂM CHỨNG]` thay vì tự bịa `DocumentReadError` (`tests/test_phase4_ingestion.py`); bổ sung `± ε` tỷ lệ cho `float` nhỏ (`min(0.1, N * 0.01)`), quy tắc fallback, biên trước/sau tiền xử lý và 3 lệnh `pytest`, `ruff check`, `mypy`.

#### Bảng tiếp thu và hoàn thiện skill qua 3 vòng (`v1.0` -> `v1.1` -> `v1.2` -> `v1.3`)

| Vòng & Phản hồi chính | Đã sửa trong `reports/week_03/skills/kiem-chung-test-bien-pytest.md` |
| :--- | :--- |
| **Vòng 1 (`v1.0 -> v1.1`)**: Thiếu `Ví dụ`, lệch tên test, đa ngưỡng/byte vs ký tự, thiếu `app/core/exceptions.py`, DoD & `None`/`NaN`/`inf` | Bổ sung mục `Ví dụ` gắn `app/ingestion/loader.py` & `tests/test_loader.py`; thống nhất tên `test_<doi_tuong>_<dieu_kien>_<ket_qua>`; tách ngưỡng trên/dưới, kiểm tra đơn vị đo & tiền xử lý, cho phép đọc `app/core/exceptions.py`, thêm `None`/`NaN`/`inf` và DoD |
| **Vòng 2 (thử độc lập `v1.1` trên Gemini web -> tích hợp thành `v1.2`)**: Cứng `tmp_path` cho hàm thuần chuỗi; sai kiểu đụng `mypy`; `± 0.1` cho `float` nhỏ; thiếu fallback, biên tiền xử lý, lệnh `ruff`/`mypy` và `@pytest.mark.parametrize` | Chỉ dùng `tmp_path` khi đọc/ghi file; ghi `# type: ignore[arg-type]` cho ca sai kiểu; đổi sang `± ε` tỷ lệ (`min(0.1, N * 0.01)`); thêm quy tắc fallback ở Bước 1, ca biên trước/sau tiền xử lý ở Mức 2, điều kiện phi số học ở Mức 4, `@pytest.mark.parametrize` và đủ 3 lệnh `pytest`, `ruff check`, `mypy` |
| **Vòng 3 (Bạn thân dùng thử độc lập bản `v1.1` ngày `28/12/2026` -> hợp nhất cùng `v1.2` thành `v1.3`)**: Xác nhận độc lập 4 điểm trùng với Vòng 2 (bỏ cứng `tmp_path`, chú thích `mypy`, điều kiện phi số học, fallback/biên tiền xử lý/`parametrize`) và phát hiện thêm **4 điểm mới**: (1) Bước 1 thiếu đọc hằng số/regex cấp module (`_CONTROL_CHARS_RE`); (2) thiếu tóm tắt tự chứa quy ước (AAA, `tests/test_<module>.py`); (3) thiếu `cast(Any, ...)`; (4) chưa tách bug off-by-one với rủi ro thiết kế | Hợp nhất toàn bộ 4 điểm mới trên nền `v1.2` thành **`v1.3`**: bổ sung đọc hằng số/regex cấp module trong cùng tệp (`app/ingestion/security_scan.py:L14`) ở Bước 1; thêm tóm tắt tự chứa quy ước ngay đầu tệp & Bước 4; hỗ trợ `cast(Any, ...)` song song `# type: ignore[arg-type]`; tách rõ 2 nhãn `[PHÁT HIỆN BUG TRONG APP]` và `[LƯU Ý RỦI RO THIẾT KẾ]` ở Bước 5 |

- **Checklist tự chấm Bắt buộc 2 (Trang 7)**:
  - `[x]` Đã làm đúng yêu cầu của đề bài (đã nhờ người bạn thân dùng thử trực tiếp, ghi đủ 3 phản hồi: chỗ khó hiểu, chỗ thiếu, chỗ tốt, kèm 2 vòng kiểm thử bổ trợ và hoàn thiện skill lên `v1.3`).
  - `[x]` Có minh chứng hoặc nguồn kiểm chứng đi kèm (`app/ingestion/security_scan.py:L14`, `L54-L126`, `app/core/exceptions.py:L40-L44`, `tests/test_phase4_ingestion.py`, đối chiếu trực tiếp với `reports/week_03/quy_uoc_du_an_1_trang.md`).
  - `[x]` Không chứa token, dữ liệu khách hàng hay thông tin cá nhân.

---

### 3.3. Mở rộng (tùy chọn) — File quy ước 1 trang
- **Tệp 1 trang gốc nộp kèm**: `reports/week_03/quy_uoc_du_an_1_trang.md` (toàn văn đã được tích hợp đầy đủ ngay dưới đây để tiện chấm trên duy nhất 1 tệp Word).
- **Nội dung đầy đủ 3 trụ cột trong file quy ước 1 trang (đối chiếu trực tiếp `pyproject.toml:L5-L80`, `.gitignore:L13-L23`, `.env.example`, `git log`)**:
  1. **Tên gọi (Naming)**:
     - Nhánh Git: `<loai>/<ma-ticket-hoac-scope>-<mo-ta-ngan>` (chữ thường, gạch ngang `-`, không dấu, `<= 60` ký tự; `<loai>` gồm `feat`, `fix`, `docs`, `test`, `refactor`, `chore`; nhánh chính đang dùng: `main`).
     - Commit message: Conventional Commits `<loai>(<scope>): <mô tả ngắn gọn>` (ví dụ thật: `fix(observability): align Prometheus metrics with Grafana dashboard and add contract test`).
     - Tệp & thư mục Python: `snake_case`; test đặt tại `tests/test_<module>.py`, hàm `test_<doi_tuong>_<dieu_kien>_<ket_qua>`; biến môi trường `UPPER_SNAKE_CASE` (`MAX_FILE_SIZE_BYTES`, `DEFAULT_CHUNK_SIZE`, `DATABASE_URL`, `AUTH_ENABLED`, `AI_PROVIDER`, `EMBEDDING_DIMENSION`); tên Skill `kebab-case`.
  2. **Định dạng (Formatting & Structure)**:
     - Python `>= 3.11`, độ dài dòng tối đa `120` ký tự (`[tool.ruff]` `line-length = 120`, `[tool.ruff.lint]` `select = ["E", "F", "W", "I", "B", "S"]`), kiểm tra kiểu tĩnh bằng `mypy`, bắt buộc type hints cho hàm mới.
     - Skill chuẩn gồm đủ 4 phần: `name` + `description` (có khi dùng & KHÔNG dùng), `Các bước`, `Ví dụ` gắn mã nguồn thật, `Giới hạn`.
     - Báo cáo soạn trên 1 tệp gốc `.md` trước rồi xuất `.docx` để đồng bộ 100%; mọi dẫn chứng ghi đúng `đường_dẫn:Lstart-Lend`.
  3. **Điều cần tránh (Anti-Patterns & Security Boundaries)**:
     - Không ghi `GEMINI_API_KEY`, `JWT_SECRET_KEY`, `DATABASE_URL` có mật khẩu, token hay dữ liệu khách hàng thật vào code, skill, memory hay báo cáo (`.env` bị chặn bởi `.gitignore:L13-L16`, chỉ chia sẻ `.env.example`).
     - Không nhồi nhét toàn bộ log hoặc cả kho mã vào context; chỉ nạp phần liên quan và mở hội thoại mới khi đổi việc.
     - Không kết luận vượt quá bằng chứng (không gọi test `200` với ngưỡng `50` là `N+1`; không viết *"tự kiểm chứng chéo 0 lỗi"* mâu thuẫn với bảng lỗi đã sửa).
     - Không đẩy rác học thuật (`reports/`, `HungNV279_Nop_Tuan2/`, `Tuan1_BaiTap*`, `*.zip` bị chặn bởi `.gitignore:L18-L23`) lên nhánh `main`; không tự chạy lệnh Git phá hủy hoặc sửa `app/` khi skill chỉ có nhiệm vụ phân tích/tạo test.
- **Checklist tự chấm Mở rộng (Trang 7)**:
  - `[x]` Đã làm đúng yêu cầu (gọn trong 1 trang, đủ 3 mục: tên gọi, định dạng, điều cần tránh).
  - `[x]` Có minh chứng đối chiếu trực tiếp từ `pyproject.toml:L5-L80`, `.gitignore:L13-L23`, `.env.example`, `git log`.
  - `[x]` Không chứa token, dữ liệu khách hàng hay thông tin cá nhân.

---

## PHẦN 4 — TỰ KIỂM TRA CUỐI TUẦN (5 CÂU HỎI — TRANG 8)

### Câu 1: Điều gì chiếm chỗ trong context window?
- **Đáp án đúng**: **B. Chỉ dẫn, tài liệu đính kèm, lịch sử hội thoại, câu hỏi và cả câu trả lời.**
- **Giải thích (căn cứ Trang 2–3)**: Context window chứa *mọi thứ mô hình nhìn thấy trong một lượt* (biểu đồ Trang 3 thể hiện rõ cả 5 thành phần: Chỉ dẫn + Log/Tài liệu + Lịch sử dài + Câu hỏi + Câu trả lời đều chiếm tỷ lệ trong cùng một thanh context).

### Câu 2: Khi nào nên đổi từ prompt sang skill?
- **Đáp án đúng**: Khi một công việc **lặp lại nhiều lần theo quy trình cố định** (quy tắc ngón tay cái ở Trang 3: **việc nào đã làm đến lần thứ ba bằng prompt thì nên đóng gói thành skill**), cần kết quả nhất quán, dễ chia sẻ cho cả nhóm dùng chung và quản lý phiên bản.

### Câu 3: Phần nào quyết định skill có được kích hoạt đúng lúc?
- **Đáp án đúng**: **B. Mô tả (khi nào dùng và không dùng).**
- **Giải thích (căn cứ Trang 4–5)**: AI dựa vào trường `description` để quyết định có nạp skill vào ngữ cảnh hay không. Mô tả tốt bắt buộc phải nêu rõ cả **tình huống NÊN dùng** và **tình huống KHÔNG dùng** để tránh kích hoạt nhầm.

### Câu 4: Vì sao nên ghi memory dạng văn bản đọc được?
- **Đáp án đúng**: Vì **văn bản là nguồn gốc** (Trang 4):
  1. Cả người và AI đều đọc, kiểm chứng, rà soát và sửa được trực tiếp (không bị "hộp đen").
  2. Chỉ mục tìm kiếm chỉ là lớp phụ trợ giúp tìm nhanh và luôn có thể dựng lại bất cứ lúc nào từ tệp văn bản gốc.
  3. Dễ kiểm tra để chắc chắn chỉ ghi điều đã kiểm chứng và không vô tình lưu bí mật (token, mật khẩu, dữ liệu cá nhân).

### Câu 5: Việc "điều tra nguyên nhân một lỗi chưa rõ" nên dùng skill hay agent?
- **Đáp án đúng**: **B. Agent.**
- **Giải thích (căn cứ sơ đồ Trang 5)**: Điều tra lỗi chưa rõ nguyên nhân **không có các bước cố định biết trước**, mà phải *thử -> quan sát log/kết quả -> lập giả thuyết -> rồi mới quyết bước tiếp theo*. Do đó phải dùng **Agent**, không dùng Skill (vốn chỉ dành cho quy trình cố định lặp lại).

---

## PHẦN 5 — TÓM TẮT & SỔ GHI CHÚ (TRANG 9)

### 5.1. Điều thấy hay trong Tuần 3
1. **Nguyên tắc "Một file quy ước chung" của dự án 9PP (Trang 5)**: Khi tách quy ước chung ra `quy_uoc_du_an_1_trang.md`, mỗi skill chỉ cần trỏ về file chung — vừa tiết kiệm context, vừa không bị lệch quy ước giữa nhiều skill khi dự án thay đổi.
2. **Sức mạnh của mệnh đề "KHÔNG dùng khi..." trong `description`**: Ở Ca thử 3, chỉ nhờ 1 câu loại trừ rõ ràng trong `description`, AI lập tức từ chối kích hoạt skill và đề xuất đúng công cụ (Agent) thay vì cố ép làm sai phạm vi.
3. **Vòng lặp thực tế `v1.0 -> v1.1 -> v1.2 -> v1.3`**: Qua 3 vòng dùng thử (tách ngữ cảnh, Gemini web và người bạn thân dùng thử trực tiếp ngày `28/12/2026`), mình phát hiện ra nhiều điểm tinh tế mà người viết ban đầu dễ bỏ sót như đọc hằng số/regex cấp module (`_CONTROL_CHARS_RE` ở `app/ingestion/security_scan.py:L14`), tóm tắt quy ước tự chứa, và tách bạch bug off-by-one với rủi ro thiết kế lệch byte/ký tự.

### 5.2. Câu hỏi muốn hỏi mentor
1. Trong dự án nhóm nhiều thành viên, nên đặt thư mục `skills/` ở cấp gốc kho mã (ví dụ `.agents/skills/` commit lên `main`) để cả đội dùng chung hay tách thành kho nội bộ riêng để phân tầng "skill dùng chung nhiều dự án" và "skill riêng của dự án"?
2. Khi một skill (như `kiem-chung-test-bien-pytest`) cần đối chiếu thêm tệp định nghĩa exception (`app/core/exceptions.py`), làm sao đặt giới hạn số dòng/số tệp tối đa hợp lý để vừa giữ nguyên tắc "tiết kiệm context", vừa không bị thiếu bằng chứng `status_code`/`error_code`?

### 5.3. Những chỗ còn chưa chắc (cần tiếp tục kiểm nghiệm ở Tuần 4)
1. Cách thiết kế bộ đánh giá tự động tỷ lệ kích hoạt đúng (trigger accuracy) khi dự án có cùng lúc 10–15 skill có phạm vi gần giống nhau (ví dụ skill viết unit test biên vs skill viết test tích hợp API).
2. Cách gắn cơ chế "bằng chứng thay lời cam kết" (chủ đề Tuần 4) vào pipeline CI để tự động phát hiện trường hợp tài liệu/báo cáo ghi sai số dòng so với mã nguồn hiện tại.

---

## PHẦN 6 — SUY NGẪM: CHỖ AI SAI HOẶC THIẾU, CÁCH XỬ LÝ & BÀI HỌC ÁP DỤNG

### 6.1. Hai chỗ AI thực sự sai khi áp dụng Skill trên mã nguồn dự án (có bằng chứng đối chiếu)

| STT | Chỗ AI sai hoặc thiếu thực tế | Bằng chứng đối chiếu trực tiếp trên mã nguồn `trustworthy-enterprise-rag` | Giải thích vì sao sai |
| :--- | :--- | :--- | :--- |
| **1** | **Ở Ca thử 1 & Ca thử 2, AI đếm lệch 1–3 dòng mã nguồn (4 cụm)** khi trích dẫn: (1) `app/ingestion/loader.py:L90-L119` (`L115`), (2) `app/core/exceptions.py:L48-L52`, (3) `tests/test_loader.py:L97-L103`, và (4) `app/core/exceptions.py:L55-L59` (ở Ca thử 2). | Mở trực tiếp các tệp nguồn và in số dòng thực tế: (1) `_validate_file_for_load` ở `app/ingestion/loader.py:L94-L122` (`size_bytes > max_file_size_bytes` ở `L118`), (2) `PayloadTooLargeError` ở `app/core/exceptions.py:L47-L51`, (3) test cũ ở `tests/test_loader.py:L96-L102`, (4) `InvalidChunkConfigError` ở `app/core/exceptions.py:L54-L58`. | Khi AI chỉ đọc một đoạn ngắn trong tệp dài (`469` dòng) hoặc tệp ngoại lệ mà không đối chiếu lại chỉ số dòng từng câu lệnh, AI dễ cộng nhầm offset 1–3 dòng; nếu chép thẳng vào báo cáo sẽ bị lệch bằng chứng. |
| **2** | **Ở lượt dùng thử bản `v1.0` trên `app/ingestion/security_scan.py` (2 cụm)**: (5) ghi `sanitize_filename` ở `L53-L63` (`L61`) và (6) ghi `max_ratio = 100.0` ở `L106`. | Mở trực tiếp `app/ingestion/security_scan.py`: (5) `sanitize_filename` ở `L54-L64` (`len(safe_name) > 255` ở `L62`), (6) hằng số `DEFAULT_MAX_ZIP_COMPRESSION_RATIO = 100.0` khai báo tại `L49` và gán làm giá trị mặc định cho tham số `max_ratio` tại `L73`. | AI gộp nhầm giá trị hằng số toàn cục (`L49`) vào vị trí sử dụng trong thân hàm và đếm lệch 1 dòng trống ở đầu hàm. |

### 6.2. Cách xử lý cụ thể đã thực hiện
1. **Đối chiếu lại từng dòng mã nguồn**: Viết lệnh Python đọc trực tiếp các tệp `app/ingestion/loader.py`, `app/ingestion/chunker.py`, `app/ingestion/security_scan.py`, `app/core/exceptions.py`, `tests/test_loader.py`, `tests/test_chunker.py` để sửa triệt để toàn bộ **6 cụm số dòng bị lệch (đánh số (1)–(6) ở Bảng 6.1)** trong cả hồ sơ lẫn `reports/week_03/skills/kiem-chung-test-bien-pytest.md` (xác nhận 100% trích dẫn `file:line` đều hợp lệ, xem Hình 2).
2. **Xác minh bằng máy tính chạy được của Skill**: Lưu nguyên bộ 22 ca test biên từ Ca 1 & Ca 2 vào `reports/week_03/evidence/test_boundary_verification_cases.py` và chạy trực tiếp `python -m pytest reports/week_03/evidence/test_boundary_verification_cases.py -v` → kết quả thật **`22 passed in 6.85s`** (Hình 1).
3. **Hoàn thiện Skill qua 3 vòng (`v1.0` -> `v1.1` -> `v1.2` -> `v1.3`)**: Bổ sung mục `Ví dụ`, tóm tắt quy ước tự chứa (AAA, `tests/test_<module>.py`), đọc hằng số/regex cấp module (`app/ingestion/security_scan.py:L14`), `± ε` tỷ lệ cho `float`, quy tắc fallback, biên trước/sau tiền xử lý, `cast(Any, ...)`/`# type: ignore[arg-type]`, đủ 3 lệnh `pytest`/`ruff check`/`mypy` và phân tách `[PHÁT HIỆN BUG TRONG APP]` vs `[LƯU Ý RỦI RO THIẾT KẾ]`.

### 6.3. Bài học áp dụng cụ thể cho dự án `trustworthy-enterprise-rag` và Tuần 4
1. **Không bao giờ tin số dòng do AI đọc từ cửa sổ con**: Khi sang **Tuần 4 (Review kết quả AI sinh & Bằng chứng thay lời cam kết)** và kiểm tra các module dài hơn như `app/rag/evidence_first.py` hay `app/api/routes.py`, luôn đối chiếu trực tiếp số dòng và ghi đường dẫn đầy đủ từ gốc repo trước khi chốt tài liệu.
2. **Giữ một nguồn sự thật duy nhất giữa mã nguồn, `README.md` và báo cáo**: Mỗi khi cập nhật số liệu dự án (như số lượng test `336 passed` hoặc `15 Alembic migrations`), cập nhật đồng thời trên `README.md` và báo cáo để không bị lệch giữa các tệp.
3. **Tuân thủ chặt ranh giới của Skill**: Phân tách rõ việc phân tích/sinh test biên (`evidence/`) với việc chỉnh sửa mã nguồn `app/` để tránh thay đổi ngoài phạm vi khi chưa có yêu cầu riêng.

---

## PHẦN 7 — KIỂM CHỨNG CHÉO CUỐI CÙNG & LỆNH TÁI LẬP

Trong quá trình hoàn thiện hồ sơ, mình đã thực hiện 2 vòng rà soát:
1. **Vòng 1 — Cải tiến Skill qua 3 lượt dùng thử (`v1.0` -> `v1.1` -> `v1.2` -> `v1.3`)**: Tiếp thu phản hồi từ 2 lượt kiểm thử bổ trợ và lượt người bạn thân dùng thử trực tiếp ngày `28/12/2026` (`app/ingestion/security_scan.py:L54-L64`), hoàn thiện đầy đủ quy tắc đọc hằng số cấp module, tóm tắt quy ước tự chứa, fallback, biên trước/sau tiền xử lý, `± ε` cho `float`, `@pytest.mark.parametrize`, `cast(Any, ...)`, bộ lệnh `pytest`/`ruff check`/`mypy` và phân tách nhãn rủi ro thiết kế.
2. **Vòng 2 — Đối chiếu mã nguồn & chạy kiểm chứng bằng máy**: Sửa sạch đủ 6 cụm số dòng bị lệch `(1)–(6)` ở Bảng 6.1, chuẩn hóa đường dẫn đầy đủ từ gốc repo cho toàn bộ các trích dẫn `file:line`, chạy xác minh `reports/week_03/evidence/test_boundary_verification_cases.py` đạt **`22 passed in 6.85s`** và xác nhận toàn bộ tệp nộp không chứa token, API key, mật khẩu hay dữ liệu cá nhân thật.

### Thông tin đối chiếu, Trích đoạn Log Terminal thật & Lệnh tái lập kiểm chứng
- **Commit đối chiếu trên `origin/main`**: `8cf11f8` (nhánh `main`, đã đồng bộ `README.md` lên GitHub).
- **Lệnh tự chạy kiểm chứng**:
  - Tái lập 22 ca test biên của Skill: `python -m pytest reports/week_03/evidence/test_boundary_verification_cases.py -v` (kết quả: `22 passed in 6.85s`).
  - Xác nhận toàn bộ bộ kiểm thử của dự án giữ nguyên ổn định: `python -m pytest -q` (kết quả: `336 passed, 1 warning in 43.37s`).
- **Trích đoạn log terminal thực tế (chụp nguyên văn từ máy local trên commit `8cf11f8`)**:

```text
$ git branch -a
* main
  week-02-submission
  remotes/origin/HEAD -> origin/main
  remotes/origin/main
  remotes/origin/week-02-submission

$ git log -n 5 --oneline
8cf11f8 docs(readme): fix case-sensitive GitHub links and sync portal, schema, and local report notes
bc263bd docs(readme): sync actual test count (336 passed), 15 migrations, and week 3 report link
714442b fix(observability): align Prometheus metrics with Grafana dashboard and add contract test
c58ea19 docs(dossier): add C4 blueprint, 10 ADRs, STRIDE/OWASP threat model, ISO 42001 SoA/PDPL-APPI kit, benchmark dossier, DR runbook, and Makefile
2676b60 feat(finops): add CFO full-loaded TCO-ROI & sensitivity calculator and report

$ python -m pytest reports/week_03/evidence/test_boundary_verification_cases.py -v
======================== 22 passed in 6.85s ========================

$ python -m pytest -q
336 passed, 1 warning in 43.37s

$ python -m ruff check reports/week_03/evidence/test_boundary_verification_cases.py
All checks passed!

$ python -m mypy --follow-imports=silent reports/week_03/evidence/test_boundary_verification_cases.py
Success: no issues found in 1 source file
```
- **Phạm vi thực hiện minh bạch**:
  - Toàn bộ 22 ca test biên được lưu tách riêng tại `reports/week_03/evidence/test_boundary_verification_cases.py`, không sửa trực tiếp vào `app/` hay `tests/` theo đúng mục `Giới hạn` của skill.
  - Phần dùng thử ở Bắt buộc 2 gồm phản hồi trực tiếp từ người bạn thân ngày `28/12/2026` dùng thử độc lập bản `v1.1` trên `app/ingestion/security_scan.py:L54-L64` (song song với Vòng 2 trên Gemini web và kế thừa Vòng 1 tách ngữ cảnh, hợp nhất thành `v1.3`) đã được ghi đầy đủ tại Mục 3.2.
  - Ba ca thử ở Phần 2 (Bước 5) được thực thi trên bản `v1.0` (đạt 3/3 kích hoạt, 22/22 test biên PASS); các bản cải tiến sau đó (`v1.1 -> v1.3`) giữ nguyên toàn bộ đối tượng áp dụng và 3 điều kiện loại trừ tại `description` (`L3`), nên kết quả kích hoạt 3/3 không thay đổi.
  - Hai công cụ `ruff 0.17.8` và `mypy 2.5.0` (nhóm `dev` tại `pyproject.toml:L43-L49`) đã được cài và chạy kiểm chứng thật trực tiếp trên `reports/week_03/evidence/test_boundary_verification_cases.py`: cả `ruff check` (`All checks passed!`) lẫn `mypy --follow-imports=silent` (`Success: no issues found in 1 source file`) đều đạt `0` lỗi trên tệp test (lưu ý: nếu chạy `mypy` không kèm `--follow-imports=silent` sẽ quét lan sang 4 lỗi kiểu sẵn có trong `app/ingestion/chunker.py` & `app/ingestion/ocr.py` nằm ngoài phạm vi Tuần 3; chạy lại `pytest` sau chỉnh đạt `22 passed in 1.56s`, mốc chụp Hình 1 giữ nguyên `22 passed in 6.85s`).

Sau khi hoàn tất cả 2 vòng rà soát trên, bản nộp cuối cùng đã khớp chính xác từng số dòng với mã nguồn tại commit `8cf11f8` và đồng bộ giữa `reports/week_03/Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_3.md`, `reports/week_03/Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_3.docx` và `reports/week_03/README.md` (riêng tệp `README.md` ở gốc repo đã được đồng bộ số liệu `336 passed`, `15 Alembic migrations`, chuẩn hóa liên kết GitHub và thông tin Tuần 3 tại commit `8cf11f8` trên GitHub).

---

## PHẦN 8 — BẰNG CHỨNG HÌNH ẢNH CHẠY MÁY & ĐỐI CHIẾU MÃ NGUỒN THẬT

![Hình 1 — Kết quả chạy máy thật pytest (22 passed) cho 22 ca test biên sinh từ Skill](evidence/ev_w3_01_pytest_22_passed.png)

![Hình 2 — Trích xuất đối chiếu trực tiếp số dòng mã nguồn thật trong repo](evidence/ev_w3_02_source_lines_audit.png)

![Hình 3 — Tổng hợp 3 ca thử kích hoạt Skill, nâng cấp v1.3 và kiểm chứng đồng bộ](evidence/ev_w3_03_three_cases_and_sync_check.png)
