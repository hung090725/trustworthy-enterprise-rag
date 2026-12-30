# HỒ SƠ THỰC HÀNH VÀ BÀI TẬP TUẦN 4 — KIỂM SOÁT & PHÂN RÃ QUY TRÌNH

- **Học viên**: Nguyễn Văn Hưng
- **Ngày hoàn thành**: 30/12/2026
- **Dự án thực hành**: `trustworthy-enterprise-rag` (Track: Backend / AI Engineering)
- **Nhánh & commit đối chiếu**: Nhánh `main` giữ nguyên mã nguồn gốc (`8cf11f8`, cập nhật `README.md` tại `bb6f67b`); phần thay đổi hàng loạt Mức 1 được làm tách riêng trên nhánh `refactor/ingestion-sort-stdlib-imports` (commit `b513a6a`, đặt tên theo quy ước Skill Tuần 3 `reports/week_03/skills/chuan-hoa-ten-nhanh-rag.md`).

---

## PHẦN 1 — TÓM TẮT NGẮN KIẾN THỨC TRỌNG TÂM TUẦN 4

Tuần 4 xoay quanh 4 nguyên tắc chính để dùng AI an toàn hơn trước khi bước sang phần Agent ở Tháng 2:

1. **Review kết quả AI làm theo 4 bước (Trang 3)**: Đọc từng dòng `diff` thay vì chỉ đọc phần AI tóm tắt; chạy kiểm tra tự động sau mỗi bước; thấy chỗ khó hiểu thì hỏi lại AI lý do (không hiểu thì không nhận); và loại bỏ ngay những phần AI tự ý sửa thêm ngoài yêu cầu.
2. **Bằng chứng thay cho lời cam kết (Trang 4)**: Những câu như *"AI nói không đổi logic"* hay *"trông có vẻ đúng"* không đủ để duyệt. Muốn khẳng định không làm hỏng gì thì phải có công cụ so sánh trước–sau, log chạy test/build qua, diff sạch đúng phạm vi và số liệu đối chiếu cụ thể.
3. **Thay đổi hàng loạt theo mức an toàn & bài học 9PP (Trang 5, 8, 10)**: Làm từ mức an toàn nhất rồi mới tính tiếp — **Mức 1 (Định dạng)** chỉ đổi trình bày/thứ tự `import`, chứng minh được bằng so sánh tự động; **Mức 2 (Diễn đạt lại)** đổi cấu trúc tương đương nên phải test từng chỗ; **Mức 3 (Logic)** đổi hành vi nên không chạy hàng loạt mà phải chờ người duyệt kèm test mới. Áp dụng theo case study 9PP: tách nhánh làm việc riêng, dùng công cụ so sánh trước–sau và đóng gọn từng MR nhỏ cho dễ hoàn tác.
4. **Phân rã quy trình thành lưu đồ (Trang 6–7)**: Muốn sau này giao việc cho máy hoặc Agent thì trước hết phải viết rõ được 4 phần **Input – Điều kiện – Hành động – Output**, mỗi điều kiện `IF` đều có đủ nhánh `ELSE` và đánh dấu rõ chỗ nào phải dừng hỏi **`[NGƯỜI DUYỆT]`**.

---

## PHẦN 2 — THỰC HÀNH & BẮT BUỘC 1: THAY ĐỔI HÀNG LOẠT MỨC 1, DIFF ĐÃ REVIEW VÀ BẰNG CHỨNG TRƯỚC–SAU

### 2.1. Chọn bài toán và làm trên nhánh riêng

Mình chọn phân hệ `app/ingestion/` (gồm 11 tệp `.py`) để thực hành một đợt sửa hàng loạt nhỏ ở **Mức 1 (Định dạng)**: sắp xếp lại thứ tự các lệnh `import` thư viện chuẩn (`stdlib`) ở đầu tệp theo chuẩn PEP 8 / quy tắc `I001` đã cấu hình trong `pyproject.toml:L72-L73` (đặt toàn bộ `import ...` xếp A–Z lên trước `from ... import ...` xếp A–Z, giữ nguyên thứ tự các nhóm `future → stdlib → third-party → app.*`).

- Khảo sát trên nhánh `main` (`8cf11f8`): trong 11 tệp của `app/ingestion/` có **6 tệp chưa đúng thứ tự `I001`** (`incremental.py`, `loader.py`, `object_storage.py`, `ocr.py`, `security_scan.py`, `state_machine.py`), 5 tệp còn lại ở đầu tệp đã đúng thứ tự (`__init__.py`, `chunker.py`, `cleaner.py`, `pipeline.py`, `worker.py`).
- Mình tách ra nhánh riêng `refactor/ingestion-sort-stdlib-imports` để không chạm vào `main`. Khi nhờ một phiên AI riêng đề xuất cách sửa, AI tìm đúng 6 tệp trên nhưng lại **gợi ý gộp thêm 2 chỗ ngoài phạm vi** và chỉ giải thích bằng lời rằng *"stdlib độc lập nên không đổi hành vi"*. Mình đã review lại từng tệp, loại bỏ hết phần ngoài phạm vi, chỉ commit đúng 6 tệp Mức 1 tại `b513a6a` và tự chạy các công cụ kiểm tra trước–sau.

### 2.2. Kết quả Review Diff từng tệp

#### A. Sáu tệp đã duyệt (commit `8cf11f8..b513a6a`)

