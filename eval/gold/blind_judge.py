"""Reviewer B for answer keys (ADR-0056): a blind second key writer on LLM_MODEL_JUDGE.

Reviewer B gets only page text from the public offer document (pypdfium2, chosen by keyword) and
writes its own values. It never sees the reader's output, the AI fallback reader's prompt, or
reviewer A's spec. Its answers are stored as JSON under eval/gold/judge_<set>/<stem>.json, with the
cost. eval/gold/key_agreement.py then compares A and B; a key row counts only when both agree and
the builder anchors the value on its page. AI review (two independent reviewers), not a bank person.

Run from backend/:
    PYTHONPATH=. python ../eval/gold/blind_judge.py --set w7 --env-file D:/aura-ipo/.env STEM [STEM...]
The API key is read only by the provider from the environment; it is never printed or stored.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import pypdfium2 as pdfium

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "backend"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from app.config import load_dotenv_if_present  # noqa: E402
from app.llm.contracts import DataLabel, LLMRequest, ResultMode, Role  # noqa: E402
from app.llm.factory import router_from_env  # noqa: E402

JUDGE_PROMPT_VERSION = "key_judge.v1"
PAGES_PER_FIELD = 4
FIELDS = {
    "issuer.legal_name": ("Full legal name of the issuer company as printed on the cover", r"\blimited\b"),
    "issue.fresh_shares": ("Number of equity shares offered in the fresh issue (cover page)", r"fresh\s+issue"),
    "issue.ofs_shares": ("Total number of equity shares offered for sale (cover page)", r"offer\s+for\s+sale"),
    "fin.revenue_from_operations": ("Revenue from operations, every period shown", r"revenue\s+from\s+operations"),
    "fin.pat": ("Restated profit after tax / profit for the year or period, every period", r"profit.{0,25}(?:after\s+tax|for\s+the)"),
    "fin.eps_diluted": ("Diluted earnings per equity share, every period", r"diluted"),
    "fin.net_worth": ("Net worth (an explicit 'Net Worth' row if printed), every date", r"net\s*worth|total\s+equity"),
    "fin.cfo": ("Net cash from / (used in) operating activities, every period", r"operating\s+activities"),
    "fin.contingent_liabilities": ("Total contingent liabilities, every date", r"contingent\s+liabilit"),
}
SYSTEM = (
    "You are an independent checker building an answer key from an Indian IPO offer document. "
    "Read only the pages given. For the requested item, write every value you can see printed, "
    "with its period end date, exactly as printed. Do not calculate or convert. If the item is "
    "not printed on these pages, return no rows. Answer as JSON: "
    '{"rows":[{"period_end":"YYYY-MM-DD or STATIC","value":"as printed","unit":"as printed in the '
    'heading","page":<page number from the marker>,"label":"row label as printed"}]}'
)


def _texts(pdf: Path) -> list[str]:
    doc = pdfium.PdfDocument(str(pdf))
    out = []
    for i in range(len(doc)):
        page = doc[i].get_textpage()
        try:
            out.append(page.get_text_bounded())
        finally:
            page.close()
    doc.close()
    return out


def _pages(texts: list[str], pattern: str, static: bool) -> list[int]:
    rx = re.compile(pattern, re.I)
    scores = {}
    for i, text in enumerate(texts):
        hits = sum(1 for ln in text.split("\n") if rx.search(ln) and re.search(r"\d[\d,]*\.?\d*", ln))
        if hits:
            scores[i] = hits + (5 if static and i < 15 else 0)
    return sorted(scores, key=lambda i: (-scores[i], i))[:PAGES_PER_FIELD]


def judge_document(pdf: Path, router) -> dict:
    texts = _texts(pdf)
    answers: dict[str, list] = {}
    cost = Decimal("0")
    for key, (meaning, pattern) in FIELDS.items():
        static = not key.startswith("fin.")
        pages = _pages(texts, pattern, static) if key != "issuer.legal_name" else [0]
        if not pages:
            answers[key] = []
            continue
        body = "\n".join(f"### PAGE {i + 1}\n{texts[i]}" for i in pages)
        request = LLMRequest(
            role=Role.JUDGE,
            prompt_key="eval.key_judge",
            prompt_version=JUDGE_PROMPT_VERSION,
            system=SYSTEM,
            user=f"Item: {key} - {meaning}\n\n{body}",
            label=DataLabel.PUBLIC,
            temperature=0.0,
        )
        before = router.budget.daily_spent
        result = router.call(request)
        cost += router.budget.daily_spent - before
        rows = []
        if result.mode is ResultMode.MODEL and result.text:
            try:
                rows = list(json.loads(result.text).get("rows", []))
            except (ValueError, AttributeError):
                rows = []
        answers[key] = rows
        print(f"{pdf.stem} {key}: {len(rows)} rows ({result.mode.value})", flush=True)
    return {
        "document": pdf.name,
        "reviewer": "Reviewer B: LLM_MODEL_JUDGE, blind (page text only)",
        "prompt_version": JUDGE_PROMPT_VERSION,
        "cost_usd": str(cost),
        "answers": answers,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--set", required=True)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("stems", nargs="+")
    args = parser.parse_args()
    load_dotenv_if_present(args.env_file)
    router = router_from_env(Role.JUDGE)
    out_dir = ROOT / "eval" / "gold" / f"judge_{args.set}"
    out_dir.mkdir(parents=True, exist_ok=True)
    for stem in args.stems:
        target = out_dir / f"{stem}.json"
        if target.exists():
            print(f"have {target.name} (not asked again)")
            continue
        pdf = next(ROOT.joinpath("samples").rglob(stem + ".pdf"))
        target.write_text(json.dumps(judge_document(pdf, router), indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
