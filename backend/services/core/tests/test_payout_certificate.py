"""출금 보상 인증서(PNG)와 첨부 메일(SES SendRawEmail). DB·AWS 없이 돈다."""

import asyncio
import io
from datetime import date, datetime, timezone
from decimal import Decimal
from email import message_from_bytes, policy

import pytest
from PIL import Image

from app.jobs.payout import CERTIFICATE_IMG
from app.services import email_templates, payout_certificate as pc
from app.services.email import SesEmailSender
from app.services.email_templates import APPEND_HTML_VAR, EmailAttachment


def test_labels():
    assert pc.amount_label(Decimal("2000")) == "$2,000"
    assert pc.amount_label(Decimal("1234.5")) == "$1,234.50"
    assert pc.amount_label(Decimal("99.999")) == "$99.99"
    assert pc.date_label(datetime(2026, 12, 20, 23, 59, tzinfo=timezone.utc)) == "December 20, 2026"
    assert pc.date_label(date(2026, 9, 3)) == "September 3, 2026"
    assert pc.name_label("  Kildong   hong ") == "KILDONG HONG"


@pytest.mark.parametrize("name", ["Kildong Hong", "José Müller-Lüdenscheidt", "홍길동", "A" * 80])
def test_render_png(name):
    cert = pc.render(name, Decimal("123456.78"), date(2026, 12, 20))
    png = Image.open(io.BytesIO(cert.png))
    assert (png.format, png.size) == ("PNG", (1426, 1103))
    preview = Image.open(io.BytesIO(cert.preview_jpeg))
    assert (preview.format, preview.width) == ("JPEG", 1000)
    assert len(cert.png) < 3 * 1024 * 1024


def test_render_rejects_unsupported_name():
    with pytest.raises(pc.CertificateNameError):
        pc.render("山田 太郎", 100, date(2026, 1, 1))
    with pytest.raises(pc.CertificateNameError):
        pc.render("  ", 100, date(2026, 1, 1))


def test_certificate_image_appended_unless_template_uses_it():
    variables = {
        "user_name": "Kildong Hong", "mt4_login": 1, "amount": "2,000.00", "processed_at": "-", "payout_id": 7,
        "certificate_image": CERTIFICATE_IMG, APPEND_HTML_VAR: CERTIFICATE_IMG,
    }
    mail = email_templates.render_default("payout_approved", "en", variables)
    assert mail.html.count("cid:payout-certificate") == 1
    placed = email_templates.build("s", "<p>a</p>{{ certificate_image }}<p>b</p>", "en", variables)
    assert placed.html.count("cid:payout-certificate") == 1
    assert placed.html.index("cid:payout-certificate") < placed.html.index("<p>b</p>")


class FakeSes:
    def __init__(self) -> None:
        self.raw: list[dict] = []
        self.plain: list[dict] = []

    def send_email(self, **params):
        self.plain.append(params)
        return {"MessageId": "plain-id"}

    def send_raw_email(self, **params):
        self.raw.append(params)
        return {"MessageId": "raw-id"}


def test_ses_raw_email_with_attachment(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "email_from_address", "noreply@altosfunding.com")
    cert = pc.render("Kildong Hong", Decimal("2000"), date(2026, 12, 20))
    mail = email_templates.build("[Altos Funding] 지급 완료", "<p>완료</p>{{ certificate_image }}", "ko",
                                 {"certificate_image": CERTIFICATE_IMG})
    mail = email_templates.RenderedEmail(mail.subject, mail.html, mail.text, attachments=(
        EmailAttachment(pc.FILENAME, cert.png, "image/png"),
        EmailAttachment("certificate-preview.jpg", cert.preview_jpeg, "image/jpeg", content_id=pc.CONTENT_ID),
    ))
    fake = FakeSes()
    assert asyncio.run(SesEmailSender(client=fake).send("user@example.com", mail, "payout_approved")) == "raw-id"
    assert fake.plain == []
    params = fake.raw[0]
    assert params["Destinations"] == ["user@example.com"]
    assert params["Tags"] == [{"Name": "kind", "Value": "payout_approved"}]

    msg = message_from_bytes(params["RawMessage"]["Data"], policy=policy.default)
    assert msg["Subject"] == "[Altos Funding] 지급 완료"
    assert msg.get_content_type() == "multipart/mixed"
    attachments = list(msg.iter_attachments())
    assert [(a.get_filename(), a.get_content_type()) for a in attachments] == [(pc.FILENAME, "image/png")]
    assert attachments[0].get_content() == cert.png
    alternative = msg.get_payload()[0]
    assert alternative.get_content_type() == "multipart/alternative"
    related = alternative.get_payload()[1]
    assert related.get_content_type() == "multipart/related"
    inline = related.get_payload()[1]
    assert (inline["Content-ID"], inline.get_content_disposition()) == (f"<{pc.CONTENT_ID}>", "inline")
    html = msg.get_body(("html",)).get_content()
    assert "cid:payout-certificate" in html and "완료" in html
    assert "완료" in msg.get_body(("plain",)).get_content()


def test_ses_without_attachment_uses_send_email(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "email_from_address", "noreply@altosfunding.com")
    fake = FakeSes()
    mail = email_templates.render_default("password_reset", "en", {"reset_url": "https://x/r?t=1", "expiry_minutes": 30})
    asyncio.run(SesEmailSender(client=fake).send("user@example.com", mail, "password_reset"))
    assert (len(fake.plain), len(fake.raw)) == (1, 0)