| Tệp trong `app/ingestion/` | Thay đổi thực tế (chỉ Mức 1 `I001`) | Dòng `+ / -` & Kích thước TRƯỚC → SAU | Đổi logic hay sửa lan? | Kết luận |
| :--- | :--- | :--- | :---: | :---: |
| `app/ingestion/incremental.py` | Đưa `import hashlib/json/threading` lên trước 3 dòng `from ...` (`L12-L17`) | `+3 / -3` · `183` dòng (`6,548B`) không đổi | Không (`3` class, `8` hàm khớp AST) | Duyệt |
| `app/ingestion/loader.py` | Đưa `import csv`, `import io` lên trước 5 dòng `from ...` (`L3-L9`); giữ 3 lệnh `import` nằm trong hàm | `+2 / -2` · `469` dòng (`19,366B`) không đổi | Không (`12` class, `18` hàm khớp AST) | Duyệt |
| `app/ingestion/object_storage.py` | Đưa `import hashlib`, `import hmac` lên trước `from datetime` (`L9-L14`) | `+1 / -1` · `195` dòng (`7,936B`) không đổi | Không (`4` class, `20` hàm khớp AST) | Duyệt |
| `app/ingestion/ocr.py` | Đưa `import json/re/unicodedata` lên trước `from dataclasses/typing` (`L13-L17`) | `+2 / -2` · `353` dòng (`14,576B`) không đổi | Không (`2` class, `7` hàm khớp AST) | Duyệt |
| `app/ingestion/security_scan.py` | Đưa `from pathlib import Path` xuống cuối nhóm `stdlib` (`L5-L10`) | `+1 / -1` · `257` dòng (`11,217B`) không đổi | Không (`7` hàm khớp AST) | Duyệt |
| `app/ingestion/state_machine.py` | Đưa `import json/threading/uuid` lên trước 5 dòng `from ...` (`L3-L10`); giữ 3 lệnh `import` nằm trong hàm | `+3 / -3` · `339` dòng (`12,843B`) không đổi | Không (`7` class, `17` hàm khớp AST) | Duyệt |
| **Tổng cộng (6/11 tệp)** | **Thuần đảo thứ tự `import` thư viện chuẩn** | **`+12 / -12` · `1,796` dòng / `72,486B` (`Δ = 0`)** | **0 tệp ngoài phạm vi** | **6/6 Duyệt** |

#### B. Các chỗ AI gợi ý thêm hoặc thuộc Mức 2 / Mức 3 đã loại ra khỏi đợt này

| Vị trí trong mã nguồn | Nội dung | Lý do loại / tách riêng |
| :--- | :--- | :--- |
| `app/ingestion/chunker.py:L141-L142` | `import hashlib`, `import re` đặt giữa tệp (`E402`) | Thuộc quy tắc khác (`E402`), nếu dời lên đầu tệp sẽ làm lệch `+2` dòng toàn bộ nửa đầu `chunker.py` (`validate_chunk_config` `L19-L28`, `chunk_text` `L68`), không nên gộp vào đợt `I001`. |
| `app/ingestion/security_scan.py:L16-L17` | Canh lề khoảng trắng trước comment `# Windows PE/EXE/DLL`, `# Linux ELF` | Không nằm trong khối `import` và không phải lỗi lint; AI tự ý đề xuất sửa thêm nên bỏ. |
| `app/ingestion/chunker.py:L379` & `app/ingestion/ocr.py:L227` | Gọi `zip(...)` chưa có `strict=` (`B905`) | Thuộc Mức 2/3 vì thêm `strict=True` có thể đổi hành vi khi chạy thực tế; chỉ ghi nhận để tách MR riêng có test. |
| `app/ingestion/loader.py:L296-L297` | `except Exception: pass` (`S110`) | Thuộc Mức 3 (thay đổi hành vi xử lý lỗi); chỉ báo cáo để người duyệt quyết định. |

Khi mình hỏi lại AI lý do giữ nguyên 6 lệnh `import` nằm trong hàm của 6 tệp mục tiêu (`app/ingestion/loader.py:L202, L287, L319` và `app/ingestion/state_machine.py:L244, L251, L262`), AI giải thích khá hợp lý: giữ trong hàm để không nạp sớm thư viện `google.genai` (`app/ingestion/ocr.py:L19-L20`) và tránh ảnh hưởng các bài test dùng `monkeypatch`.

### 2.3. Bằng chứng không làm hỏng gì — Đối chiếu Số TRƯỚC vs Số SAU

Mình chạy kiểm chứng đầy đủ cả 4 nhóm công cụ thật trên máy (`ruff 0.17.8`, `mypy 2.5.0`, script so sánh cấu trúc AST/Token/`py_compile` `reports/week_04/evidence/verify_m1_ast_equivalence.py`, và 3 tầng `pytest` + kiểm tra hồi quy) giữa mốc TRƯỚC (`8cf11f8`) và mốc SAU (`b513a6a`):

