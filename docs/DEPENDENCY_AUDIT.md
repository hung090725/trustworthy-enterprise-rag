# Dependency Audit (Phase 12 & Delivery Evidence)

## 1. Kiểm tra Toàn vẹn Gói Cục bộ (`pip check`)
- **Lệnh thực thi:** `pip check`
- **Kết quả quan sát được:** `No broken requirements found.` (`VERIFIED`).

## 2. Quét Lỗ hổng Tự động trên CI/CD (`.github/workflows/ci.yml`)
- **Dependency CVE Scan:** `pip-audit -r requirements.txt --desc` (không có `|| true`, tự động chặn build nếu phát hiện CVE).
- **Container Image Scan:** `aquasecurity/trivy-action@0.28.0` với `exit-code: "1"`, `severity: CRITICAL,HIGH`, `ignore-unfixed: true`, `trivyignores: .trivyignore`.
- **Giới hạn cục bộ:** Trên máy phát triển Windows chưa cài Docker Desktop nên bước build & Trivy container scan được thực thi trên GitHub Actions CI (`IMPLEMENTED`).
