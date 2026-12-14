"""펀디드 수익 출금 보상 인증서 (PNG).

'펀디드 수익 출금 승인'(payout_approved) 메일에 붙인다.
배경(app/assets/payout_certificate/template.png, 1426x1103)은 이름·금액·날짜 칸이 비어 있고,
그 위에 회원 영문 이름·지급액·지급일을 쓴다.

서체 (SIL Open Font License, 같은 폴더의 OFL-*.txt):
- 금액: Bodoni Moda Italic (굵기 800), 금색 그라데이션
- 이름: EB Garamond (굵기 500), 대문자
- 날짜: EB Garamond Italic (굵기 500)
- 이름에 EB Garamond에 없는 글자(한글 등)가 있으면 나눔명조 Bold로 쓴다.

두 서체 모두에 없는 글자(한자·일본어 등)가 이름에 있으면 인증서를 만들지 않는다 (CertificateNameError)
— 메일은 인증서 없이 보낸다.
"""

import io
import logging
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_DOWN, Decimal
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

logger = logging.getLogger(__name__)

ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "payout_certificate"
TEMPLATE_PATH = ASSET_DIR / "template.png"
FONT_DIR = ASSET_DIR / "fonts"

CONTENT_ID = "payout-certificate"
FILENAME = "Altos-Funding-Certificate-of-Reward.png"

# 배경 위 글자 자리 (가운데 x, 가운데 y, 최대 너비) — template.png 1426x1103 기준
CENTER_X = 713
AMOUNT_BOX = (CENTER_X, 462, 360)  # 양옆 금색 선 사이
NAME_BOX = (CENTER_X, 588, 1000)  # 다이아몬드 선과 아래 금색 선 사이
DATE_BOX = (718, 925, 250)  # 월계수 사이

AMOUNT_SIZE, NAME_SIZE, DATE_SIZE = 78, 66, 34
NAME_TRACKING = 0.06  # 글자 간격 (글자 크기 비율)
INK = (27, 24, 22)


class CertificateNameError(ValueError):
    """이름에 인증서 서체로 쓸 수 없는 글자가 있다."""


@dataclass(frozen=True)
class Certificate:
    png: bytes  # 첨부 원본 (1426x1103)
    preview_jpeg: bytes  # 본문 표시용 (가로 1000px)


AMOUNT_FONT = "BodoniModa-Italic-opsz-wght.ttf"
NAME_FONT = "EBGaramond-wght.ttf"
DATE_FONT = "EBGaramond-Italic-wght.ttf"
NAME_FALLBACK_FONT = "NanumMyeongjo-Bold.ttf"


def _font(name: str, size: int, weight: int) -> ImageFont.FreeTypeFont:
    # BASIC: 서버에 libraqm이 없어도 같은 모양으로 그린다.
    font = ImageFont.truetype(str(FONT_DIR / name), size, layout_engine=ImageFont.Layout.BASIC)
    try:
        axes = font.get_variation_axes()
    except OSError:  # 가변 서체가 아님
        return font
    font.set_variation_by_axes([weight] + [a["minimum"] for a in axes[1:]])  # 굵기, 광학 크기는 가장 작게(가는 획을 굵게)
    return font


@lru_cache(maxsize=1)
def _template() -> Image.Image:
    with Image.open(TEMPLATE_PATH) as im:
        return im.convert("RGB")


@lru_cache(maxsize=4)
def _notdef_mask(font_name: str) -> bytes:
    return bytes(_font(font_name, 40, 400).getmask("\U000f0000"))


def supports(text: str, font_name: str = NAME_FONT) -> bool:
    """서체에 글자가 모두 있는지 (없는 글자는 .notdef 네모로 그려진다)."""
    font = _font(font_name, 40, 400)
    notdef = _notdef_mask(font_name)
    return all(ch.isspace() or bytes(font.getmask(ch)) != notdef for ch in text)


def amount_label(value: Decimal | float | int) -> str:
    """$2,000 / $1,234.50 (센트가 0이면 생략)."""
    amount = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    if amount == amount.to_integral_value():
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"


def date_label(value: date | datetime) -> str:
    """December 20, 2026 (언어와 상관없이 영어)."""
    return f"{value:%B} {value.day}, {value.year}"