| Hạng mục kiểm tra | Số TRƯỚC (`main` @ `8cf11f8`) | Số SAU (`refactor/ingestion-sort-stdlib-imports` @ `b513a6a`) | Nhận xét |
| :--- | :--- | :--- | :--- |
| Số tệp quét / tệp sửa trong `app/ingestion/` | `11` tệp / `0` tệp sửa | `11` tệp / đúng `6` tệp sửa (`0` tệp ngoài phạm vi) | Đúng phạm vi |
| Tổng số dòng & dung lượng 6 tệp sửa | `1,796` dòng / `72,486` bytes | `1,796` dòng / `72,486` bytes (`+12 / -12`) | Không lệch dòng nào |
| Lint `ruff 0.17.8` quy tắc `I001` (`--select I001 app/ingestion/`) | `Found 6 errors.` (`6/11` tệp) | `All checks passed!` (`0/11` tệp) | Sửa sạch `I001` |
| Lint `ruff 0.17.8` trọn bộ luật (`app/ingestion/`, `pyproject.toml:L72-L73`) | `Found 11 errors.` (`6 I001`, `2 E402`, `2 B905`, `1 S110`) | `Found 5 errors.` (`0 I001`; chỉ giữ lại đúng `5` mục Mức 2/3 tách riêng) | Giảm đúng `6` lỗi Mức 1 |
| Kiểm tra kiểu tĩnh `mypy 2.5.0` (`app/ingestion/`) | `17` lỗi có sẵn trong `6` tệp | `17` lỗi có sẵn trong `6` tệp (`Δ = 0` lỗi mới) | Không phát sinh lỗi kiểu |
| So sánh cấu trúc code (`AST` của `28` class, `77` hàm & chuỗi `Token` thân code) | `6/6` mã băm gốc | `6/6` mã băm trùng `100%`, không mất hay đổi tên `import` nào | Không đổi logic |
| Biên dịch thử (`python -m py_compile`) | `11/11` tệp không lỗi | `11/11` tệp không lỗi | Build sạch |
| Test riêng phân hệ ingestion (`tests/test_loader.py`, `tests/test_chunker.py`, `tests/test_cleaner.py`, `tests/test_phase4_ingestion.py`) | `57 passed in 5.97s` | `57 passed in 3.10s` | Đạt `100%` |
| Toàn bộ bộ test dự án (`python -m pytest -q`) | `336 passed, 1 warning in 20.94s` | `336 passed, 1 warning in 17.87s` | Đạt `100%` |
| 22 test biên từ Tuần 3 (`reports/week_03/evidence/test_boundary_verification_cases.py`) | `22 passed` (mốc Tuần 3: `6.85s` / chạy lại: `2.13s`) | `22 passed in 1.99s` (và `ruff` / `mypy --follow-imports=silent` 0 lỗi trên tệp test) | Đạt `100%` |
| Kiểm tra hồi quy dự án (`python scripts/verify_production_readiness.py`) | `ALL CHECKS PASSED` | `ALL CHECKS PASSED` (`mean_recall_at_k=1.0`, `mean_mrr=1.0`) | Đạt `100%` |

### 2.4. Nguyên văn Diff đã review (`reports/week_04/evidence/m1_ingestion_imports_reviewed.diff`)

```diff
diff --git a/app/ingestion/incremental.py b/app/ingestion/incremental.py
index f5c8ed9..b2c89d3 100644
--- a/app/ingestion/incremental.py
+++ b/app/ingestion/incremental.py
@@ -9,12 +9,12 @@ Implements:
 
 from __future__ import annotations
 
-from collections.abc import Sequence
-from dataclasses import asdict, dataclass
-from datetime import datetime, timezone
 import hashlib
 import json
 import threading
+from collections.abc import Sequence
+from dataclasses import asdict, dataclass
+from datetime import datetime, timezone
 
 
 def sha256_text(content: str) -> str:
diff --git a/app/ingestion/loader.py b/app/ingestion/loader.py
index fed3efe..1db2d99 100644
--- a/app/ingestion/loader.py
+++ b/app/ingestion/loader.py
@@ -1,11 +1,11 @@
 """Document loader module supporting TXT, MD, HTML, CSV, PDF, and DOCX with security scanning."""
 
+import csv
+import io
 from abc import ABC, abstractmethod
 from collections.abc import Callable
-import csv
 from dataclasses import dataclass
 from html.parser import HTMLParser
-import io
 from pathlib import Path
 
 from docx import Document as DocxFile
diff --git a/app/ingestion/object_storage.py b/app/ingestion/object_storage.py
index 130de0a..927f3e0 100644
--- a/app/ingestion/object_storage.py
+++ b/app/ingestion/object_storage.py
@@ -6,9 +6,9 @@ external ingestion workers share raw uploaded files without needing boto3.
 
 from __future__ import annotations
 
-from datetime import datetime, timezone
 import hashlib
 import hmac
+from datetime import datetime, timezone
 from pathlib import Path
 from typing import Protocol
 from urllib.parse import quote, urlparse
diff --git a/app/ingestion/ocr.py b/app/ingestion/ocr.py
index 3798ee9..012e338 100644
--- a/app/ingestion/ocr.py
+++ b/app/ingestion/ocr.py
@@ -10,11 +10,11 @@ Chandra $2M, MinerU $20M/mo, YomiToku OSS CC BY-NC-SA 4.0) by default for FPT So
 
 from __future__ import annotations
 
-from dataclasses import dataclass
 import json
 import re
-from typing import Any
 import unicodedata
+from dataclasses import dataclass
+from typing import Any
 
 from google import genai
 from google.genai import types
diff --git a/app/ingestion/security_scan.py b/app/ingestion/security_scan.py
index 8173d1b..ef976bc 100644
--- a/app/ingestion/security_scan.py
+++ b/app/ingestion/security_scan.py
@@ -3,11 +3,11 @@
 from __future__ import annotations
 
 import io
-from pathlib import Path
 import re
 import socket
 import struct
 import zipfile
+from pathlib import Path
 
 from app.core.exceptions import DocumentReadError, PayloadTooLargeError
 
diff --git a/app/ingestion/state_machine.py b/app/ingestion/state_machine.py
index 7962906..4d68f55 100644
--- a/app/ingestion/state_machine.py
+++ b/app/ingestion/state_machine.py
@@ -1,13 +1,13 @@
 """Ingestion Reliability State Machine, Idempotency, Retry/Dead-Letter, and In-Process Background Runner."""
 
+import json
+import threading
+import uuid
 from collections.abc import Callable
 from concurrent.futures import Future, ThreadPoolExecutor
 from dataclasses import dataclass, replace
 from datetime import datetime, timezone
 from enum import Enum
-import json
-import threading
-import uuid
 
 
 class IngestionState(str, Enum):
```

---

## PHẦN 3 — BẮT BUỘC 2: LƯU ĐỒ PHÂN RÃ QUY TRÌNH BẢN SẠCH

