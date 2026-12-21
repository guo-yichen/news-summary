"""Envía el briefing diario por Gmail SMTP."""

import re
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText


def send_email(
    summary_text: str,
    date: str,
    smtp_user: str,
    smtp_password: str,
    to_address: str,
    language: str = "es",
) -> None:
    title_map = {
        "es": f"Briefing {date}",
        "en": f"Daily AI Summary {date}",
    }
    subject = title_map.get(language, f"Briefing {date}")

    # Admite varios destinatarios separados por comas
    recipients = [addr.strip() for addr in to_address.split(",") if addr.strip()]

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = ", ".join(recipients)

    # Versión en texto plano
    msg.attach(MIMEText(summary_text, "plain", "utf-8"))

    # Versión HTML: conversión mínima de títulos, negritas y enlaces Markdown
    # para que se lea bien en el móvil
    html_body = summary_text
    html_body = re.sub(r"^### (.+)$", r"<h3>\1</h3>", html_body, flags=re.MULTILINE)
    html_body = re.sub(r"^## (.+)$", r"<h2>\1</h2>", html_body, flags=re.MULTILINE)
    html_body = re.sub(r"^# (.+)$", r"<h1>\1</h1>", html_body, flags=re.MULTILINE)
    html_body = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html_body)
    # Enlaces [texto](url) → <a href>
    html_body = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2" style="color:#1a73e8">\1</a>', html_body)
    html_body = html_body.replace("\n", "<br>\n")
    html_body = f"<html><body style='font-family:sans-serif;max-width:800px;margin:auto;padding:20px'>{html_body}</body></html>"
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(smtp_user, smtp_password)
        server.sendmail(smtp_user, recipients, msg.as_bytes())
