"""SMTP Email Delivery adapter for password reset notifications (standard library smtplib)."""

from email.message import EmailMessage
import os
import smtplib


def send_password_reset_email(*, to_email: str, reset_token: str, tenant_slug: str) -> str:
    """Send password reset email via configured SMTP server.

    Returns:
        'sent' if delivered via SMTP,
        'smtp_not_configured' if SMTP_HOST is empty,
        'delivery_failed' if SMTP transport raises an error.
    """
    host = os.getenv("SMTP_HOST", "").strip()
    if not host:
        return "smtp_not_configured"

    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    sender = os.getenv("SMTP_FROM", user or "no-reply@enterprise-rag.local").strip()
    use_tls = os.getenv("SMTP_USE_TLS", "true").strip().lower() in {"1", "true", "yes", "on"}

    msg = EmailMessage()
    msg["Subject"] = f"[{tenant_slug}] Đặt lại mật khẩu tài khoản Enterprise RAG"
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(
        "Bạn đã yêu cầu đặt lại mật khẩu.\n\n"
        f"Mã xác nhận đặt lại mật khẩu (hiệu lực 15 phút): {reset_token}\n\n"
        "Nếu bạn không thực hiện yêu cầu này, hãy bỏ qua email này."
    )

    try:
        with smtplib.SMTP(host, port, timeout=10) as client:
            if use_tls:
                client.starttls()
            if user and password:
                client.login(user, password)
            client.send_message(msg)
        return "sent"
    except Exception:
        return "delivery_failed"
