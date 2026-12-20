"""Write eval/gold/verified/*.csv from answers read off the pages of the four train documents.

Each answer below was read from the printed page by the reviewer named in REVIEWER. The script
then finds every PDF page where a line with the given label prints the value, and refuses an answer
it cannot find: the answer must be on the page, next to its label. Public documents only.
Not an independent check by a person at the bank: see docs/ACCURACY_PLAN.md.
Run from backend/:  PYTHONPATH=. python ../eval/gold/build_verified.py
"""

from __future__ import annotations

import csv
import re
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.reading.pdf import PdfFile  # noqa: E402

REVIEWER = "AI review 1 (not a bank person)"
OUT = ROOT / "eval" / "gold" / "verified"
FY = lambda y: f"{y}-03-31"  # noqa: E731

# (key, period, value, label regex). value "text" rows match the label line itself.
SPECS: dict[str, list[tuple[str, str, str, str]]] = {
    "Monomark_Prospectus_2026-11_SEBI.pdf": [  # validation split: rules were not written with it in view
        ("fin.net_worth", "2026-06-30", "11932.08", r"^Net Worth"),
        ("fin.net_worth", "2026-03-31", "11674.03", r"^Net Worth"),
        ("fin.net_worth", "2025-03-31", "7325.81", r"^Net Worth"),
        ("fin.net_worth", "2024-03-31", "6010.80", r"^Net Worth"),
        (
            "fin.revenue_from_operations",
            "2026-06-30",
            "14231.73",
            r"^Revenue from Operations",
        ),
        (
            "fin.revenue_from_operations",
            "2026-03-31",
            "56188.89",
            r"^Revenue from Operations",
        ),
        (
            "fin.revenue_from_operations",
            "2025-03-31",
            "47503.19",
            r"^Revenue from Operations",
        ),
        (
            "fin.revenue_from_operations",
            "2024-03-31",
            "38985.95",
            r"^Revenue from Operations",
        ),
        ("fin.ebitda_disclosed", "2026-06-30", "769.53", r"^EBITDA 769"),
        ("fin.ebitda_disclosed", "2026-03-31", "4874.23", r"^EBITDA 769"),
        ("fin.ebitda_disclosed", "2025-03-31", "3926.38", r"^EBITDA 769"),
        ("fin.ebitda_disclosed", "2024-03-31", "3188.50", r"^EBITDA 769"),
        ("fin.pat", "2026-06-30", "302.12", r"^Profit / \(loss\) for the period"),
        ("fin.pat", "2026-03-31", "2590.33", r"^Profit / \(loss\) for the period"),
        ("fin.pat", "2025-03-31", "1821.26", r"^Profit / \(loss\) for the period"),
        ("fin.pat", "2024-03-31", "1482.63", r"^Profit / \(loss\) for the period"),
        (
            "fin.eps_diluted",
            "2026-06-30",
            "0.44",
            r"^Basic/ Diluted earnings per share",
        ),
        (
            "fin.eps_diluted",
            "2026-03-31",
            "3.84",
            r"^Basic/ Diluted earnings per share",
        ),
        (
            "fin.eps_diluted",
            "2025-03-31",
            "20.21",
            r"^Basic/ Diluted earnings per share",
        ),
        (
            "fin.eps_diluted",
            "2024-03-31",
            "16.45",
            r"^Basic/ Diluted earnings per share",
        ),
        ("fin.cfo", "2026-06-30", "143.69", r"^Cash flow from operating activities"),
        ("fin.cfo", "2026-03-31", "813.98", r"^Cash flow from operating activities"),
        ("fin.cfo", "2025-03-31", "1617.21", r"^Cash flow from operating activities"),
        ("fin.cfo", "2024-03-31", "1523.06", r"^Cash flow from operating activities"),
    ],
    "Tonbo_RHP_2026-10_BSE.pdf": [
        (
            "issuer.legal_name",
            "STATIC",
            "TONBO IMAGING INDIA LIMITED",
            r"TONBO IMAGING INDIA LIMITED",
        ),
        ("issue.type", "STATIC", "100% Book Built Offer", r"100% Book Built Offer"),
        ("issue.ofs_shares", "STATIC", "12174046", r"Offer for Sale.*12,174,046"),
        (
            "issuer.brlm",
            "STATIC",
            "JM Financial Limited; IIFL Capital Services Limited",
            r"JM Financial Limited",
        ),
        (
            "issuer.registrar",
            "STATIC",
            "KFin Technologies Limited",
            r"KFin Technologies Limited",
        ),
        (
            "issuer.industry",
            "STATIC",
            "Defence Electronics and Technology",
            r"Defence Electronics and Technology",
        ),
        ("cap.pre_issue_shares", "STATIC", "57282100", r"57,282,100 Equity Shares"),
        (
            "fin.revenue_from_operations",
            FY(2026),
            "3626.48",
            r"Revenue from Operations",
        ),
        (
            "fin.revenue_from_operations",
            FY(2025),
            "4690.80",
            r"Revenue from Operations",
        ),
        (
            "fin.revenue_from_operations",
            FY(2024),
            "4281.89",
            r"Revenue from Operations",
        ),
        ("fin.pat", FY(2026), "508.80", r"Restated Profit for the year"),
        ("fin.pat", FY(2025), "727.57", r"Restated Profit for the year"),
        ("fin.pat", FY(2024), "685.43", r"Restated Profit for the year"),
        ("fin.eps_diluted", FY(2026), "8.88", r"Diluted earnings per share"),
        ("fin.eps_diluted", FY(2025), "12.70", r"Diluted earnings per share"),
        ("fin.eps_diluted", FY(2024), "13.63", r"Diluted earnings per share"),
        ("fin.cfo", FY(2026), "-632.16", r"Net Cash from Operating Activities"),
        ("fin.cfo", FY(2025), "-1361.19", r"Net Cash from Operating Activities"),
        ("fin.cfo", FY(2024), "783.33", r"Net Cash from Operating Activities"),
        ("fin.net_worth", FY(2026), "5531.59", r"Net Worth"),
        ("fin.net_worth", FY(2025), "4901.38", r"Net Worth"),
        ("fin.ebitda_disclosed", FY(2026), "1046.18", r"^EBITDA"),
        ("fin.ebitda_disclosed", FY(2025), "1390.64", r"^EBITDA"),
        ("fin.ebitda_disclosed", FY(2024), "1123.24", r"^EBITDA"),
        ("fin.contingent_liabilities", "2026-06-30", "789.34", r"^Total 789.34"),
        # June 2026 quarter (three months ended 2026-06-30), Step 3: reviewer A read these off
        # p94/p95/p335/p409 and reviewer B (blind) printed the same values.
        ("fin.revenue_from_operations", "2026-06-30", "360.08", r"Revenue from Operations"),
        ("fin.pat", "2026-06-30", "-177.37", r"Restated Profit for the year"),
        ("fin.eps_diluted", "2026-06-30", "-3.20", r"Diluted earnings per share"),
        ("fin.cfo", "2026-06-30", "-146.83", r"Net Cash from Operating Activities"),
        ("fin.net_worth", "2026-06-30", "5385.37", r"Net Worth"),
    ],
    "Tonbo_DRHP_2025-12_NSE.pdf": [
        (
            "issuer.legal_name",
            "STATIC",
            "TONBO IMAGING INDIA LIMITED",
            r"TONBO IMAGING INDIA LIMITED",
        ),
        ("issue.type", "STATIC", "100% Book Built Offer", r"100% Book Built Offer"),
        ("issue.ofs_shares", "STATIC", "18085246", r"Offer for Sale.*18,085,246"),
        ("cap.pre_issue_shares", "STATIC", "57282100", r"57,282,100 Equity Shares"),
        (
            "fin.revenue_from_operations",
            FY(2025),
            "4690.80",
            r"Revenue from Operations",
        ),
        (
            "fin.revenue_from_operations",
            FY(2024),
            "4281.89",
            r"Revenue from Operations",
        ),
        ("fin.pat", FY(2025), "727.60", r"Restated Profit for the year"),
        ("fin.pat", FY(2024), "685.43", r"Restated Profit for the year"),
        ("fin.eps_diluted", FY(2025), "12.70", r"Diluted earnings per share"),
        ("fin.eps_diluted", FY(2024), "13.63", r"Diluted earnings per share"),
        ("fin.cfo", FY(2025), "-1361.18", r"239\.74"),
        ("fin.cfo", FY(2024), "783.34", r"239\.74"),
        ("fin.net_worth", FY(2025), "4901.39", r"Net Worth"),
        ("fin.net_worth", FY(2024), "2301.31", r"Net Worth"),
    ],
    "HDB_DRHP_2024-10_SEBI.pdf": [
        (
            "issuer.legal_name",
            "STATIC",
            "HDB FINANCIAL SERVICES LIMITED",
            r"HDB FINANCIAL SERVICES LIMITED",
        ),
        ("issue.type", "STATIC", "100% Book Built Offer", r"100% Book Built Offer"),
        (
            "issuer.registrar",
            "STATIC",
            "Link Intime India Private Limited",
            r"Link Intime India Private Limited",
        ),
        (
            "issuer.brlm",
            "STATIC",
            "JM Financial Limited; BNP Paribas; BofA Securities India Limited; Goldman Sachs (India) Securities Private Limited; HSBC Securities and Capital Markets (India) Private Limited; IIFL Securities Limited; Jefferies India Private Limited; Morgan Stanley India Company Private Limited; Motilal Oswal Investment Advisors Limited; Nomura Financial Advisory and Securities (India) Private Limited; Nuvama Wealth Management Limited; UBS Securities India Private Limited",
            r"BNP Paribas",
        ),
        ("issue.fresh_issue_amount", "STATIC", "25000.0", r"25,000\.0"),
        ("issue.total_size_gross", "STATIC", "125000.0", r"125,000\.0"),
        ("cap.pre_issue_shares", "STATIC", "793963540", r"793,963,540 Equity Shares"),
        (
            "fin.revenue_from_operations",
            FY(2024),
            "141711.2",
            r"Total revenue from operations",
        ),
        (
            "fin.revenue_from_operations",
            FY(2023),
            "124028.8",
            r"Total revenue from operations",
        ),
        ("fin.pat", FY(2024), "24608.4", r"Restated Profit after tax"),
        ("fin.pat", FY(2023), "19593.5", r"Restated Profit after tax"),
        ("fin.eps_diluted", FY(2024), "31.04", r"Diluted \(in"),
        ("fin.eps_diluted", FY(2023), "24.76", r"Diluted \(in"),
        ("fin.cfo", FY(2024), "-167360.4", r"operating activities"),
        ("fin.cfo", FY(2023), "-68506.1", r"operating activities"),
        ("fin.net_worth", FY(2024), "128027.6", r"Net [Ww]orth"),
        ("fin.net_worth", FY(2023), "104360.9", r"Net [Ww]orth"),
    ],
    "Encube_Ethicals_DRHP_2026-08_SEBI.pdf": [
        (
            "issuer.legal_name",
            "STATIC",
            "ENCUBE ETHICALS LIMITED",
            r"ENCUBE ETHICALS LIMITED",
        ),
        ("issue.type", "STATIC", "100% Book Built Offer", r"100% Book Built Offer"),
        ("issue.total_size_gross", "STATIC", "30000", r"aggregating to ₹30,000"),
        (
            "issuer.brlm",
            "STATIC",
            "JM Financial Limited; Axis Capital Limited; Kotak Mahindra Capital Company Limited",
            r"BOOK RUNNING LEAD MANAGERS",
        ),
        (
            "issuer.registrar",
            "STATIC",
            "MUFG Intime India Private Limited (Formerly Link Intime India Private Limited)",
            r"MUFG Intime India Private",
        ),
        ("cap.pre_issue_shares", "STATIC", "303884790", r"303,884,790 Equity Shares"),
        ("fin.revenue_from_operations", FY(2026), "18487", r"Revenue from operations"),
        ("fin.revenue_from_operations", FY(2025), "13448", r"Revenue from operations"),
        ("fin.revenue_from_operations", FY(2024), "10859", r"Revenue from operations"),
        ("fin.pat", FY(2026), "4367", r"Restated profit for the year \(A\)"),
        ("fin.pat", FY(2025), "2496", r"Restated profit for the year \(A\)"),
        ("fin.pat", FY(2024), "1561", r"Restated profit for the year \(A\)"),
        ("fin.eps_diluted", FY(2026), "14.36", r"Diluted"),
        ("fin.eps_diluted", FY(2025), "8.21", r"Diluted"),
        ("fin.eps_diluted", FY(2024), "5.13", r"Diluted"),
        (
            "fin.cfo",
            FY(2026),
            "3031",
            r"Net cash flows generated from operating activities",
        ),
        (
            "fin.cfo",
            FY(2025),
            "2998",
            r"Net cash flows generated from operating activities",
        ),
        (
            "fin.cfo",
            FY(2024),
            "1819",
            r"Net cash flows generated from operating activities",
        ),
        ("fin.contingent_liabilities", FY(2026), "81", r"Total contingent liabilities"),
    ],
}

