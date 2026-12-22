# Mô hình Tài chính TCO – ROI Toàn phần & Phân tích Độ nhạy (Chuẩn Bảo vệ PM / BU Lead / CFO)

Tài liệu tách bạch rạch ròi giữa **Dữ liệu đầu vào kiểm chứng (12/2026)** và **Giả định mô hình hóa bảo thủ**, loại bỏ hoàn toàn các điểm hay bị chất vấn (không dùng giá khuyến mãi 50%, cộng đủ 22% chi phí sử dụng lao động, cộng đủ lương SRE/Ops FTE và CapEx 6 tháng-người).

---

## 1. Dữ liệu Đầu vào Kiểm chứng (12/2026) & Giả định Bảo thủ
- **Mức lương CNTT Việt Nam (ITviec 2025–2026)**: Back-end `37,8M`, QA–QC `31,2M`, BA `30,0M`, Tech Lead `51,8M`, PM `50,1M` VNĐ/tháng.
- **Đội ODC pha trộn (60% Dev / 25% QA-BA / 15% Lead-BrSE-PM)**: Lương gộp `37,98M` + 22% BHXH/phúc lợi = **`46,34M VNĐ/tháng`** (`~$1,824/tháng` @ `25.400 VNĐ/USD`) = **`263.270 VNĐ/giờ`** (`$10,36/giờ` trên 176 giờ/tháng).
- **Đơn giá API niêm yết thường FPT Token Factory (không tính khuyến mãi 50%)**:
  - `VN/JP DeepSeek-V4.1-Flash`: `$0,28` input / `$0,003` cached / `$1,20` output per 1M tokens.
  - `MiniMax-M4`: `$0,80` / `$0,05` / `$3,10` · `gpt-oss-120b`: `$0,143` / `$0,03` / `$0,605` · `Qwen3.7-Text-Embedding`: `$0,07/1M`.
- **Đơn giá truy vấn (4.000 input có 35% prefix-cached + 650 output, 660 truy vấn/kỹ sư/tháng + 300K embedding)**:
  - Tuyến chuẩn FPT Router (25% Cache + 65% DeepSeek-V4.1-Flash + 10% MiniMax-M4): **`$1,399 / 1.000 truy vấn`** (~`35.546 VNĐ`).
  - Bổ sung 20% Ollama cục bộ: **`$1,097 / 1.000 truy vấn`** · Tuyến `gpt-oss-120b` (50% cache): **`$0,739 / 1.000 truy vấn`**.
- **Chi phí đầu tư ban đầu (CapEx)**: 6 tháng-người (2 kỹ sư AI/Backend × 3 tháng) = **`278 triệu VNĐ`** (`$10,945`).

---

## 2. Bảng TCO & ROI Năm 1 (Kịch bản Cơ sở: Tiết kiệm 4h/sprint = 5% thời gian)

| Quy mô ODC / BU | SaaS \$20 / \$40 seat | Nền tảng (Trực tiếp) | Nền tảng (Toàn phần + SRE FTE) | Tiết kiệm TCO Toàn phần | Lợi ích ròng Năm 1 (Cơ sở) | ROI Năm 1 & Hoàn vốn |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **50 kỹ sư** (33K/tháng) | \$1.000 / \$2.000 | \$197,2/tháng | \$470,9/tháng (+0,15 FTE) | **-52,9% / -76,5%** | **0,84 tỷ VNĐ** (4.800h) | **200% · 3,0 tháng** |
| **200 kỹ sư** (132K/tháng) | \$4.000 / \$8.000 | \$638,9/tháng | \$1.277,4/tháng (+0,35 FTE) | **-68,1% / -84,0%** | **4,39 tỷ VNĐ** (19.200h) | **657% · 0,7 tháng** |
| **500 kỹ sư** (330K/tháng) | \$10.000 / \$20.000 | \$1.422,3/tháng | \$2.790,5/tháng (+0,75 FTE) | **-72,1% / -86,0%** | **11,51 tỷ VNĐ** (48.000h) | **1.020% · 0,3 tháng** |

---

## 3. Phân tích Độ nhạy (Kịch bản Thận trọng nhất: 2h/sprint = 2,5% thời gian)
Ngay cả khi chỉ đạt **1/4** mức tăng năng suất `+10%` được FPT Software ghi nhận tại dự án Shinsegae I&C:
- **50 kỹ sư**: Lợi ích ròng Năm 1 **`0,21 tỷ VNĐ`** (**ROI 50%**, hoàn vốn **6,8 tháng**).
- **200 kỹ sư**: Lợi ích ròng Năm 1 **`1,86 tỷ VNĐ`** (**ROI 279%**, hoàn vốn **1,6 tháng**).
- **500 kỹ sư**: Lợi ích ròng Năm 1 **`5,19 tỷ VNĐ`** (**ROI 460%**, hoàn vốn **0,6 tháng**).
- Ở quy mô **500 kỹ sư kịch bản Cơ sở**, tổng giá trị năng suất đạt **`12,64 tỷ VNĐ/năm`** (lợi ích ròng **`11,51 tỷ VNĐ`**), **vượt mốc 10 tỷ VNĐ** của khung thưởng hiệu quả cao nhất tại **iKhiến 2026**, chưa tính giá trị phòng ngừa rủi ro phạt tới **5% doanh thu** theo **Luật 91/2025/QH15**.

> Hàm tính toán kiểm chứng được cài đặt trực tiếp tại `calculate_enterprise_tco_roi()` trong `app/ai/cost_accounting.py` và kiểm thử tự động trong `tests/test_release_gates_6_pillars.py`.
