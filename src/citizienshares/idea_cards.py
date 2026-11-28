"""Render shareable artwork for a published village idea."""

import lzma
from collections.abc import Callable
from functools import cache, lru_cache
from io import BytesIO
from itertools import groupby
from pathlib import Path
from unicodedata import bidirectional, normalize

from arabic_reshaper import ArabicReshaper  # type: ignore[import-untyped]
from bidi import get_base_level, get_display  # type: ignore[import-untyped]
from PIL import Image, ImageDraw, ImageFont, ImageOps

ART = Path(__file__).with_name("card_art")
CARD_SIZES = {"landscape": (1200, 630), "square": (1080, 1080), "story": (1080, 1920)}
PAPER = "#F8F4E9"
PINE = "#194D43"
CLAY = "#A3462D"
ARABIC = ArabicReshaper(configuration={"delete_harakat": False, "shift_harakat_position": True})


def _font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(ART / "dm-sans.ttf", size, layout_engine=ImageFont.Layout.BASIC)
    font.set_variation_by_axes([min(size, 40), weight])
    return font


@cache
def _fallback_data() -> bytes:
    return lzma.decompress((ART / "unifont-ex.ttf.xz").read_bytes())


@cache
def _probe_font() -> ImageFont.FreeTypeFont:
    return _font(32, 670)


@lru_cache(maxsize=2048)
def _has_brand_glyph(char: str) -> bool:
    font = _probe_font()
    return bytes(font.getmask(char)) != bytes(font.getmask("\uffff"))


@lru_cache(maxsize=3)
def _background(format_name: str) -> tuple[Image.Image, Image.Image, tuple[int, int, int, int]]:
    width, height = CARD_SIZES[format_name]
    card = Image.new("RGB", (width, height), PAPER)
    # Stories leave room above the masthead for the platform's own controls.
    margin, masthead_y, art_y = {
        "landscape": (60, 58, 382),
        "square": (72, 88, 600),
        "story": (80, 266, 1030),
    }[format_name]
    with Image.open(ART / "village-panorama.webp") as panorama:
        crop = ImageOps.fit(panorama, (width, height - art_y), Image.Resampling.LANCZOS)
        card.paste(crop, (0, art_y))
    draw = ImageDraw.Draw(card)
    mark_size = 56 if format_name == "landscape" else 68
    with Image.open(ART / "mark.png") as original:
        mark = original.resize((mark_size, mark_size), Image.Resampling.LANCZOS)
        card.paste(mark, (margin, masthead_y - mark_size // 2), mark)
    brand_font = _font(mark_size // 2, 720)
    draw.text(
        (margin + mark_size + mark_size // 4, masthead_y),
        "CitizenShares",
        font=brand_font,
        fill=PINE,
        anchor="lm",
    )
    draw.text(
        (width - margin, masthead_y),
        "Village idea",
        font=_font(mark_size // 2 - 2, 620),
        fill=CLAY,
        anchor="rm",
    )
    rule_y = masthead_y + mark_size // 2 + 14
    draw.line((margin, rule_y, width - margin, rule_y), fill="#B8C5B9", width=2)
    # Reuse the illustration's palette across titles for small link-preview PNGs.
    colors = card.quantize(colors=240).getpalette()
    assert colors is not None
    palette = Image.new("P", (1, 1))
    title_shades = [
        round(paper + (pine - paper) * level / 15)
        for level in range(16)
        for paper, pine in zip((248, 244, 233), (25, 77, 67), strict=True)
    ]
    palette.putpalette(colors[: 240 * 3] + title_shades)
    return card, palette, (margin, rule_y + 20, width - margin, art_y - 24)


def _wrap(title: str, measure: Callable[[str], float], width: int) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in title.split():
        candidate = f"{line} {word}" if line else word
        if measure(candidate) <= width:
            line = candidate
            continue
        if line:
            lines.append(line)
        line = ""
        # Also wrap unspaced titles, including long place names.
        for letter in word:
            if line and measure(line + letter) > width:
                lines.append(line)
                line = ""
            line += letter
    lines.append(line)
    if len(lines) > 1 and " " not in lines[-1]:
        previous, _, word = lines[-2].rpartition(" ")
        last = f"{word} {lines[-1]}"
        if previous and measure(last) < measure(lines[-2]):
            lines[-2:] = [previous, last]
    return lines


def _title_mask(title: str, size: int, width: int, direction: str | None) -> Image.Image:
    brand = _font(size, 670)
    fonts = {True: brand}
    if direction or not all(map(_has_brand_glyph, title)):
        fonts[False] = ImageFont.truetype(
            BytesIO(_fallback_data()), size, layout_engine=ImageFont.Layout.BASIC
        )

    def runs(text: str) -> list[tuple[str, ImageFont.FreeTypeFont]]:
        # Some Pillow wheels lack libraqm. Order whole lines before splitting by font.
        if direction:
            text = get_display(ARABIC.reshape(text), base_dir=direction)
        return [("".join(chars), fonts[key]) for key, chars in groupby(text, _has_brand_glyph)]

    def measure(text: str) -> float:
        return sum(font.getlength(part) for part, font in runs(text))

    lines = _wrap(title, measure, width)
    leading = round(size * 1.1)
    mask = Image.new("L", (width + size * 2, len(lines) * leading + size * 2))
    draw = ImageDraw.Draw(mask)
    for index, line in enumerate(lines):
        x = size + width - measure(line) if direction == "R" else float(size)
        for part, font in runs(line):
            draw.text(
                (x, size + index * leading),
                part,
                fill=255,
                font=font,
                anchor="ls",
                stroke_width=0 if font is brand else max(1, size // 72),
            )
            x += font.getlength(part)
    bounds = mask.getbbox()
    return mask.crop(bounds) if bounds else Image.new("L", (1, 1))


def render_idea_card(title: str, format_name: str) -> bytes:
    """Return a PNG in one of the published CARD_SIZES."""
    template, palette, (left, top, right, bottom) = _background(format_name)
    card = template.copy()
    title = normalize("NFC", title)
    direction = None
    if any(bidirectional(char) in {"AL", "R"} for char in title):
        direction = "R" if get_base_level(title) else "L"
    initial_size = {"landscape": 82, "square": 98, "story": 116}[format_name]
    for size in range(initial_size, 25, -4):
        mask = _title_mask(title, size, right - left, direction)
        if mask.width <= right - left and mask.height <= bottom - top:
            break
    y = top + (bottom - top - mask.height) // 2
    x = right - mask.width if direction == "R" else left
    card.paste(PINE, (x, y, x + mask.width, y + mask.height), mask)
    output = BytesIO()
    card.quantize(palette=palette, dither=Image.Dither.NONE).save(output, format="PNG")
    return output.getvalue()