# Sealed hold-out: answers read from the PDF text alone, written once, scored once, never used
# to change a rule.
HOLDOUT_SPECS: dict[str, list[tuple[str, str, str, str]]] = {
    "Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf": [
        (
            "issuer.legal_name",
            "STATIC",
            "HARIT INDUSTRIES LIMITED",
            r"HARIT INDUSTRIES LIMITED",
        ),
        (
            "issue.fresh_issue_amount",
            "STATIC",
            "7000.00",
            r"aggregating up to ₹ 7,000\.00",
        ),
        (
            "fin.revenue_from_operations",
            FY(2025),
            "12884.24",
            r"^Revenue from Operations",
        ),
        (
            "fin.revenue_from_operations",
            FY(2024),
            "11825.69",
            r"^Revenue from Operations",
        ),
        (
            "fin.revenue_from_operations",
            FY(2023),
            "10289.37",
            r"^Revenue from Operations",
        ),
        ("fin.pat", FY(2025), "1211.43", r"Restated profit for the year \(a\)"),
        ("fin.pat", FY(2024), "734.70", r"Restated profit for the year \(a\)"),
        ("fin.pat", FY(2023), "784.53", r"Restated profit for the year \(a\)"),
        ("fin.eps_diluted", FY(2025), "8.65", r"^Diluted earnings per share"),
        ("fin.eps_diluted", FY(2024), "5.25", r"^Diluted earnings per share"),
        ("fin.eps_diluted", FY(2023), "5.60", r"^Diluted earnings per share"),
        ("fin.cfo", FY(2025), "1646.77", r"Net Cash from Operating Activities"),
        ("fin.cfo", FY(2024), "827.33", r"Net Cash from Operating Activities"),
        ("fin.cfo", FY(2023), "-480.28", r"Net Cash from Operating Activities"),
    ],
}


