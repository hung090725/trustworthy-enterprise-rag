"""Giai đoạn 4 Operations: Agent Allow/Ask/Deny Gate, Scheduled Jobs Registry & 3-Tier Unit Economics (12/2026)."""

from __future__ import annotations

from dataclasses import dataclass, replace
import threading
from typing import Any

from app.mcp.security import validate_egress_target

AGENT_ACTION_POLICY: dict[str, str] = {
    "rag.search_documents": "allow",
    "doc.export_docx_template": "ask",
    "doc.export_xlsx_tax_ledger": "ask",
    "doc.export_pptx_slides": "ask",
    "channel.send_zalo_zns": "ask",
    "channel.send_email_reminder": "ask",
    "db.bulk_delete": "deny",
    "net.call_internal_ip": "deny",
}


def evaluate_agent_action_safety(action_name: str, *, target_host: str = "") -> dict[str, Any]:
    """Evaluate an autonomous agent action under Allow / Ask (HITL) / Deny + SSRF egress guard."""
    if target_host.strip():
        ok, reason = validate_egress_target(target_host)
        if not ok:
            return {
                "action_name": action_name,
                "decision": "deny",
                "requires_hitl_card": False,
                "reason": reason,
            }

    decision = AGENT_ACTION_POLICY.get(action_name.strip().lower(), "deny")
    if decision == "allow":
        return {
            "action_name": action_name,
            "decision": "allow",
            "requires_hitl_card": False,
            "reason": "Thao tác chỉ đọc / tra cứu được phép thực thi tự động.",
        }
    if decision == "ask":
        return {
            "action_name": action_name,
            "decision": "ask",
            "requires_hitl_card": True,
            "reason": "Bắt buộc hiển thị Thẻ Phê duyệt Con người (HITL) kèm nội dung, người nhận & tham số trước khi thực thi.",
        }
    return {
        "action_name": action_name,
        "decision": "deny",
        "requires_hitl_card": False,
        "reason": "Thao tác nguy hiểm (xóa hàng loạt / ngoài danh sách trắng) bị khóa cứng tại cổng thực thi.",
    }


@dataclass(frozen=True)
class ScheduledJobItem:
    job_id: str
    name: str
    cron: str
    channel: str
    status: str  # active | paused
    requires_hitl: bool
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "name": self.name,
            "cron": self.cron,
            "channel": self.channel,
            "status": self.status,
            "requires_hitl": self.requires_hitl,
            "description": self.description,
        }


