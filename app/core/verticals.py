"""Industry Vertical Profiles built on top of the Evidence-first + FORCE RLS Core Engine."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VerticalProfile:
    vertical_id: str
    display_name: str
    description: str
    strict_abstention: bool
    require_exact_numeric_match: bool
    recommended_top_k: int
    guidance_banner: str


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
}


def get_vertical_profile(vertical_id: str | None) -> VerticalProfile:
    key = (vertical_id or "general_enterprise").strip().lower()
    return VERTICAL_PROFILES.get(key, VERTICAL_PROFILES["general_enterprise"])
