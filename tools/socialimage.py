"""Generated social (Open Graph) images, 1200x630 (PROJECT_PLAN.md section 9.8)."""

import hashlib
import json
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

CANVAS_W, CANVAS_H = 1200, 630
MARGIN = 36
CARD_W, CARD_H = 255, 340
MAX_CARDS = 8
DECK_SPAN = 1092

CREAM = (245, 238, 219)
BRICK_RED = (138, 59, 34)
DARK_BROWN = (74, 46, 26)
WHITE = (255, 255, 255)

FONT_PATH = os.path.join(os.path.dirname(__file__), "fonts", "DejaVuSerif-Bold.ttf")


def _load_font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default()


def _dashed_rounded_rect(draw, box, color, width=3, dash=10, gap=6, radius=14):
    x0, y0, x1, y1 = box
    x = x0 + radius
    while x < x1 - radius:
        draw.line([(x, y0), (min(x + dash, x1 - radius), y0)], fill=color, width=width)
        draw.line([(x, y1), (min(x + dash, x1 - radius), y1)], fill=color, width=width)
        x += dash + gap
    y = y0 + radius
    while y < y1 - radius:
        draw.line([(x0, y), (x0, min(y + dash, y1 - radius))], fill=color, width=width)
        draw.line([(x1, y), (x1, min(y + dash, y1 - radius))], fill=color, width=width)
        y += dash + gap


def _build_card(src_path):
    inner_w = CARD_W - 16
    inner_h = int(round(inner_w * 4 / 3))
    photo = Image.open(src_path).convert("RGB").resize((inner_w, inner_h), Image.LANCZOS)
    card = Image.new("RGB", (CARD_W, CARD_H), CREAM)
    draw = ImageDraw.Draw(card)
    offset = ((CARD_W - inner_w) // 2, (CARD_H - inner_h) // 2)
    card.paste(photo, offset)
    draw.rounded_rectangle([1, 1, CARD_W - 2, CARD_H - 2], radius=14, outline=DARK_BROWN, width=3)
    return card


def _placeholder_card():
    card = Image.new("RGB", (CARD_W, CARD_H), CREAM)
    draw = ImageDraw.Draw(card)
    _dashed_rounded_rect(draw, [1, 1, CARD_W - 2, CARD_H - 2], DARK_BROWN)
    plus_font = _load_font(72)
    draw.text((CARD_W / 2, CARD_H / 2 - 30), "+", font=plus_font, fill=DARK_BROWN, anchor="mm")
    label_font = _load_font(22)
    draw.text((CARD_W / 2, CARD_H / 2 + 50), "Portrait wanted", font=label_font, fill=DARK_BROWN, anchor="mm")
    return card


def _with_shadow(card):
    """Return an RGBA image: a soft drop shadow behind the card."""
    padding = 16
    canvas = Image.new("RGBA", (card.width + padding, card.height + padding), (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [6, 8, 6 + card.width - 1, 8 + card.height - 1], radius=14, fill=(0, 0, 0, 90)
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(4))
    canvas.alpha_composite(shadow)
    canvas.alpha_composite(card.convert("RGBA"), (0, 0))
    return canvas


def _layout_positions(n):
    """Top-left x, y and rotation angle for each card (section 9.8 row rules)."""
    y = MARGIN
    if n <= 0:
        return []
    if n <= 4:
        total_w = n * CARD_W + (n - 1) * 24
        start_x = (CANVAS_W - total_w) / 2
        return [(start_x + i * (CARD_W + 24), y, 0) for i in range(n)]
    capped = min(n, MAX_CARDS)
    start_x = (CANVAS_W - DECK_SPAN) / 2
    step = (DECK_SPAN - CARD_W) / (capped - 1)
    return [(start_x + i * step, y, -2 if i % 2 == 0 else 2) for i in range(capped)]


def _fit_text(draw, text, max_width, start_size, min_size=36):
    size = start_size
    font = _load_font(size)
    while size > min_size:
        font = _load_font(size)
        if draw.textlength(text, font=font) <= max_width:
            return font, [text]
        size -= 2
    if draw.textlength(text, font=font) <= max_width:
        return font, [text]
    words = text.split()
    if len(words) < 2:
        return font, [text]
    mid = len(words) // 2
    return font, [" ".join(words[:mid]), " ".join(words[mid:])]


def render(cards_sources, line1_text, line2_text, out_path):
    """cards_sources: ordered list of source PNG paths (already in draw order, last on top)."""
    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), CREAM)
    draw = ImageDraw.Draw(canvas)
    n = len(cards_sources)

    if n == 0:
        card = _placeholder_card()
        canvas.paste(card, (int((CANVAS_W - CARD_W) / 2), MARGIN))
    else:
        capped_sources = cards_sources[:MAX_CARDS]
        positions = _layout_positions(n)
        for src, (x, y, angle) in zip(capped_sources, positions):
            card = _build_card(src)
            layer = _with_shadow(card)
            if angle:
                layer = layer.rotate(angle, expand=True, resample=Image.BICUBIC)
            paste_x = int(x) - (layer.width - CARD_W) // 2
            paste_y = int(y) - (layer.height - CARD_H) // 2
            canvas.paste(layer, (paste_x, paste_y), layer)
        if n > MAX_CARDS:
            last_x, last_y, _ = positions[-1]
            bx, by = int(last_x + CARD_W - 40), int(last_y + 4)
            draw.ellipse([bx, by, bx + 56, by + 56], fill=BRICK_RED)
            badge_font = _load_font(24)
            draw.text((bx + 28, by + 28), f"+{n - MAX_CARDS}", font=badge_font, fill=WHITE, anchor="mm")

    content_width = CANVAS_W - 2 * MARGIN - 80
    font1, lines1 = _fit_text(draw, line1_text, content_width, 64, 36)
    y_text = 418
    line_height = font1.size + 10
    if len(lines1) == 1:
        y_text = 430
    for line in lines1:
        draw.text((CANVAS_W / 2, y_text), line, font=font1, fill=DARK_BROWN, anchor="mm")
        y_text += line_height

    font2 = _load_font(30)
    draw.text((CANVAS_W / 2, y_text + 18), line2_text, font=font2, fill=DARK_BROWN, anchor="mm")

    strip_h = 30
    draw.rectangle([0, CANVAS_H - strip_h, CANVAS_W, CANVAS_H], fill=BRICK_RED)
    font3 = _load_font(18)
    draw.text(
        (CANVAS_W / 2, CANVAS_H - strip_h / 2),
        "Free · Creative Commons CC0 · ccsaints",
        font=font3,
        fill=CREAM,
        anchor="mm",
    )

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    canvas.save(out_path, "JPEG", quality=85)


def input_hash(line1_text, line2_text, cards_sources):
    h = hashlib.sha256()
    h.update(line1_text.encode("utf-8"))
    h.update(b"\0")
    h.update(line2_text.encode("utf-8"))
    for src in cards_sources:
        h.update(b"\0")
        h.update(src.encode("utf-8"))
        h.update(str(os.path.getmtime(src)).encode("utf-8"))
    return h.hexdigest()


def render_cached(cache, cache_key, cards_sources, line1_text, line2_text, out_path):
    """Skip regenerating when the inputs hash is unchanged (speed-up only)."""
    digest = input_hash(line1_text, line2_text, cards_sources)
    if cache.get(cache_key) == digest and os.path.isfile(out_path):
        return False
    render(cards_sources, line1_text, line2_text, out_path)
    cache[cache_key] = digest
    return True


def load_cache(path):
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_cache(path, cache):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cache, f, indent=2, sort_keys=True)
