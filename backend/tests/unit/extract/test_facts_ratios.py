"""T4: RoNW, RoE and NAV per period from printed text (SYNTHETIC numbers in the printed shapes).

Two layouts: one row per period (date, value, weight) and one row per ratio with a column per
period under a "Particulars" header. A period is never guessed: a header with a different number
of dates than values gives nothing.
"""

from __future__ import annotations

import pytest
from app.extract.facts_common import Fact
from app.extract.facts_ratios import extract_ratio_facts

ROW_PER_PERIOD = """2. Quantitative Factors
(d) Return on Net Worth (“RoNW”)
Financial Year/ period ended RoNW (%)# Weight#
June 30, 2026 (3.25)*-
March 31, 2026 9.75 3
March 31, 2025 20.20 2
Weighted Average 20.40
#As certified by an auditor on October 10, 2026.
(e) Net Asset Value (“NAV”) per Equity Share, as adjusted for change in capital
Particulars Amount (₹)
As on June 30, 2026 94.01
As on March 31, 2026 96.57
After the completion of the Offer
- At the Floor Price [●]*
"""

METRIC_ROW = """Summary of financial information
Particulars As at and for 
the six months 
period ended 
September 30, 
2024
As at and for 
the Financial 
Year ended 
March 31, 
2024
Return on Equity (“RoE”)(iii) (%) 16.39 19.55
Net Asset Value per Equity Share(iv) (in ₹) 187.4 173.2
Total borrowings(v) 826,811.0 743,306.7
"""


def by_key(facts: list[Fact]) -> dict[str, Fact]:
    return {f.key: f for f in facts}


@pytest.mark.unit
def test_row_per_period_layout_reads_each_period_and_the_negative_in_brackets() -> None:
    facts = by_key(extract_ratio_facts([ROW_PER_PERIOD]))
    assert facts["ratio.ronw_disclosed[2026-06-30]"].value == "-3.25"
    assert facts["ratio.ronw_disclosed[2026-03-31]"].value == "9.75"
    assert facts["ratio.ronw_disclosed[2025-03-31]"].value == "20.20"
    assert facts["ratio.nav_per_share_disclosed[2026-06-30]"].value == "94.01"
    assert facts["ratio.nav_per_share_disclosed[2026-03-31]"].value == "96.57"


@pytest.mark.unit
def test_weighted_average_and_unrelated_rows_are_not_periods() -> None:
    keys = set(by_key(extract_ratio_facts([ROW_PER_PERIOD])))
    assert not any("weighted" in k.lower() for k in keys)
    assert len(keys) == 5  # three RoNW periods and two NAV periods; the [●] offer rows are skipped


@pytest.mark.unit
def test_metric_row_layout_takes_periods_from_the_particulars_header() -> None:
    facts = by_key(extract_ratio_facts([METRIC_ROW]))
    assert facts["ratio.roe_disclosed[2024-09-30]"].value == "16.39"
    assert facts["ratio.roe_disclosed[2024-03-31]"].value == "19.55"
    assert facts["ratio.nav_per_share_disclosed[2024-09-30]"].value == "187.4"
    assert facts["ratio.nav_per_share_disclosed[2024-03-31]"].value == "173.2"
    assert not any(k.startswith("ratio.total_borrowings") for k in facts)


@pytest.mark.unit
def test_header_with_a_different_number_of_dates_gives_nothing() -> None:
    text = METRIC_ROW.replace("March 31, \n2024", "")  # one date, two values
    assert extract_ratio_facts([text]) == []


@pytest.mark.unit
def test_blank_value_is_not_disclosed_never_a_number() -> None:
    page = "(e) Net Asset Value (“NAV”) per Equity Share\nAs on March 31, 2026 [●]\n"
    (fact,) = extract_ratio_facts([page])
    assert (fact.value, fact.status) == (None, "NOT_DISCLOSED")


@pytest.mark.unit
def test_page_without_ratios_gives_nothing() -> None:
    assert extract_ratio_facts(["Nothing printed here, 12 March 2026."]) == []
