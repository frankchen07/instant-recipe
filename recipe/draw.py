from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from recipe.layout import Cell, layout
from recipe.schema import Recipe, Step

GREEN = "#12a02c"
INK = "#111111"
GREY = "#666666"
MARGIN, PAD, GAP = 36, 14, 60
LINE, BORDER = 3, 7
INGREDIENT_WIDTH, STEP_WIDTH = 520, 235

FONTS = Path(__file__).parent / "fonts"


def _font(style: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONTS / f"DejaVuSansCondensed{style}.ttf", size)


TITLE = _font("-Bold", 44)
BODY = _font("", 30)
BODY_GUESS = _font("-Oblique", 30)
ACTION = _font("-Bold", 30)
DETAIL = _font("", 26)
DETAIL_GUESS = _font("-Oblique", 26)
SMALL = _font("", 22)

Line = tuple[str, ImageFont.FreeTypeFont, str]


def vessel_label(recipe: Recipe, step: Step) -> str:
    """The pan for this step, or nothing if everything is already in it."""
    coming_from = [s.vessel for s in recipe.steps if s.id in step.inputs]
    if coming_from and all(v == step.vessel for v in coming_from):
        return ""
    return step.vessel


def number_label(index: int, total: int) -> str:
    """Says the charts are separate dishes when one source holds several."""
    return f"Recipe {index + 1} of {total}" if total > 1 else ""


def draw(recipes: list[Recipe]) -> bytes:
    charts = [_chart(r, number_label(i, len(recipes))) for i, r in enumerate(recipes)]
    guesses = any(
        x.guessed for r in recipes for x in [*r.ingredients, *r.steps, *(d for s in r.steps for d in s.details)]
    )
    footer = 50 if guesses else 0
    width = max(c.width for c in charts) + 2 * MARGIN
    height = sum(c.height for c in charts) + GAP * (len(charts) - 1) + 2 * MARGIN + footer

    page = Image.new("RGB", (width, height), "white")
    y = MARGIN
    for chart in charts:
        page.paste(chart, (MARGIN, y))
        y += chart.height + GAP
    if guesses:
        ImageDraw.Draw(page).text((MARGIN, height - MARGIN - 26), "~ = guessed, not in the source", GREY, DETAIL_GUESS)
    return _jpeg(page)


def draw_message(message: str) -> bytes:
    lines = [(t, BODY, INK) for t in _wrap(message, BODY, 800)]
    page = Image.new("RGB", (800 + 2 * MARGIN, _height(lines) + 4 * MARGIN), "white")
    _text(ImageDraw.Draw(page), lines, MARGIN, 2 * MARGIN)
    return _jpeg(page)


