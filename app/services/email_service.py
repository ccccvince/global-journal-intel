import smtplib
import ssl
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
        key = cfg["resend_api_key"]
        if not key:
            return False, "管理员尚未配置 Resend API Key，请先在 /admin 后台完成邮箱 API 配置。"
        if key.startswith("re_re_"):
            return False, "检测到 Resend Key 开头重复填写了 `re_re_`，请删除多余的 `re_` 后重新粘贴原样 Key 并点击「保存邮箱配置」。"
        if key.startswith("xkeysib-") or key.startswith("xsmtpsib-"):
            return False, "当前填写的是 Brevo 密钥，但通道选成了 Resend API。请将发信通道切为「Brevo HTTP API」并重新填入该密钥保存。"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": f"Bearer {key}",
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
                    detail = resp.text[:240]
                    if "not verified" in detail.lower() or resp.status_code == 403:
                        return (
                            False,
                            f"Resend 拒绝发送 ({resp.status_code})：{detail}。"
                            "（原因：你的 Cloudflare 上配的是 Brevo 域名记录，尚未配置 Resend 的 DNS。建议直接切到「Brevo HTTP API」，或去 Resend Domains 添加该域名 DNS。）",
                        )
                    return False, f"Resend 接口返回错误 ({resp.status_code}): {detail}"
                return True, "ok"
        except Exception as exc:
            return False, f"Resend 发送异常: {exc}"

    # 2. Brevo HTTP API (recommended when domain is verified on Brevo; works cleanly over HTTPS 443 on GCP)
    if cfg["provider"] == "brevo":
        key = cfg["brevo_api_key"]
        if not key:
            return False, "管理员尚未配置 Brevo API Key，请先在 /admin 后台粘贴 xkeysib- 开头的 API Key 并点击「保存邮箱配置」。"
        if key.startswith("re_"):
            return False, "检测到密钥以 `re_` 开头（请不要手动加 `re_`，Brevo 的 API Key 原样以 `xkeysib-` 开头）。请直接原样粘贴 Brevo API Key 并点击「保存邮箱配置」。"
        if key.startswith("xsmtpsib-"):
            return False, "检测到填写的是 Brevo SMTP 密钥（`xsmtpsib-`）。若用「Brevo HTTP API」请改用 Brevo 后台 `API Keys` 标签页生成的 `xkeysib-` 密钥；或把发信通道切为「通用 SMTP」（服务器 smtp-relay.brevo.com，端口 587）。"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    "https://api.brevo.com/v3/smtp/email",
                    headers={
                        "api-key": key,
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
                    detail = resp.text[:260]
                    if "unrecognised ip" in detail.lower() or "unrecognized ip" in detail.lower():
                        return (
                            False,
                            f"Brevo 安全拦截 ({resp.status_code})：{detail}。"
                            "（解决方法：登录 Brevo 后台 -> Security -> Authorized IPs，将报错中提示的当前服务器出口 IP 加入白名单或关闭 IP 限制后重试。）",
                        )
                    return False, f"Brevo 接口返回错误 ({resp.status_code}): {detail}"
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

        tls_ctx = ssl.create_default_context()
        tls_ctx.check_hostname = True
        tls_ctx.verify_mode = ssl.CERT_REQUIRED
        if port == 465:
            with smtplib.SMTP_SSL(cfg["smtp_host"], port, timeout=15, context=tls_ctx) as server:
                server.login(cfg["smtp_user"], cfg["smtp_password"])
                server.sendmail(sender_addr, [to_email], msg.as_string())
        else:
            with smtplib.SMTP(cfg["smtp_host"], port, timeout=15) as server:
                server.ehlo()
                server.starttls(context=tls_ctx)
                server.ehlo()
                server.login(cfg["smtp_user"], cfg["smtp_password"])
                server.sendmail(sender_addr, [to_email], msg.as_string())
        return True, "ok"
    except Exception as exc:
        return False, f"SMTP 发送失败: {exc}"
