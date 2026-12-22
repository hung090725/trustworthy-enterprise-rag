"""Industry Vertical Profiles built on top of the Evidence-first + FORCE RLS Core Engine.

Supports "One Trustworthy Core — Two Service Axes":
- Core Enterprise Profiles (general_enterprise, legal_compliance, devops_copilot, customer_care)
- Axis B Enterprise Verticals (5 FPT Software core sectors: BFSI, Healthcare, Manufacturing, Automotive, Energy)
- Axis B Vietnam Community Suites via Zalo OA & Local Ollama (Household Tax 2026, Civic Legal 2-Tier, Personal Vault)
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class VerticalProfile:
    vertical_id: str
    display_name: str
    description: str
    strict_abstention: bool
    require_exact_numeric_match: bool
    recommended_top_k: int
    guidance_banner: str
    axis: str = "core"  # core | axis_b_enterprise | axis_b_community
    compliance_standards: tuple[str, ...] = ("ISO/IEC 27001", "ISO/IEC 42001")
    delivery_channels: tuple[str, ...] = ("web_pwa", "api")
    local_ollama_recommended: bool = False
    mandatory_disclaimer: str | None = None

    def to_dict(self) -> dict[str, object]:
        data = asdict(self)
        data["compliance_standards"] = list(self.compliance_standards)
        data["delivery_channels"] = list(self.delivery_channels)
        return data


VERTICAL_PROFILES: dict[str, VerticalProfile] = {
    "general_enterprise": VerticalProfile(
        vertical_id="general_enterprise",
        display_name="Tri thức Doanh nghiệp Tổng hợp",
        description="Hỏi đáp quy trình nội bộ, nhân sự, bảo mật và chính sách công ty.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=3,
        guidance_banner="Chỉ trả lời dựa trên tài liệu được cấp quyền và trích dẫn nguyên văn.",
    ),
    "legal_compliance": VerticalProfile(
        vertical_id="legal_compliance",
        display_name="Pháp chế, Đấu thầu & Kiểm toán (Legal / Compliance AI)",
        description="Tra cứu luật, quy chế, hồ sơ mời thầu và rà soát rủi ro hợp đồng.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=5,
        guidance_banner="Yêu cầu độ chính xác 100% đến từng điều khoản, số trang và mức phạt.",
    ),
    "devops_copilot": VerticalProfile(
        vertical_id="devops_copilot",
        display_name="Hỗ trợ Kỹ thuật & Vận hành (DevOps / Engineering Copilot)",
        description="Tra cứu kiến trúc hệ thống, runbook xử lý sự cố P1/P2, API spec và postmortem.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=4,
        guidance_banner="Ưu tiên trích dẫn chính xác lệnh thao tác, cổng dịch vụ và quy trình rollback.",
    ),
    "customer_care": VerticalProfile(
        vertical_id="customer_care",
        display_name="Tư vấn & Chăm sóc Khách hàng B2B/B2C",
        description="Tra cứu chính sách bảo hành, bảng giá, thông số sản phẩm và điều kiện ưu đãi.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=3,
        guidance_banner="Tuyệt đối không tự tạo chương trình khuyến mãi hay cam kết ngoài tài liệu.",
    ),
    # --------------------------------------------------------------------------
    # TRỤC B1 — 5 NGÀNH TRỌNG TÂM CỦA FPT SOFTWARE (ZERO-TRUST ENTERPRISE)
    # --------------------------------------------------------------------------
    "bfsi": VerticalProfile(
        vertical_id="bfsi",
        display_name="Ngân hàng, Tài chính & Bảo hiểm (BFSI)",
        description="Tra cứu quy chế tín dụng, biểu phí, điều khoản bảo hiểm, AML/KYC và chuẩn an toàn thông tin ngân hàng.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=5,
        guidance_banner="Bắt buộc đối chiếu chính xác tuyệt đối lãi suất, hạn mức, điều khoản loại trừ; bật PII DLP + FORCE RLS + Audit Chain.",
        axis="axis_b_enterprise",
        compliance_standards=("PCI-DSS", "Basel III", "Luật 91/2025/QH15", "ISO/IEC 27001", "ISO/IEC 42001"),
        delivery_channels=("web_pwa", "mcp_ide", "api"),
    ),
    "healthcare": VerticalProfile(
        vertical_id="healthcare",
        display_name="Y tế & Chăm sóc Sức khỏe (Healthcare)",
        description="Tra cứu phác đồ hành chính bệnh viện, quy trình BHYT, hồ sơ quản lý thiết bị y tế và quy chuẩn an toàn dữ liệu bệnh nhân.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=4,
        guidance_banner="Chỉ cung cấp thông tin hành chính/tài liệu tham khảo; không thay thế chẩn đoán lâm sàng.",
        axis="axis_b_enterprise",
        compliance_standards=("HIPAA", "HL7/FHIR", "Luật 91/2025/QH15", "ISO/IEC 27001"),
        delivery_channels=("web_pwa", "zalo_oa", "api"),
        mandatory_disclaimer="LƯU Ý Y KHOA: Thông tin chỉ mang tính tham khảo hành chính từ tài liệu nội bộ. Mọi quyết định chẩn đoán và điều trị bắt buộc phải do bác sĩ chuyên khoa quyết định.",
    ),
    "manufacturing": VerticalProfile(
        vertical_id="manufacturing",
        display_name="Sản xuất & Nhà máy Thông minh (Manufacturing)",
        description="Tra cứu SOP vận hành dây chuyền, Spec Excel nhiều sheet, hướng dẫn bảo trì máy móc và kiểm soát chất lượng QC.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=4,
        guidance_banner="Ưu tiên trích xuất chính xác thông số kỹ thuật, dung sai và quy trình an toàn lao động từ bảng biểu/ảnh chụp.",
        axis="axis_b_enterprise",
        compliance_standards=("ISO 9001", "ISO 45001", "ISO/IEC 27001"),
        delivery_channels=("web_pwa", "mobile_ocr", "api"),
    ),
    "automotive": VerticalProfile(
        vertical_id="automotive",
        display_name="Ô tô & Xe điện Thông minh (Automotive / SDV)",
        description="Đọc Spec đa ngôn ngữ Nhật–Anh–Đức–Việt, tiêu chuẩn an toàn chức năng, đặc tả ECU/AUTOSAR và truy vết Test Case.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=5,
        guidance_banner="Bảo toàn truy vết yêu cầu theo ASPICE/ISO 26262 và cô lập nghiêm ngặt không gian ODC khách hàng.",
        axis="axis_b_enterprise",
        compliance_standards=("ISO 26262", "ASPICE", "TISAX", "GDPR"),
        delivery_channels=("web_pwa", "mcp_ide", "api"),
    ),
    "energy": VerticalProfile(
        vertical_id="energy",
        display_name="Năng lượng & Hạ tầng Thiết yếu (Energy & Utilities)",
        description="Tra cứu quy trình vận hành – bảo trì (O&M) nhà máy điện, lưới điện, an toàn HSE và tuân thủ quy định năng lượng.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=4,
        guidance_banner="Bắt buộc trích dẫn chính xác quy trình thao tác an toàn điện/HSE và phiên bản tài liệu còn hiệu lực.",
        axis="axis_b_enterprise",
        compliance_standards=("ISO 50001", "NERC CIP", "ISO/IEC 27001"),
        delivery_channels=("web_pwa", "mobile_ocr", "api"),
    ),
    # --------------------------------------------------------------------------
    # TRỤC B2 — GÓI PHỤC VỤ CON NGƯỜI & CỘNG ĐỒNG VIỆT NAM (ZALO OA / OLLAMA LOCAL)
    # --------------------------------------------------------------------------
    "vn_household_tax": VerticalProfile(
        vertical_id="vn_household_tax",
        display_name="Cộng đồng VN — Hộ Kinh Doanh & Tiểu Thương (Thuế 2026)",
        description="Hỗ trợ ~5 triệu hộ kinh doanh chụp ảnh hóa đơn OCR, ghi sổ doanh thu Excel và nhắc hạn kê khai sau khi bỏ thuế khoán từ 01/01/2026.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=3,
        guidance_banner="Áp dụng NQ 198/2025/QH15 & NĐ 70/2025/NĐ-CP; tự động loại trừ quy định thuế khoán cũ và nhắc hạn 31/01/2027.",
        axis="axis_b_community",
        compliance_standards=("NQ 198/2025/QH15", "NĐ 70/2025/NĐ-CP", "NĐ 125/2020/NĐ-CP"),
        delivery_channels=("zalo_oa", "web_pwa", "mobile_ocr"),
    ),
    "vn_civic_legal_2tier": VerticalProfile(
        vertical_id="vn_civic_legal_2tier",
        display_name="Cộng đồng VN — Hành chính Công & Pháp lý 2 Cấp (Sau 01/07/2025)",
        description="Tra cứu thủ tục đất đai, hộ tịch, BHXH theo địa giới 34 tỉnh/thành – 3.321 cấp xã và rà soát hợp đồng thuê nhà/lao động.",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=4,
        guidance_banner="Lọc hiệu lực temporal.py giảm tỷ lệ trả lời lỗi thời từ 35,7%–61,4% xuống 1,6%–16,6%; xuất mẫu đơn Word chuẩn 2 cấp.",
        axis="axis_b_community",
        compliance_standards=("NQ 202/2025/QH15", "Luật BHXH 41/2024", "Luật Nhà ở 2023", "BLLĐ 2019"),
        delivery_channels=("zalo_oa", "web_pwa"),
    ),
    "vn_personal_vault": VerticalProfile(
        vertical_id="vn_personal_vault",
        display_name="Cộng đồng VN — Tủ Hồ Sơ Gia Đình Riêng Tư (Personal Life Vault)",
        description="Quản lý bảo hiểm, vay mua nhà, đăng kiểm, hộ chiếu, ôn thi và sổ sức khỏe chạy cục bộ 100% bằng Ollama Qwen 3.5 (4B/9B).",
        strict_abstention=True,
        require_exact_numeric_match=True,
        recommended_top_k=3,
        guidance_banner="Mã hóa AES-256-GCM + Ollama qwen3.5:4b/9b trên laptop 8–16 GB RAM; không đẩy CCCD lên dịch vụ nước ngoài.",
        axis="axis_b_community",
        compliance_standards=("Luật 91/2025/QH15", "AES-256-GCM", "Zero-Cloud Local Ollama"),
        delivery_channels=("web_pwa", "local_ollama"),
        local_ollama_recommended=True,
        mandatory_disclaimer="LƯU Ý Y KHOA: Sổ sức khỏe chỉ phục vụ lưu trữ, tìm mốc thời gian và giải thích thủ tục; luôn tham vấn bác sĩ cho mọi quyết định y khoa.",
    ),
}


def get_vertical_profile(vertical_id: str | None) -> VerticalProfile:
    key = (vertical_id or "general_enterprise").strip().lower()
    return VERTICAL_PROFILES.get(key, VERTICAL_PROFILES["general_enterprise"])


def list_vertical_profiles(*, axis: str | None = None) -> list[dict[str, object]]:
    """Return configured vertical profiles, optionally filtered by axis ('axis_b_enterprise' | 'axis_b_community' | 'core')."""
    items = list(VERTICAL_PROFILES.values())
    if axis:
        norm = axis.strip().lower()
        items = [v for v in items if v.axis == norm]
    return [v.to_dict() for v in items]