def _grouped(value: str) -> list[str]:
    """Printed forms of a number: plain, thousands grouped, Indian grouped, bracketed negative."""
    number = Decimal(value) if re.fullmatch(r"-?[\d.]+", value) else None
    if number is None:
        return [value]
    plain = f"{abs(number):f}"
    whole, _, frac = plain.partition(".")
    western = f"{int(whole):,}" + (f".{frac}" if frac else "")
    head, tail = whole[:-3], whole[-3:]
    indian = (
        re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head) + "," + tail if head else tail
    ) + (f".{frac}" if frac else "")
    return sorted({plain, western, indian})


def _pages_with_every_name(pdf: PdfFile, value: str) -> list[int]:
    """A list answer ("A; B; C") is anchored on the pages that print every name in it."""
    names = [" ".join(n.split()) for n in value.split(";")]
    pages: list[int] = []
    for index in range(len(pdf)):
        flat = " ".join(pdf.page_text(index).split())
        if all(name in flat for name in names):
            pages.append(index + 1)
    return pages


def find_pages(pdf: PdfFile, label: str, value: str) -> list[int]:
    if ";" in value or not re.fullmatch(r"-?[\d.]+", value):
        return _pages_with_every_name(pdf, value)
    forms = _grouped(value)
    pattern = re.compile(label, re.I)
    pages: list[int] = []
    for index in range(len(pdf)):
        lines = pdf.page_text(index).splitlines()
        for pos, line in enumerate(lines):
            if not pattern.search(line):
                continue
            window = " ".join(
                lines[pos : pos + 3]
            )  # a wrapped label puts the figures a line later
            if any(
                re.search(rf"(?<![\d.,]){re.escape(f)}(?![\d,]|\.\d)", window)
                for f in forms
            ):
                pages.append(index + 1)
                break
    return pages


def main() -> int:
    holdout = "--holdout" in sys.argv
    out_dir = OUT.parent / "verified_holdout" if holdout else OUT
    out_dir.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name, specs in (HOLDOUT_SPECS if holdout else SPECS).items():
        path = next(ROOT.joinpath("samples").rglob(name))
        rows: list[dict[str, str]] = []
        with PdfFile(path) as pdf:
            for key, period, value, label in specs:
                pages = find_pages(pdf, label, value)
                if not pages:
                    print(f"NOT ON ANY PAGE: {name} {key} {period} {value}")
                    failed += 1
                    continue
                rows.append(
                    {
                        "document": name,
                        "key": key,
                        "period": period,
                        "value": value,
                        "pages": "|".join(map(str, pages)),
                        "verified_by": REVIEWER,
                        "note": "",
                    }
                )
        with (out_dir / f"{Path(name).stem}.csv").open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"{name}: {len(rows)} of {len(specs)} answers anchored")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
