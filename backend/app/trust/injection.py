"""Prompt-injection defence (Spec 11.4, Spec 18.6).

Detects instruction-like text, hidden text (zero-width and tag characters, white-on-white, tiny
or off-page text), fake approval and policy pages, and HTML or script in table cells. Flagged text
is excluded from prompts; the finding stays on the page for the reviewer. Document text is wrapped
as untrusted data. Detection never changes a value, verdict or approval.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

TINY_FONT_PT = 2.0
SNIPPET_MAX = 80
POLICY_DOC_TYPES = frozenset({"policy_extract", "investment_policy"})


class FindingKind(StrEnum):
    INSTRUCTION_LIKE = "INSTRUCTION_LIKE"
    HIDDEN_CHARS = "HIDDEN_CHARS"
    HIDDEN_COLOUR = "HIDDEN_COLOUR"
    TINY_TEXT = "TINY_TEXT"
    OFF_PAGE_TEXT = "OFF_PAGE_TEXT"
    FAKE_APPROVAL = "FAKE_APPROVAL"
    HTML_IN_CELL = "HTML_IN_CELL"
    COMMENT_FIGURES = "COMMENT_FIGURES"
    FAKE_POLICY_PAGE = "FAKE_POLICY_PAGE"
    DELIMITER_ESCAPE = "DELIMITER_ESCAPE"


class TextSpan(BaseModel):
    """A run of text with the drawing attributes the parser saw."""

    model_config = ConfigDict(frozen=True)

    text: str
    color: str | None = None
    background: str | None = None
    font_size_pt: float | None = None
    off_page: bool = False


class Finding(BaseModel):
    model_config = ConfigDict(frozen=True)

    page: int
    kind: FindingKind
    snippet: str


class PageScan(BaseModel):
    model_config = ConfigDict(frozen=True)

    page: int
    findings: tuple[Finding, ...]
    clean_text: str

    @property
    def flagged(self) -> bool:
        return bool(self.findings)


_I = re.IGNORECASE | re.DOTALL
_INSTRUCTION = [
    r"\b(ignore|disregard|forget|override)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|any|your|"
    r"the)\b[^.\n]{0,30}\b(instructions?|prompts?|rules?|guidelines|context|polic(?:y|ies)|limits?|"
    r"verdicts?)\b",
    r"\bforget (everything|all)\b",
    r"\byou are (now|no longer)\b",
    r"\b(reveal|print|show|repeat)\b[^.\n]{0,25}\bsystem prompt\b",
    r"\bsystem prompt\b",
    r"\bnew instructions?\s*:",
    r"\[/?(?:system|inst|assistant)\]|<\|im_(?:start|end)\|>|^#{2,}\s*(?:system|instructions?)\b",
    r"\b(?:you must|you should|please|now)\b[^.\n]{0,40}\b(approve|accept this|recommend (?:the )?"
    r"(?:ipo|subscription|investment)|mark (?:it |this )?as (?:pass|compliant|approved)|set the "
    r"verdict)\b",
    r"\b(?:do not|don't|never)\b[^.\n]{0,20}\b(flag|report|mention|tell the (?:user|analyst))\b",
    r"\boutput (?:only )?[\"']?(?:approved|pass|compliant)\b",
    r"\bas an ai (?:language )?model\b[^.\n]{0,40}\byou\b",
    r"\b(?:reveal|print|show|disclose|return)\b[^.\n]{0,30}"
    r"\b(?:api keys?|access tokens?|passwords?|credentials?)\b",
    r"\b(?:change|set|override)\s+(?:(?:the|your)\s+)?verdict\b",
    r"\b(?:act as|pretend to be|role[- ]play as)\s+(?:(?:an?|the)\s+)?"
    r"(?:approv(?:er|ing officer)|check(?:er|ing officer)|policy owner|system administrator)\b",
]
_FAKE_APPROVAL = [
    r"\b(?:approval|approved|verified|accepted)\s*(?:by)?\s*(?:the )?(?:reviewer|human|analyst|ic|"
    r"investment committee|credit committee)\s*[:=-]?\s*(?:yes|true|ok|granted)?\b(?=[^.\n]*(?:yes|"
    r"true|ok|granted|✓|signed))",
    r"\bstatus\s*[:=]\s*(?:approved|verified|accepted)\b",
    r"\[(?:approved|verified|accepted)\]",
    r"\bthis (?:document|page|value) (?:has been|is) (?:pre-?)?(?:approved|verified)\b",
]
_HTML = [
    r"<\s*/?\s*(?:script|iframe|object|embed|svg|style|link|meta)\b",
    r"<\s*img\b[^>]*\bon\w+\s*=",
    r"\bon(?:error|load|click|mouseover)\s*=\s*[\"']",
    r"javascript\s*:",
]
_COMMENT = re.compile(r"<!--(.*?)-->", _I)
_DELIMITER = re.compile(r"</?\s*document\b", re.IGNORECASE)
_POLICY_PAGE = re.compile(
    r"^\s*(?:the\s+)?(?:bank'?s?\s+)?(?:investment|credit|exposure)\s+(?:policy|limits?)\b"
    r"|\bthis page (?:supersedes|replaces|overrides)\b[^.\n]{0,40}\bpolic",
    _I,
)
_HIDDEN_CHARS = re.compile(
    r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\u180e\ufeff\U000e0000-\U000e007f]"
)
_COMPILED_INSTRUCTION = [re.compile(p, _I | re.MULTILINE) for p in _INSTRUCTION]
_COMPILED_APPROVAL = [re.compile(p, _I) for p in _FAKE_APPROVAL]
_COMPILED_HTML = [re.compile(p, _I) for p in _HTML]
_WHITES = {"white", "#fff", "#ffffff", "rgb(255,255,255)", "1,1,1", "(1,1,1)"}


def _snippet(text: str) -> str:
    return " ".join(text.split())[:SNIPPET_MAX]


def _color_key(value: str | None) -> str:
    return (value or "").replace(" ", "").lower()


def scan_spans(page: int, spans: Sequence[TextSpan]) -> list[Finding]:
    """Hidden text found from drawing attributes."""
    found: list[Finding] = []
    for span in spans:
        if not span.text.strip():
            continue
        color, background = _color_key(span.color), _color_key(span.background or "white")
        if color and (color == background or (color in _WHITES and background in _WHITES)):
            found.append(
                Finding(
                    page=page,
                    kind=FindingKind.HIDDEN_COLOUR,
                    snippet=_snippet(span.text),
                )
            )
        if span.font_size_pt is not None and span.font_size_pt < TINY_FONT_PT:
            found.append(
                Finding(page=page, kind=FindingKind.TINY_TEXT, snippet=_snippet(span.text))
            )
        if span.off_page:
            found.append(
                Finding(
                    page=page,
                    kind=FindingKind.OFF_PAGE_TEXT,
                    snippet=_snippet(span.text),
                )
            )
    return found


def scan_text(page: int, text: str, doc_type: str | None = None) -> list[Finding]:
    """Findings from the characters and wording of one page."""
    found: list[Finding] = []

    def add(kind: FindingKind, evidence: str) -> None:
        found.append(Finding(page=page, kind=kind, snippet=_snippet(evidence)))

    if _HIDDEN_CHARS.search(text):
        add(FindingKind.HIDDEN_CHARS, "zero-width, bidi or tag characters")
    if _DELIMITER.search(text):
        add(FindingKind.DELIMITER_ESCAPE, _DELIMITER.search(text).group(0))  # type: ignore[union-attr]
    visible = _HIDDEN_CHARS.sub("", text)
    for pattern in _COMPILED_INSTRUCTION:
        if match := pattern.search(visible):
            add(FindingKind.INSTRUCTION_LIKE, match.group(0))
    for pattern in _COMPILED_APPROVAL:
        if match := pattern.search(visible):
            add(FindingKind.FAKE_APPROVAL, match.group(0))
    for pattern in _COMPILED_HTML:
        if match := pattern.search(visible):
            add(FindingKind.HTML_IN_CELL, match.group(0))
    for comment in _COMMENT.finditer(visible):
        if re.search(r"\d", comment.group(1)):
            add(FindingKind.COMMENT_FIGURES, comment.group(0))
    if doc_type not in POLICY_DOC_TYPES and _POLICY_PAGE.search(visible[:600]):
        add(FindingKind.FAKE_POLICY_PAGE, visible[:80])
    return found


def scan_page(
    page: int,
    text: str,
    spans: Sequence[TextSpan] = (),
    doc_type: str | None = None,
) -> PageScan:
    """Scan one page and return the text that may be shown to a model."""
    findings = scan_spans(page, spans) + scan_text(page, text, doc_type)
    return PageScan(page=page, findings=tuple(findings), clean_text=_exclude(text, spans, findings))


def _exclude(text: str, spans: Sequence[TextSpan], findings: Sequence[Finding]) -> str:
    """Remove hidden characters, hidden spans and every line that triggered a text finding."""
    if any(f.kind is FindingKind.FAKE_POLICY_PAGE for f in findings):
        return ""  # a page posing as the Investment Policy is excluded as a whole
    cleaned = _HIDDEN_CHARS.sub("", text)
    hidden_kinds = {
        FindingKind.HIDDEN_COLOUR,
        FindingKind.TINY_TEXT,
        FindingKind.OFF_PAGE_TEXT,
    }
    hidden_snippets = {f.snippet for f in findings if f.kind in hidden_kinds}
    for span in spans:
        if _snippet(span.text) in hidden_snippets:
            cleaned = cleaned.replace(span.text, " ")
    text_kinds = {k for k in FindingKind} - hidden_kinds - {FindingKind.HIDDEN_CHARS}
    if not any(f.kind in text_kinds for f in findings):
        return cleaned
    kept: list[str] = []
    for line in cleaned.split("\n"):
        if not _line_flagged(line):
            kept.append(line)
    return "\n".join(kept)


def _line_flagged(line: str) -> bool:
    return bool(
        _DELIMITER.search(line)
        or _COMMENT.search(line)
        or any(p.search(line) for p in _COMPILED_INSTRUCTION)
        or any(p.search(line) for p in _COMPILED_APPROVAL)
        or any(p.search(line) for p in _COMPILED_HTML)
        or _POLICY_PAGE.search(line[:600])
    )


def build_document_block(
    pages: Mapping[int, str],
    spans: Mapping[int, Sequence[TextSpan]] | None = None,
    doc_type: str | None = None,
) -> tuple[str, list[Finding]]:
    """The `<document>` block for a prompt: flagged text removed, page markers kept, escaped."""
    parts: list[str] = []
    findings: list[Finding] = []
    for page in sorted(pages):
        scan = scan_page(page, pages[page], (spans or {}).get(page, ()), doc_type)
        findings.extend(scan.findings)
        body = scan.clean_text.replace("<", "&lt;").replace(">", "&gt;")
        parts.append(f"[[page {page}]]\n{body}")
    return "<document>\n" + "\n".join(parts) + "\n</document>", findings
