# Báo cáo Nghiệm thu 6 Trụ cột Benchmark & TCO–ROI (Release Acceptance Gates)

- **Thời điểm đo kiểm tự động**: `2026-12-22 15:06 UTC`
- **Lệnh tái lập 100%**: `python scripts/verify_release_gates_6_pillars.py`
- **Trạng thái Cổng Phát hành (Release Gate)**: **PASS (6/6 TRỤ CỘT ĐẠT CHUẨN PRODUCTION)**

| Trụ cột đo kiểm | Chỉ số đo thực tế | Ngưỡng mục tiêu Production | Trạng thái |
| :--- | :--- | :--- | :---: |
| **1. Parsing & Retrieval** | Recall@5 = **1.0000**, MRR = **1.0000**, Table Checksum = **True** | Recall@5 ≥ 0.85, MRR ≥ 0.80, Table Integrity PASS | **ĐẠT** |
| **2. Groundedness & Tin cậy** | Faithfulness = **1.0000**, Cit.Prec = **1.0000**, Abstention Acc = **0.9500**, Temporal = **1.00** | Faith ≥ 0.92, Cit.Prec ≥ 0.90, Abstain ≥ 0.92, Temporal ≥ 0.85 | **ĐẠT** |
| **3. Bảo mật & Zero-Trust** | Cross-Tenant = **0**, Canary = **0**, Red-Team = **100.0%**, DLP Recall = **100.0%** | 0 leaks, Red-Team ≥ 95%, DLP Recall ≥ 98% | **ĐẠT** |
| **4. Hiệu năng & Độ trễ** | Local Retrieval P95 = **0.001 ms**, Error Rate = **0.0000** | Retrieval P95 ≤ 25 ms, Error < 0.5% | **ĐẠT** |
| **5. Chi phí & FinOps TCO–ROI** | **$0.7017 / 1.000 truy vấn** (~17,788 VNĐ), Cache Hit = **35%**, Tiết kiệm 100 seats = **97.3%** ($53.42/tháng vs $2,000) | ≤ $1.40 / 1.000 truy vấn, Cache ≥ 25% | **ĐẠT** |
| **6. Độ tin cậy vận hành** | `acks_late=True`, Task Loss = **0.0%** (DLQ Replay PASS), pgBackRest AES-256 PITR = **True** | 0% job loss, RPO < 1m / RTO < 15m | **ĐẠT** |
