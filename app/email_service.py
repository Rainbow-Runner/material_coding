import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional
from app.config import get_settings

logger = logging.getLogger(__name__)


def send_email(
    to: str,
    subject: str,
    body: str,
    html: Optional[str] = None,
) -> bool:
    """发送邮件通知"""
    settings = get_settings()
    if not settings.smtp_host or settings.smtp_host == "smtp.example.com":
        logger.warning("SMTP not configured, skipping email to %s: %s", to, subject)
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["From"] = settings.smtp_from
        msg["To"] = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain", "utf-8"))
        if html:
            msg.attach(MIMEText(html, "html", "utf-8"))

        with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as server:
            if settings.smtp_tls:
                server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)

        logger.info("Email sent to %s: %s", to, subject)
        return True
    except Exception as e:
        logger.error("Failed to send email to %s: %s", to, e)
        return False


def notify_task_assignment(
    to_email: str,
    recipient_name: str,
    item_code: str,
    item_description: str,
    task: str,
    from_role: str,
    comment: Optional[str] = None,
) -> bool:
    """通知用户有新的任务待处理"""
    subject = f"[物料编码] {item_code} 需要 {task}"
    body = f"""\
{recipient_name} 您好：

物料编码 {item_code} ({item_description}) 已流转到您所在的部门，
需要您处理以下任务：{task}

来自部门：{from_role}
{f"备注：{comment}" if comment else ""}

请登录系统查看并处理。
"""
    html = f"""\
<html><body>
<p>{recipient_name} 您好：</p>
<p>物料编码 <b>{item_code}</b> ({item_description}) 已流转到您所在的部门，需要您处理。</p>
<p><b>任务：</b>{task}</p>
<p><b>来自部门：</b>{from_role}</p>
{"<p><b>备注：</b>" + comment + "</p>" if comment else ""}
<hr>
<p style="color:#888;">请登录系统查看并处理。</p>
</body></html>"""
    return send_email(to=to_email, subject=subject, body=body, html=html)