Mình chọn phân rã quy trình lặp đi lặp lại hằng ngày trong dự án: **Tiếp nhận, kiểm tra an toàn, duyệt rủi ro và nạp tài liệu mới vào kho tri thức (`POST /api/v1/ingestion/upload`)**. Bản văn bản độc lập nằm ở `reports/week_04/luu_do_phan_ra_quy_trinh_ban_sach.md` và sơ đồ hình nằm ở Hình 3 (`reports/week_04/evidence/ev_w4_03_flowchart_ingestion_hitl.png`).

### 3.1. Bốn thành phần Input – Điều kiện – Hành động – Output

| Thành phần | Mô tả cụ thể trên dự án `trustworthy-enterprise-rag` |
| :--- | :--- |
| **1. Input** | - **Nguồn lấy từ đâu**: Giao diện web (`app/static/`) hoặc ứng dụng nội bộ gọi API `POST /api/v1/ingestion/upload` kèm thông tin đăng nhập JWT (`app/api/routes.py:L220-L253`).<br>- **Định dạng**: `multipart/form-data` chứa tệp tài liệu (`TXT`, `MD`, `HTML`, `CSV`, `PDF`, `DOCX`, `XLSX`, ảnh) cùng mức bảo mật (`public`, `internal`, `confidential`, `restricted`), phòng ban, tham số cắt đoạn và cờ chạy nền/lưu CSDL. |
| **2. Điều kiện** | Trả lời đủ 3 tình huống chính với 2 nhánh `IF`/`ELSE`:<br>- **Nếu thiếu hoặc sai thông tin**: thiếu quyền, sai mức bảo mật/tham số cắt đoạn, sai định dạng, tệp rỗng hoặc vượt dung lượng cho phép (`B1–B2`) → chặn ngay và báo lỗi HTTP rõ ràng.<br>- **Nếu tài liệu bị trùng**: so mã băm `SHA-256` (`B5`), nếu trùng `100%` bản đang có thì trả bản ghi cũ, không xử lý lại.<br>- **Khi nào dừng và hỏi người**: gặp chữ ẩn nghi ngờ gài lệnh/bộ đọc trả phí (`B3`), tài liệu mức `restricted` hoặc chứa thông tin cá nhân nhạy cảm (`B4`), cập nhật nội dung phiên bản cũ (`B5`), hoặc kiểm tra chất lượng sau nạp bị tụt (`B6`) → dừng chờ **`[NGƯỜI DUYỆT]`**. |
| **3. Hành động** | 6 bước tuần tự `B1 → B6`, mỗi bước gắn trực tiếp với hàm kiểm tra được trong mã nguồn: `_enforce_ingestion_write_policy` (`app/api/routes.py:L49-L64`), `validate_chunk_config` (`app/ingestion/chunker.py:L19-L28`), `sanitize_filename` (`app/ingestion/security_scan.py:L54-L64`), `_read_upload_with_limit` (`app/api/routes.py:L114-L131`), `verify_file_signature` & `detect_hidden_text_prompt_injection` (`app/ingestion/security_scan.py:L146-L244`), `select_document_parser_tier` & `enforce_ospo_ocr_license` (`app/ingestion/ocr.py:L140-L201`), `mask_pii` (`app/core/pii.py:L80-L110`), `sha256_bytes` & `compute_incremental_chunk_diff` (`app/ingestion/incremental.py:L24-L66`), `compare_document_versions` (`app/rag/workflows.py:L29-L80`), `process_raw_text` (`app/ingestion/pipeline.py:L137-L181`), `run_regression_suite` (`app/evaluation/regression.py:L53-L132`). |
| **4. Output** | - **Đầu ra**: Phản hồi `IngestResponse` (tên tệp, số đoạn đã cắt, mã tài liệu hoặc mã tác vụ chạy nền), báo cáo kiểm tra hồi quy, hoặc mã lỗi HTTP (`400`/`403`/`413`/`415`/`422`/`503`) / bản chờ duyệt (`app/rag/workflows.py:L232-L250`).<br>- **Ai nhận**: Người tải tệp nhận kết quả API; bộ phận quản trị/QA nhận nhật ký và báo cáo chất lượng.<br>- **Ai duyệt**: Quản trị bảo mật (`B3`), Trưởng phòng / Quản trị viên (`B4`), Chủ sở hữu tài liệu / QA (`B5`, `B6`). |

### 3.2. Lưu đồ dạng văn bản bản sạch