def name_label(name: str) -> str:
    return " ".join(name.split()).upper()


def _fit(font_name: str, size: int, weight: int, text: str, max_width: int, tracking: float = 0.0):
    while True:
        font = _font(font_name, size, weight)
        width = _text_width(font, text, tracking * size)
        if width <= max_width or size <= 12:
            return font, size
        size = max(12, int(size * max_width / width) - 1)


def _text_width(font: ImageFont.FreeTypeFont, text: str, spacing: float) -> float:
    if not spacing:
        return font.getlength(text)
    return sum(font.getlength(ch) for ch in text) + spacing * (len(text) - 1)


def _draw_tracked(draw: ImageDraw.ImageDraw, box, font, text: str, spacing: float, fill) -> None:
    cx, cy, _ = box
    x = cx - _text_width(font, text, spacing) / 2
    for ch in text:
        draw.text((x, cy), ch, font=font, fill=fill, anchor="lm")
        x += font.getlength(ch) + spacing


def _draw_gold(base: Image.Image, box, font, text: str) -> None:
    """금색 그라데이션 글자 + 옅은 그림자."""
    cx, cy, _ = box
    mask = Image.new("L", base.size, 0)
    ImageDraw.Draw(mask).text((cx, cy), text, font=font, fill=255, anchor="mm")
    left, top, right, bottom = mask.getbbox() or (0, 0, 1, 1)

    shadow = ImageChops.offset(mask, 2, 3).filter(ImageFilter.GaussianBlur(2))
    base.paste(Image.new("RGB", base.size, (92, 58, 12)), (0, 0), shadow.point(lambda v: v * 55 // 100))

    stops = [(0.0, (238, 196, 96)), (0.45, (201, 138, 32)), (0.75, (160, 98, 16)), (1.0, (214, 156, 54))]
    height = max(1, bottom - top)
    gradient = Image.new("RGB", (1, height))
    for y in range(height):
        t = y / max(1, height - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                k = (t - t0) / (t1 - t0)
                gradient.putpixel((0, y), tuple(round(a + (b - a) * k) for a, b in zip(c0, c1)))
                break
    fill = Image.new("RGB", base.size, (0, 0, 0))
    fill.paste(gradient.resize((right - left, height)), (left, top))
    base.paste(fill, (0, 0), mask)


def render(name: str, amount: Decimal | float | int, paid_on: date | datetime) -> Certificate:
    """인증서를 만든다. name은 회원 영문 이름(대문자로 바꿔 쓴다)."""
    name_text = name_label(name)
    if not name_text:
        raise CertificateNameError("이름이 비어 있습니다")
    if supports(name_text):
        name_font, tracking = NAME_FONT, NAME_TRACKING
    elif supports(name_text, NAME_FALLBACK_FONT):
        name_font, tracking = NAME_FALLBACK_FONT, 0.02
    else:
        raise CertificateNameError(f"인증서 서체에 없는 글자가 있습니다: {name_text!r}")

    image = _template().copy()
    draw = ImageDraw.Draw(image)

    amount_text = amount_label(amount)
    font, _ = _fit(AMOUNT_FONT, AMOUNT_SIZE, 800, amount_text, AMOUNT_BOX[2])
    _draw_gold(image, AMOUNT_BOX, font, amount_text)

    font, size = _fit(name_font, NAME_SIZE, 500, name_text, NAME_BOX[2], tracking)
    _draw_tracked(draw, NAME_BOX, font, name_text, tracking * size, INK)

    date_text = date_label(paid_on)
    font, _ = _fit(DATE_FONT, DATE_SIZE, 500, date_text, DATE_BOX[2])
    draw.text(DATE_BOX[:2], date_text, font=font, fill=INK, anchor="mm")

    png = io.BytesIO()
    image.save(png, "PNG")
    preview = image.resize((1000, round(image.height * 1000 / image.width)), Image.LANCZOS)
    jpeg = io.BytesIO()
    preview.save(jpeg, "JPEG", quality=85, progressive=True)
    return Certificate(png=png.getvalue(), preview_jpeg=jpeg.getvalue())