class ScheduledJobsRegistry:
    """Thread-safe registry of proactive scheduled automation jobs (tax, vault renewals, legal digests)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, ScheduledJobItem] = {
            "job-vault-renewal": ScheduledJobItem(
                job_id="job-vault-renewal",
                name="Nhắc hạn Gia hạn Bảo hiểm, Đăng kiểm & Hộ chiếu (Gói 3)",
                cron="0 8 * * *",
                channel="Zalo ZNS",
                status="active",
                requires_hitl=True,
                description="Quét Radar Tủ Hồ Sơ Gia Đình hàng sáng lúc 08:00 và lập thẻ gửi nhắc hạn cho hồ sơ còn <= 30 ngày.",
            ),
            "job-hkd-tax-2026": ScheduledJobItem(
                job_id="job-hkd-tax-2026",
                name="Cảnh báo Mốc Kê khai Thuế 2026 & Hạn 31/01/2027 (Gói 1)",
                cron="0 9 20 * *",
                channel="Zalo OA + Email",
                status="active",
                requires_hitl=True,
                description="Nhắc tiểu thương đối chiếu doanh thu thực tế và ngưỡng 1 tỷ đồng HĐĐT máy tính tiền (NĐ 70/2025).",
            ),
            "job-legal-digest": ScheduledJobItem(
                job_id="job-legal-digest",
                name="Tóm tắt Văn bản Pháp quy & Địa giới 2 cấp mới (Gói 2)",
                cron="0 7 * * 1",
                channel="Zalo OA Broadcast",
                status="active",
                requires_hitl=True,
                description="Tổng hợp bản tin hiệu lực văn bản pháp quy mỗi sáng Thứ 2 qua temporal.py.",
            ),
            "job-sme-debt-net15": ScheduledJobItem(
                job_id="job-sme-debt-net15",
                name="Đối soát Công nợ Net-15 & Nhật ký Luật 91/2025 (Gói 4)",
                cron="30 8 * * 1-5",
                channel="Email (Qua HITL)",
                status="paused",
                requires_hitl=True,
                description="Nhắc công nợ B2B các mốc T-3, T+1, T+7 và xuất kiểm toán truy cập RLS hàng tuần.",
            ),
        }

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            return [j.to_dict() for j in self._jobs.values()]

    def toggle_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                raise KeyError(f"Scheduled job '{job_id}' not found.")
            updated = replace(job, status="paused" if job.status == "active" else "active")
            self._jobs[job_id] = updated
            return updated.to_dict()


scheduled_jobs_registry = ScheduledJobsRegistry()


def calculate_three_tier_unit_economics(
    *,
    free_users: int = 12_000,
    pro_users: int = 650,
    sme_clients: int = 35,
    usd_to_vnd: int = 25_500,
) -> dict[str, Any]:
    """Compute sustainable 3-tier business unit economics (Dec 2026 API pricing): Enterprise subsidizes Community."""
    n_free = max(0, int(free_users))
    n_pro = max(0, int(pro_users))
    n_sme = max(0, int(sme_clients))

    # Tier 1: Community Free (0 VND; COGS ~$0.03-$0.08/active user/mo -> $0.055 avg)
    free_cogs_vnd = int(round(n_free * 0.055 * usd_to_vnd))

    # Tier 2: Individual & Household Pro (99,000 VND/mo; COGS ~17,600 VND/mo -> ~82.2% gross margin)
    pro_rev_vnd = n_pro * 99_000
    pro_cogs_vnd = n_pro * 17_600

    # Tier 3: SME & Organization (2.5M - 9.9M VND/mo -> 5.5M avg; COGS 1.4M - 4.5M -> 2.4M avg)
    sme_rev_vnd = n_sme * 5_500_000
    sme_cogs_vnd = n_sme * 2_400_000

    total_rev_vnd = pro_rev_vnd + sme_rev_vnd
    total_cogs_vnd = free_cogs_vnd + pro_cogs_vnd + sme_cogs_vnd
    gross_profit_vnd = total_rev_vnd - total_cogs_vnd
    gross_margin_pct = round((gross_profit_vnd / total_rev_vnd) * 100, 1) if total_rev_vnd > 0 else 0.0

    return {
        "inputs": {"free_users": n_free, "pro_users": n_pro, "sme_clients": n_sme},
        "tiers": [
            {"tier": "Cộng đồng (Miễn phí)", "price_vnd_month": 0, "cogs_vnd_month": free_cogs_vnd},
            {"tier": "Cá nhân & Hộ Kinh Doanh Pro", "price_vnd_month": 99_000, "revenue_vnd_month": pro_rev_vnd, "cogs_vnd_month": pro_cogs_vnd, "gross_margin_pct": 82.2},
            {"tier": "Doanh nghiệp SME & Tổ chức", "price_range_vnd_month": "2.500.000 - 9.900.000", "revenue_vnd_month": sme_rev_vnd, "cogs_vnd_month": sme_cogs_vnd},
        ],
        "total_revenue_vnd_month": total_rev_vnd,
        "total_cogs_vnd_month": total_cogs_vnd,
        "gross_profit_vnd_month": gross_profit_vnd,
        "consolidated_gross_margin_pct": gross_margin_pct,
        "sustainable": gross_profit_vnd > 0 and gross_margin_pct >= 50.0,
    }