```text
INPUT: Yêu cầu POST /api/v1/ingestion/upload (tệp tài liệu, người dùng/JWT, mức bảo mật,
       phòng ban, cấu hình cắt đoạn, cờ chạy nền background, cờ lưu CSDL persist_to_db)

B1. Kiểm tra quyền & tính hợp lệ đầu vào
    (app/api/routes.py:L49-L64, L255-L300; app/ingestion/chunker.py:L19-L28; app/ingestion/security_scan.py:L54-L64)
    - Kiểm tra mức bảo mật thuộc {public, internal, confidential, restricted} và quyền ghi của người dùng
    - Kiểm tra cấu hình cắt đoạn, làm sạch tên tệp và đối chiếu phần mở rộng cho phép
    IF thiếu quyền, sai tham số, tên tệp không hợp lệ hoặc sai định dạng:
        -> Dừng ngay, trả lỗi HTTP 400 / 403 / 415 / 422 kèm lý do cụ thể
    ELSE: sang B2

B2. Đọc tệp có giới hạn dung lượng & kiểm tra tệp rỗng (app/api/routes.py:L114-L131, L302-L304)
    - Đọc từng khối 64 KB qua _read_upload_with_limit để tránh đọc cả tệp quá lớn vào RAM
    IF dung lượng vượt MAX_FILE_SIZE_BYTES hoặc tệp rỗng (0 byte):
        -> Dừng đọc sớm, trả lỗi HTTP 413 (quá dung lượng) hoặc 400 (tệp rỗng)
    ELSE: sang B3

B3. Quét an toàn tệp & chọn bộ đọc phù hợp
    (app/ingestion/security_scan.py:L146-L244; app/ingestion/ocr.py:L140-L201; app/ingestion/pipeline.py:L46-L106)
    - Kiểm tra chữ ký tệp, chống tệp nén giả mạo, quét mã độc, quét chữ ẩn nghi gài lệnh
    - Chọn bộ đọc phù hợp với loại tệp và kiểm tra danh sách bộ đọc được phép dùng
    IF phát hiện mã độc, tệp giả định dạng hoặc bộ đọc nằm trong danh sách cấm:
        -> Chặn ngay (HTTP 400 / 403) và ghi nhật ký sự cố
    ELSE IF phát hiện chữ ẩn nghi ngờ gài lệnh hoặc cần dùng bộ đọc trả phí:
        -> Tạm dừng, gửi trích đoạn cảnh báo cho [NGƯỜI DUYỆT #1: Quản trị bảo mật]
           IF [NGƯỜI DUYỆT #1] từ chối: -> Hủy yêu cầu và lưu nhật ký
           ELSE ([NGƯỜI DUYỆT #1] xác nhận an toàn / cho phép): sang B4
    ELSE: sang B4

B4. Trích xuất chữ, làm sạch & quét thông tin nhạy cảm
    (app/core/pii.py:L80-L110; app/rag/workflows.py:L232-L250)
    - Trích văn bản từ tệp, làm sạch và quét thông tin nhạy cảm (CCCD, email, API key, số tài khoản)
    IF tài liệu ở mức "restricted" HOẶC phát hiện thông tin nhạy cảm chưa được che:
        -> Che thử phần nhạy cảm bằng mask_pii, tạo phiếu chờ duyệt -> [NGƯỜI DUYỆT #2: Trưởng phòng / Quản trị viên]
           IF [NGƯỜI DUYỆT #2] từ chối: -> Dừng nạp, không đưa vào kho tri thức
           ELSE ([NGƯỜI DUYỆT #2] đồng ý bản gốc hoặc bản đã che): sang B5
    ELSE: sang B5

B5. Kiểm tra trùng lặp, so sánh phiên bản & cắt đoạn
    (app/ingestion/incremental.py:L24-L66; app/rag/workflows.py:L29-L80; app/ingestion/pipeline.py:L137-L181)
    - Tính mã băm SHA-256 của tài liệu và so sánh với phiên bản đang có trong cùng tenant
    IF mã SHA-256 trùng hoàn toàn bản đang hoạt động:
        -> Không xử lý lại, trả về bản ghi cũ để tránh trùng dữ liệu
    ELSE IF là bản sửa đổi của tài liệu cũ:
        -> Chạy compare_document_versions lập bảng thay đổi -> [NGƯỜI DUYỆT #3: Chủ sở hữu tài liệu]
           IF [NGƯỜI DUYỆT #3] yêu cầu chỉnh sửa lại: -> Trả về người gửi kèm bảng khác biệt
           ELSE ([NGƯỜI DUYỆT #3] xác nhận cập nhật): chỉ cắt và nhúng lại phần thay đổi -> sang B6
    ELSE (tài liệu mới hoàn toàn):
        -> Cắt văn bản thành các đoạn theo cấu hình đã chọn -> sang B6

B6. Lưu trữ (chạy nền hoặc trực tiếp), ghi lịch sử & kiểm tra chất lượng sau nạp
    (app/api/routes.py:L306-L488; app/ingestion/state_machine.py:L63-L277;
     app/ingestion/incremental.py:L88-L180; app/evaluation/regression.py:L53-L132)
    IF background == True (chạy nền):
        -> Đẩy tác vụ kèm khóa chống chạy trùng vào hàng đợi, trả mã job_id
    ELSE IF persist_to_db == True (lưu trực tiếp vào CSDL):
        IF thiếu kết nối CSDL, lỗi tạo vector hoặc sai quyền tenant:
            -> Trả lỗi HTTP 400 / 403 / 503, không lưu dở dang
        ELSE:
            - Tạo vector, lưu vào PostgreSQL (theo quyền tenant), ghi sổ lịch sử và xóa cache cũ
            - Nếu là đợt cập nhật bộ tài liệu lớn: chạy kiểm tra hồi quy (run_regression_suite)
            IF kết quả kiểm tra bị tụt (passed_gate == False):
                -> Cảnh báo và chuyển [NGƯỜI DUYỆT #3: QA / Chủ sở hữu]
                   IF [NGƯỜI DUYỆT #3] chọn hoàn tác: -> Khôi phục phiên bản ổn định trước đó
                   ELSE ([NGƯỜI DUYỆT #3] ghi nhận lý do ngoại lệ): -> Giữ bản mới và lưu biên bản
            ELSE: hoàn tất nạp tài liệu
    ELSE (persist_to_db == False — chế độ xem trước):
        -> Bỏ qua ghi CSDL, trả trực tiếp danh sách đoạn văn bản đã cắt

OUTPUT: Phản hồi IngestResponse (tên tệp, số đoạn, mã tài liệu hoặc job_id) gửi người tải tệp;
        nhật ký xử lý và báo cáo kiểm tra chất lượng (nếu có) gửi người duyệt và quản trị.
```

### 3.3. Chuẩn bị mang lưu đồ sang Tuần 5 (Agent & MCP)