def _chart(recipe: Recipe, label: str) -> Image.Image:
    cells = layout(recipe)
    ingredients = {i.id: i for i in recipe.ingredients}
    steps = {s.id: s for s in recipe.steps}

    def lines_for(cell: Cell, width: int) -> list[Line]:
        room = width - 2 * PAD
        if cell.ref in ingredients:
            item = ingredients[cell.ref]
            return _styled(item.text, item.guessed, BODY, BODY_GUESS, room)
        if cell.ref in steps:
            step = steps[cell.ref]
            lines = _styled(step.action, step.guessed, ACTION, BODY_GUESS, room)
            for d in step.details:
                if step.guessed:  # the "~" on the action already covers the whole box
                    lines += [(t, DETAIL_GUESS, INK) for t in _wrap(d.text, DETAIL_GUESS, room)]
                else:
                    lines += _styled(d.text, d.guessed, DETAIL, DETAIL_GUESS, room)
            if label := vessel_label(recipe, step):
                lines += [(t, SMALL, GREEN) for t in _wrap(f"[{label}]", SMALL, room)]
            return lines
        return []

    columns = [0] * (1 + max(c.col for c in cells))
    for cell in cells:
        if cell.ref:
            limit = INGREDIENT_WIDTH if cell.col == 0 else STEP_WIDTH
            widest = max(font.getlength(t) for t, font, _ in lines_for(cell, limit))
            columns[cell.col] = max(columns[cell.col], int(widest) + 1 + 2 * PAD)

    rows = [0] * len(recipe.ingredients)
    for cell in sorted(cells, key=lambda c: c.rowspan):
        need = _height(lines_for(cell, columns[cell.col])) + 2 * PAD if cell.ref else 0
        short = need - sum(rows[cell.row:cell.row + cell.rowspan])
        for i in range(cell.rowspan):
            if short > 0:
                rows[cell.row + i] += -(-short // cell.rowspan)

    width = sum(columns)
    title = [(label, BODY, GREEN)] if label else []
    title += [(t, TITLE, INK) for t in _wrap(recipe.title, TITLE, width)]
    facts = " · ".join(x for x in (recipe.servings, recipe.time) if x)
    if facts:
        title += [(t, DETAIL, GREY) for t in _wrap(facts, DETAIL, width)]
    prep = [[(t, BODY, INK) for t in _wrap(p, BODY, width - 2 * PAD)] for p in recipe.prep]

    top = _height(title) + PAD
    prep_heights = [_height(p) + 2 * PAD for p in prep]
    height = top + sum(prep_heights) + sum(rows)
    image = Image.new("RGB", (width + BORDER, height + BORDER), "white")
    pen = ImageDraw.Draw(image)
    _text(pen, title, 0, 0)

    def box(x: int, y: int, w: int, h: int, line: int = LINE) -> None:
        o = BORDER // 2
        pen.rectangle((x + o - line // 2, y + o - line // 2, x + w + o + line // 2, y + h + o + line // 2), outline=GREEN, width=line)

    y = top
    for lines, h in zip(prep, prep_heights):
        box(0, y, width, h)
        _text(pen, lines, 0, y + PAD, center=width)
        y += h

    xs = [sum(columns[:i]) for i in range(len(columns) + 1)]
    ys = [y + sum(rows[:i]) for i in range(len(rows) + 1)]
    for cell in cells:
        x, cy = xs[cell.col], ys[cell.row]
        w, h = xs[cell.col + cell.colspan] - x, ys[cell.row + cell.rowspan] - cy
        box(x, cy, w, h)
        lines = lines_for(cell, columns[cell.col]) if cell.ref else []
        _text(pen, lines, x + (PAD if cell.col == 0 else 0), cy + (h - _height(lines)) // 2, center=w if cell.col else 0)
    box(0, top, width, height - top, BORDER)
    return image


def _styled(text: str, guessed: bool, font, guess_font, room: int) -> list[Line]:
    if guessed:
        first, *rest = _wrap(text, guess_font, room, indent=guess_font.getlength("~ "))
        return [(t, guess_font, INK) for t in (f"~ {first}", *rest)]
    return [(t, font, INK) for t in _wrap(text, font, room)]


def _wrap(text: str, font: ImageFont.FreeTypeFont, width: int, indent: float = 0) -> list[str]:
    lines = [""]

    def fits(line: str) -> bool:
        return font.getlength(line) <= width - (indent if len(lines) == 1 else 0)

    for word in text.split():
        joined = f"{lines[-1]} {word}".strip()
        if fits(joined):
            lines[-1] = joined
            continue
        if lines[-1]:
            lines.append("")
        for char in word:
            if lines[-1] and not fits(lines[-1] + char):
                lines.append("")
            lines[-1] += char
    return lines


def _line_height(font: ImageFont.FreeTypeFont) -> int:
    return round(font.size * 1.3)


def _height(lines: list[Line]) -> int:
    return sum(_line_height(font) for _, font, _ in lines)


def _text(pen: ImageDraw.ImageDraw, lines: list[Line], x: int, y: int, center: int = 0) -> None:
    for text, font, color in lines:
        offset = (center - font.getlength(text)) / 2 if center else 0
        pen.text((x + offset, y), text, color, font)
        y += _line_height(font)


def _jpeg(image: Image.Image) -> bytes:
    out = BytesIO()
    image.save(out, "JPEG", quality=90)
    return out.getvalue()
