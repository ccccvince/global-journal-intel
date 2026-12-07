import smtplib
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import Dict, Tuple
import httpx

from ..database import get_db


def get_email_config() -> Dict[str, str]:
    with get_db() as conn:
        rows = {
            r["key"]: r["value"]
            for r in conn.execute("SELECT key, value FROM app_settings WHERE key LIKE 'email_%'").fetchall()
        }
    return {
        "provider": (rows.get("email_provider") or "resend").strip().lower(),  # resend | brevo | smtp
        "resend_api_key": (rows.get("email_resend_api_key") or "").strip(),
        "brevo_api_key": (rows.get("email_brevo_api_key") or "").strip(),
        "from_email": (rows.get("email_from") or "noreply@qikanpublishing.bond").strip(),
        "from_name": (rows.get("email_from_name") or "全球期刊情报库").strip(),
        "smtp_host": (rows.get("email_smtp_host") or "").strip(),
        "smtp_port": (rows.get("email_smtp_port") or "587").strip(),
        "smtp_user": (rows.get("email_smtp_user") or "").strip(),
        "smtp_password": (rows.get("email_smtp_password") or "").strip(),
    }


def is_email_configured() -> bool:
    cfg = get_email_config()
    if cfg["provider"] == "resend":
        return bool(cfg["resend_api_key"] and cfg["from_email"])
    if cfg["provider"] == "brevo":
        return bool(cfg["brevo_api_key"] and cfg["from_email"])
    return bool(cfg["smtp_host"] and cfg["smtp_user"] and cfg["smtp_password"])


async def send_email(to_email: str, subject: str, html_body: str) -> Tuple[bool, str]:
    cfg = get_email_config()

    # 1. Resend HTTP API
    if cfg["provider"] == "resend":
        if not cfg["resend_api_key"]:
            return False, "管理员尚未配置 Resend API Key，请先在 /admin 后台完成邮箱 API 配置。"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {cfg['resend_api_key']}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "from": f"{cfg['from_name']} <{cfg['from_email']}>",
                        "to": [to_email],
                        "subject": subject,
                        "html": html_body,
                    },
                )
                if resp.status_code >= 400:
                    detail = resp.text[:220]
                    if "not verified" in detail.lower() or resp.status_code == 403:
                        return (
                            False,
                            f"Resend 拒绝发送 ({resp.status_code})：{detail}。"
                            "（提示：若 Cloudflare 配的是 Brevo 域名记录，请将发信通道切为「Brevo HTTP API」；若要用 Resend，需在 Resend Domains 添加该域名并在 Cloudflare 填入 Resend 的 DKIM/SPF 记录。）",
                        )
                    return False, f"Resend 接口返回错误 ({resp.status_code}): {detail}"
                return True, "ok"
        except Exception as exc:
            return False, f"Resend 发送异常: {exc}"

    # 2. Brevo HTTP API (recommended when domain is verified on Brevo; works cleanly over HTTPS 443 on GCP)
    if cfg["provider"] == "brevo":
        if not cfg["brevo_api_key"]:
            return False, "管理员尚未配置 Brevo API Key，请先在 /admin 后台完成配置。"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.brevo.com/v3/smtp/email",
                    headers={
                        "api-key": cfg["brevo_api_key"],
                        "Content-Type": "application/json",
                        "Accept": "application/json",
                    },
                    json={
                        "sender": {"name": cfg["from_name"], "email": cfg["from_email"]},
                        "to": [{"email": to_email}],
                        "subject": subject,
                        "htmlContent": html_body,
                    },
                )
                if resp.status_code >= 400:
                    return False, f"Brevo 接口返回错误 ({resp.status_code}): {resp.text[:220]}"
                return True, "ok"
        except Exception as exc:
            return False, f"Brevo 发送异常: {exc}"

    # 3. Generic SMTP mode (587 STARTTLS / 465 SSL)
    if not (cfg["smtp_host"] and cfg["smtp_user"] and cfg["smtp_password"]):
        return False, "管理员尚未配置 SMTP 邮箱参数，请先在 /admin 后台完成配置。"

    try:
        port = int(cfg["smtp_port"] or "587")
        sender_addr = cfg["from_email"] or cfg["smtp_user"]
        msg = MIMEText(html_body, "html", "utf-8")
        msg["Subject"] = Header(subject, "utf-8")
        msg["From"] = formataddr((str(Header(cfg["from_name"], "utf-8")), sender_addr))
        msg["To"] = to_email

        if port == 465:
            with smtplib.SMTP_SSL(cfg["smtp_host"], port, timeout=15) as server:
                server.login(cfg["smtp_user"], cfg["smtp_password"])
                server.sendmail(sender_addr, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(cfg["smtp_host"], port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(cfg["smtp_user"], cfg["smtp_password"])
                server.sendmail(sender_addr, [to_email], msg.as_string())
        return True, "ok"
    except Exception as exc:
        return False, f"SMTP 发送失败: {exc}"