Khi chuyển sang làm Agent ở Tháng 2, lưu đồ trên giúp chia rõ ranh giới công cụ ngay từ đầu:
- Các bước đọc và kiểm tra ở `B1–B3` có thể cho Agent chạy tự động (quyền đọc/kiểm tra).
- Các điểm gắn nhãn **`[NGƯỜI DUYỆT]`** ở `B3`, `B4`, `B5` và `B6` sẽ nối vào cơ chế tạm dừng chờ duyệt (`DurableHitlWorkflowEngine` tại `app/rag/workflows.py:L253-L376` và công cụ `draft_verified_action` tại `app/mcp/server.py:L60-L72`) để Agent không tự ý ghi đè dữ liệu quan trọng.
- Bước kiểm tra diff ở `B5` và kiểm tra hồi quy ở `B6` đóng vai trò bước quan sát (`Observe`) bằng công cụ thật thay vì để Agent tự đoán.

---

## PHẦN 4 — MỞ RỘNG & CHUẨN BỊ CHECKPOINT 1 (TRANG 11–13)

### 4.1. Kịch bản Demo 5 phút (tóm tắt từ dàn ý 1 trang `reports/week_04/kich_ban_demo_5_phut_checkpoint_1.md`)

- **Ý 1 (`0:00 – 1:30`) — Kiểm soát phạm vi AI**: Mở nhánh riêng `refactor/ingestion-sort-stdlib-imports` (`b513a6a`) và tệp diff `reports/week_04/evidence/m1_ingestion_imports_reviewed.diff` để chỉ rõ chỉ sửa đúng `6/11` tệp `app/ingestion/` (`+12/-12` dòng), không chạm `main`, và đã loại 2 chỗ AI gợi ý sửa thêm (`app/ingestion/chunker.py:L141-L142` và `app/ingestion/security_scan.py:L16-L17`).
- **Ý 2 (`1:30 – 3:15`) — Bằng chứng trước và sau**: Chạy trực tiếp `python -m ruff check --select I001 app/ingestion/` (`6` lỗi → `All checks passed!`), `python -m mypy app/ingestion/` (`17 → 17` lỗi cũ, `0` lỗi mới), `python reports/week_04/evidence/verify_m1_ast_equivalence.py 8cf11f8 b513a6a` (`6/6` tệp khớp `100%` AST/Token, `1,796` dòng / `72,486` bytes giữ nguyên, `py_compile 11/11` sạch lỗi); kèm log chạy lại `57` test ingestion, `336` test toàn dự án, `22` test biên Tuần 3 và `scripts/verify_production_readiness.py`.
- **Ý 3 (`3:15 – 4:30`) — Lưu đồ sẵn sàng cho Tuần 5**: Mở Hình 3 (`reports/week_04/evidence/ev_w4_03_flowchart_ingestion_hitl.png`) trình bày luồng `POST /api/v1/ingestion/upload` với đủ 4 phần `Input – Điều kiện – Hành động – Output` và **4 điểm dừng chờ 3 nhóm `[NGƯỜI DUYỆT]` (`B3`, `B4`, `B5`, `B6`)**.
- **Chốt & Hỏi đáp (`4:30 – 5:00`)**: Chốt bài học *"không đổi hành vi phải chứng minh bằng công cụ đo trước–sau"* và sẵn sàng trả lời câu hỏi khó nhất (*"Đảo thứ tự `import` trong Python dù qua `ruff` vẫn có thể gây `circular import` hoặc đổi hiệu ứng khởi tạo, bạn dựa vào đâu để chắc chắn không hỏng?"* → trả lời bằng 3 lớp bằng chứng: `ruff` xác nhận `I001: 6 → 0` & `mypy` `0` lỗi mới + script AST/Token khớp 100%, chỉ đảo trong nhóm thư viện chuẩn và giữ nguyên 6 lệnh `import` trong hàm, cộng chạy sạch `py_compile` + toàn bộ `57`/`336`/`22` test trên nhánh tách riêng dễ hoàn tác).

### 4.2. Ôn tập nhanh 5 chủ đề Quiz Checkpoint 1 (đúng bản chất + giới hạn và rủi ro)

| Chủ đề | Hiểu cốt lõi | Giới hạn & rủi ro cần tránh |
| :--- | :--- | :--- |
| **1. LLM** | Mô hình sinh chữ theo xác suất, giỏi tổng hợp nhưng không phải nguồn sự thật tuyệt đối; trong dự án phải trả lời bám nguồn (`app/rag/evidence_first.py`). | Dễ bịa chi tiết hoặc đếm sai số dòng (như đếm nhầm `chunk_text` ở `L73` thay vì `L68`), và không tự chứng minh được *"không đổi logic"*. |
| **2. Prompt** | Chỉ dẫn cho 1 lượt làm việc, càng rõ vai trò, đầu vào, tiêu chí và định dạng thì đầu ra càng sát. | Viết mơ hồ dễ làm AI sửa lan ngoài phạm vi; dùng rời rạc khó đồng nhất giữa nhiều người. |
| **3. Context** | Toàn bộ nội dung AI nhìn thấy trong 1 phiên chat (có giới hạn sức chứa); cần tiết kiệm bằng cách chỉ nạp đoạn liên quan, cắt gọn, tách việc lớn, mở chat mới. | Nhồi cả repo hoặc log dài làm AI loãng chú ý, dễ lệch số dòng, tốn token và lẫn việc cũ. |
| **4. Skill** | Đóng gói hướng dẫn dùng lại cho việc cố định lặp lại (gồm tên, mô tả khi nào dùng và không dùng, các bước, giới hạn). | Mô tả chung chung sẽ gọi nhầm việc; không thay thế được Agent cho việc chưa biết trước các bước. |
| **5. An toàn dữ liệu** | Không đưa API key, mật khẩu, dữ liệu khách hàng thật vào prompt/code/báo cáo (`.gitignore:L13-L16`, `app/core/pii.py`). | Lộ bí mật ra ngoài, rò dữ liệu giữa các tenant nếu thiếu phân quyền, hoặc dính lệnh độc ẩn trong tài liệu. |

### 4.3. Tổng kết nhanh theo Trang 13

