"""Synthetic word layouts for table-reader tests (no PDF needed)."""

from __future__ import annotations

from app.reading.types import Word

CW = 4.0  # character width in points
LH = 8.0  # line height
PITCH = 11.0
EDGES = (350.0, 420.0, 490.0, 560.0)


def w(text: str, x1: float, top: float, *, x0: float | None = None) -> Word:
    left = x0 if x0 is not None else x1 - CW * len(text)
    return Word(text=text, x0=left, x1=x1, top=top, bottom=top + LH)


def label_words(label: str, top: float, x0: float = 60.0) -> list[Word]:
    out, x = [], x0
    for token in label.split():
        out.append(w(token, x + CW * len(token), top, x0=x))
        x += CW * len(token) + CW
    return out


def row(top: float, label: str, values: list[str], edges: tuple[float, ...] = EDGES) -> list[Word]:
    words = label_words(label, top) if label else []
    words += [
        w(v, e, top)
        for v, e in zip(
            values,
            edges[-len(values) :] if len(values) < len(edges) else edges,
            strict=False,
        )
    ]
    return words


def header(top: float) -> list[Word]:
    return [
        *label_words("Particulars", top + 2 * PITCH),
        *label_words("For the year ended March 31,", top, x0=434.0),
        w("2026", EDGES[1], top + PITCH),
        w("2025", EDGES[2], top + PITCH),
        w("2024", EDGES[3], top + PITCH),
        *label_words("For the three", top, x0=300.0),
        *label_words("months ended", top + PITCH, x0=300.0),
        *label_words("June 30, 2026", top + 2 * PITCH, x0=300.0),
    ]


def statement(top: float = 100.0, with_header: bool = True) -> list[Word]:
    words: list[Word] = []
    y = top
    if with_header:
        words += header(y)
        y += 4 * PITCH
    rows = [
        ("Revenue from Operations", ["360.08", "3,626.48", "4,690.80", "4,281.89"]),
        ("Other Income", ["13.16", "72.91", "53.10", "37.07"]),
        ("Total Income", ["373.24", "3,699.39", "4,743.90", "4,318.96"]),
        ("Changes in Inventories", ["(610.32)", "119.69", "(106.98)", "66.55"]),
        ("Exceptional items", ["-", "-", "7.76", "4.05"]),
    ]
    for label, values in rows:
        words += row(y, label, values)
        y += PITCH
    return words
