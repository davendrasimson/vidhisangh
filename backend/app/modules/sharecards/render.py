"""Branded link-preview images (1200 × 630 JPEG) for shared pages: a section of a bare Act, a Supreme
Court headnote. WhatsApp, LinkedIn and X show the page's ``og:image``; until 22 Dec 2026 every page
pointed to one generic picture, so a shared Daily item looked the same as any other link.

The look follows ``/images/landing/og-feature.png``: the VidhiSangh blue gradient, the logo on a white
tile, a gold line saying what it is and the title in white. Fonts are the site's own (Inter; Tiro for
Devanagari), read from the .woff2 files beside this module.
"""

from __future__ import annotations

import io
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

_HERE = Path(__file__).parent
W, H = 1200, 630
PAD = 64
TEXT_W = W - 2 * PAD
GOLD = (245, 200, 110)
WHITE = (255, 255, 255)
SOFT = (222, 231, 252)
FOOTER = "Free for India's legal fraternity"
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")


@lru_cache(maxsize=32)
def _font(weight: int, size: int, devanagari: bool = False) -> ImageFont.FreeTypeFont:
    name = "tiro-devanagari-hindi-devanagari-400-normal" if devanagari else f"inter-latin-{weight}-normal"
    return ImageFont.truetype(str(_HERE / "fonts" / f"{name}.woff2"), size)


class _Face:
    """One weight and size, Inter for Latin words and Tiro for Devanagari ones: each .woff2 holds a
    single script, so a mixed heading ("धारा 103") is drawn word by word on a shared baseline."""

    def __init__(self, weight: int, size: int) -> None:
        self.size = size
        self.latin = _font(weight, size)
        self.deva = _font(400, size, True)
        self.space = self.latin.getlength(" ")
        self.ascent = self.latin.getmetrics()[0]

    def _pick(self, word: str) -> ImageFont.FreeTypeFont:
        return self.deva if _DEVANAGARI.search(word) else self.latin

    def length(self, text: str) -> float:
        words = text.split(" ")
        return sum(self._pick(w).getlength(w) for w in words) + self.space * (len(words) - 1)

    def draw(self, draw: ImageDraw.ImageDraw, x: float, top: float, text: str, fill: tuple[int, int, int]) -> None:
        for word in text.split(" "):
            draw.text((x, top + self.ascent), word, font=self._pick(word), fill=fill, anchor="ls")
            x += self._pick(word).getlength(word) + self.space


@lru_cache(maxsize=1)
def _background() -> Image.Image:
    """The blue gradient with the logo tile and the wordmark: the same for every card."""
    corners = Image.new("RGB", (2, 2))
    corners.putdata([(24, 66, 150), (36, 96, 206), (33, 93, 204), (66, 64, 190)])  # TL, TR, BL, BR
    img = corners.resize((W, H), Image.BILINEAR, box=(0.5, 0.5, 1.5, 1.5))
    draw = ImageDraw.Draw(img)
    tile = 72
    draw.rounded_rectangle((PAD, 48, PAD + tile, 48 + tile), radius=18, fill=WHITE)
    logo = Image.open(_HERE / "logo.png").convert("RGBA").resize((56, 56), Image.LANCZOS)
    img.paste(logo, (PAD + 8, 56), logo)
    draw.text((PAD + tile + 20, 48 + tile // 2), "VidhiSangh", font=_font(700, 38), fill=WHITE, anchor="lm")
    draw.line((PAD, H - 92, W - PAD, H - 92), fill=(120, 150, 225), width=2)
    draw.text((PAD, H - 50), "vidhisangh.com", font=_font(600, 28), fill=WHITE, anchor="lm")
    draw.text((W - PAD, H - 50), FOOTER, font=_font(400, 26), fill=SOFT, anchor="rm")
    return img


def _wrap(text: str, font: _Face, width: int) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if font.length(trial) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _clip(lines: list[str], most: int, font: _Face, width: int) -> list[str]:
    """At most `most` lines; a cut ends with an ellipsis that still fits the width."""
    if len(lines) <= most:
        return lines
    kept = lines[:most]
    last = kept[-1]
    while last and font.length(last + "…") > width:
        last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
    kept[-1] = last.rstrip(",;:—-– ") + "…"
    return kept


def _tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def card(kicker: str, title: str, excerpt: str = "") -> bytes:
    """One card: `kicker` in gold (what it is), `title` as large as fits in three lines, then as much of
    `excerpt` as fits above the footer."""
    kicker, title, excerpt = _tidy(kicker), _tidy(title), _tidy(excerpt)
    img = _background().copy()
    draw = ImageDraw.Draw(img)
    y = 168
    kfont = _Face(600, 30)
    if kicker:
        kfont.draw(draw, PAD, y, _clip(_wrap(kicker, kfont, TEXT_W), 1, kfont, TEXT_W)[0], GOLD)
    y += 56

    for size in (64, 58, 52, 46):
        tfont = _Face(700, size)
        lines = _wrap(title, tfont, TEXT_W)
        if len(lines) <= 3:
            break
    lines = _clip(lines, 3, tfont, TEXT_W)
    step = int(tfont.size * 1.18)
    for line in lines:
        tfont.draw(draw, PAD, y, line, WHITE)
        y += step

    if excerpt:
        efont = _Face(400, 30)
        estep = 42
        y += 18
        room = max(0, (H - 112 - y) // estep)
        for line in _clip(_wrap(excerpt, efont, TEXT_W), room, efont, TEXT_W) if room else []:
            efont.draw(draw, PAD, y, line, SOFT)
            y += estep

    out = io.BytesIO()
    img.save(out, "JPEG", quality=86, optimize=True, progressive=True)
    return out.getvalue()