| Điều cần nhớ | Việc cần làm (đã hoàn thành) | Tuần sau (Tuần 5) |
| :--- | :--- | :--- |
| Review từng dòng `diff` và chạy kiểm tra sau mỗi thay đổi. | Hoàn thiện báo cáo mini, diff đã review và lưu đồ bản sạch (cả văn bản lẫn hình). | Tìm hiểu Agent là gì và khi nào dùng Agent thay cho Skill. |
| Dùng bằng chứng đo trước–sau thay cho lời cam kết. | Chuẩn bị xong dàn ý demo 5 phút (1 trang) và ôn đủ 5 chủ đề Quiz Checkpoint 1. | Tìm hiểu vòng lặp `Plan – Act – Observe`. |
| Vẽ rõ lưu đồ Input, Điều kiện, Hành động, Output và chỗ hỏi người. | Sẵn sàng mang lưu đồ `POST /api/v1/ingestion/upload` sang đối chiếu với vòng lặp Agent. | Kết nối Tool use và MCP (`app/mcp/server.py`). |

### 4.4. Xác nhận tiêu chí đạt (Trang 9) và lưu ý nộp bài (Trang 12)
- **Không có thay đổi ngoài ý muốn**: `git diff 8cf11f8..b513a6a` chỉ sửa đúng 6 tệp `I001` (`+12/-12`, `0` tệp ngoài phạm vi, `main` giữ nguyên).
- **Lưu đồ rõ đầu vào và đầu ra**: Đủ `INPUT` (nguồn & định dạng), 6 bước `IF/ELSE`, 4 điểm dừng chờ 3 nhóm `[NGƯỜI DUYỆT]` (`B3`, `B4`, `B5`, `B6`) và `OUTPUT` (người nhận & người duyệt).
- **An toàn dữ liệu nộp bài**: Đã ẩn danh toàn bộ ví dụ, kiểm tra `0` token, `0` API key, `0` mật khẩu và `0` dữ liệu khách hàng thật.

---

## PHẦN 5 — SUY NGẪM: CHỖ AI SAI/THIẾU, CÁCH XỬ LÝ VÀ BÀI HỌC CHO TUẦN 5

### 5.1. Ba chỗ AI sai hoặc làm chưa đạt gặp thật khi thực hành Tuần 4

1. **AI tự ý đề xuất sửa lan ngoài phạm vi**: Dù mình chỉ yêu cầu sửa thứ tự `import` Mức 1 (`I001`), AI vẫn gợi ý gộp thêm 2 chỗ khác là dời `import hashlib`, `import re` ở `app/ingestion/chunker.py:L141-L142` (`E402`) lên đầu tệp và chỉnh khoảng trắng trước comment ở `app/ingestion/security_scan.py:L16-L17`. Nếu nghe theo thì diff sẽ bị trộn lẫn 2 loại thay đổi và toàn bộ nửa đầu `chunker.py` bị đẩy lệch xuống 2 dòng.
2. **AI đếm sai 5 dòng code khi giải thích**: Lúc mình hỏi lại tác động của việc dời 2 dòng `import` trong `app/ingestion/chunker.py`, AI trả lời hàm `chunk_text` đang nằm ở dòng `L73`. Khi mình mở tệp ra và kiểm tra lại bằng Python thì `def chunk_text(` thực tế nằm ở **`app/ingestion/chunker.py:L68`** (lệch `+5` dòng). Lý do là tệp dài `452` dòng nên AI ước lượng số dòng thay vì đếm chính xác.
3. **AI chỉ cam kết bằng lời chứ chưa có bằng chứng đo**: Ở cuối đề xuất, AI kết luận *"các thư viện chuẩn độc lập nên chắc chắn không đổi hành vi"* nhưng không đưa ra công cụ kiểm tra hay log chạy test. Nếu tin lời này mà gặp lỗi gõ nhầm hoặc xóa thiếu `import` thì rất dễ bỏ lọt.

### 5.2. Cách mình đã xử lý

- Mình đọc từng dòng `git diff`, từ chối hẳn 2 chỗ AI gợi ý ngoài phạm vi (`app/ingestion/chunker.py:L141-L142` và `app/ingestion/security_scan.py:L16-L17`), chỉ giữ đúng 6 tệp Mức 1 và tách các cảnh báo Mức 2/3 (`B905`, `S110`) sang ghi nhận riêng.
- Tự đối chiếu lại số dòng thật trên đĩa (`L68` thay vì `L73`) trước khi viết vào báo cáo.
- Tự viết và chạy script `reports/week_04/evidence/verify_m1_ast_equivalence.py` để so sánh AST, chuỗi Token và biên dịch `py_compile` giữa `8cf11f8` và `b513a6a`, rồi chạy lại toàn bộ `57` test ingestion, `336` test dự án, `22` test biên Tuần 3 và `scripts/verify_production_readiness.py` trên nhánh riêng `refactor/ingestion-sort-stdlib-imports`.

### 5.3. Bài học áp dụng ngay cho Tuần 5 (Agent & MCP)

1. **Giới hạn sẵn phạm vi trước khi cho Agent chạy**: Vì AI có thói quen "tiện tay sửa thêm", tuần sau khi dùng `app/mcp/server.py` mình sẽ chia rõ công cụ nào chỉ đọc thì cho tự chạy, công cụ nào ghi/sửa dữ liệu thì bắt buộc dừng hỏi.
2. **Đặt chốt người duyệt ở đúng những điểm rủi ro trên lưu đồ**: Những chỗ đã đánh dấu `[NGƯỜI DUYỆT]` trong lưu đồ nạp tài liệu tuần này sẽ chuyển thẳng sang bước tạm dừng chờ duyệt (`DurableHitlWorkflowEngine` ở `app/rag/workflows.py:L253-L376`) thay vì để Agent tự quyết.
3. **Bước quan sát (`Observe`) của Agent phải dựa trên kết quả chạy lệnh thật**: Không lấy lời tự nhận xét của AI làm căn cứ mà phải đọc kết quả trả về từ test, diff hoặc hàm kiểm tra chất lượng.

---

## PHẦN 6 — LOG CHẠY LỆNH THẬT VÀ ẢNH MINH CHỨNG

### 6.1. Log chạy thật trên máy local (đã kiểm tra không chứa token hay dữ liệu khách hàng)

```text
$ git branch -a
* main
  refactor/ingestion-sort-stdlib-imports
  week-02-submission
  remotes/origin/HEAD -> origin/main
  remotes/origin/main
  remotes/origin/refactor/ingestion-sort-stdlib-imports
  remotes/origin/week-02-submission

$ git log -n 3 --oneline
bb6f67b docs(readme): add week 4 report reference and isolated M1 branch link
8cf11f8 docs(readme): fix case-sensitive GitHub links and sync portal, schema, and local report notes
bc263bd docs(readme): sync actual test count (336 passed), 15 migrations, and week 3 report link

$ git diff --stat 8cf11f8..b513a6a
 app/ingestion/incremental.py    | 6 +++---
 app/ingestion/loader.py         | 4 ++--
 app/ingestion/object_storage.py | 2 +-
 app/ingestion/ocr.py            | 4 ++--
 app/ingestion/security_scan.py  | 2 +-
 app/ingestion/state_machine.py  | 6 +++---
 6 files changed, 12 insertions(+), 12 deletions(-)

$ python reports/week_04/evidence/verify_m1_ast_equivalence.py 8cf11f8 b513a6a
=== MUC 1 BEHAVIORAL EQUIVALENCE AUDIT: 8cf11f8 (BEFORE) vs b513a6a (AFTER) ===
  Files scanned in app/ingestion/ : 11
  Files modified                  : 6 (expected 6)
  Out-of-scope files modified     : 0
  Total lines / bytes (6 changed) : BEFORE=1796L / 72486B -> AFTER=1796L / 72486B
  PEP 8 / ruff I001 violations    : BEFORE=6/11 -> AFTER=0/11
  py_compile bytecode build       : BEFORE=11/11 OK -> AFTER=11/11 OK (0 errors)
  Failures                        : 0
[PASS] 100% MATHEMATICAL EQUIVALENCE VERIFIED — ZERO BEHAVIOR CHANGE, ZERO OUT-OF-SCOPE EDITS.

$ git switch main
$ python -m pytest tests/test_loader.py tests/test_chunker.py tests/test_cleaner.py tests/test_phase4_ingestion.py -v
============================= 57 passed in 5.97s ==============================

$ python -m pytest -q
336 passed, 1 warning in 20.94s

$ git switch refactor/ingestion-sort-stdlib-imports
$ python -m pytest tests/test_loader.py tests/test_chunker.py tests/test_cleaner.py tests/test_phase4_ingestion.py -v
============================= 57 passed in 3.10s ==============================

$ python -m pytest -q
336 passed, 1 warning in 17.87s

$ python -m pytest reports/week_03/evidence/test_boundary_verification_cases.py -v
======================== 22 passed in 1.99s ========================

$ python scripts/verify_production_readiness.py
Evaluation Regression Summary: {'dataset_name': 'abc_corp_golden_qa.json', 'total_cases': 10, 'answerable_cases': 7, 'unanswerable_cases': 3, 'top_k': 3, 'mean_recall_at_k': 1.0, 'mean_precision_at_k': 0.619, 'mean_mrr': 1.0, 'mean_ndcg_at_k': 1.0, 'abstention_accuracy': 0.8, 'avg_latency_ms': 4.64, 'passed_gate': True}
PRODUCTION READINESS: ALL CHECKS PASSED

$ python -m ruff --version
ruff 0.17.8

$ python -m mypy --version
mypy 2.5.0 (compiled: yes)

$ git switch main
$ python -m ruff check --select I001 app/ingestion/
Found 6 errors.
[*] 6 fixable with --fix.

$ python -m ruff check app/ingestion/
Found 11 errors.
[*] 6 fixable with --fix (2 unsafe fixes available with --fix --unsafe-fixes).

$ python -m mypy app/ingestion/
Found 17 errors in 6 files (checked 11 source files)

$ git switch refactor/ingestion-sort-stdlib-imports
$ python -m ruff check --select I001 app/ingestion/
All checks passed!

$ python -m ruff check app/ingestion/
Found 5 errors.
2 unsafe fixes available with --fix --unsafe-fixes.

$ python -m mypy app/ingestion/
Found 17 errors in 6 files (checked 11 source files)

$ python -m ruff check reports/week_04/evidence/verify_m1_ast_equivalence.py
All checks passed!

$ python -m mypy reports/week_04/evidence/verify_m1_ast_equivalence.py
Success: no issues found in 1 source file

$ python -m ruff check reports/week_03/evidence/test_boundary_verification_cases.py
All checks passed!

$ python -m mypy --follow-imports=silent reports/week_03/evidence/test_boundary_verification_cases.py
Success: no issues found in 1 source file
```

### 6.2. Ba ảnh minh chứng thực tế

![Hình 1 — Kết quả chạy thật script so sánh AST, Token, thứ tự import I001 và py_compile giữa 8cf11f8 (TRƯỚC) và b513a6a (SAU)](evidence/ev_w4_01_ast_token_equivalence.png)

![Hình 2 — Bảng đối chiếu Số Trước / Số Sau, git diff --stat và kết quả chạy thật pytest](evidence/ev_w4_02_before_after_pytest_and_diff.png)

![Hình 3 — Sơ đồ lưu đồ phân rã quy trình nạp tài liệu bản sạch (Bắt buộc 2)](evidence/ev_w4_03_flowchart_ingestion_hitl.png)
