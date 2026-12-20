"""Named peer P/E on harder table layouts (SYNTHETIC names; geometry modelled on real DRHP tables).

Causes covered: a P/E heading wrapped over two lines next to a face value column; names centred
against their figures with a "Listed peers" label line; a name word split over two lines; a
"Company" word in running text to the right of a P/E heading; an issuer row with no P/E figure.
"""

from __future__ import annotations

from app.extract.facts_peers import peer_pe_facts
from app.reading.types import Word


def w(text: str, x0: float, x1: float, top: float) -> Word:
    return Word(text=text, x0=x0, x1=x1, top=top, bottom=top + 8.0)


def _pe(words: list[Word]) -> dict[str, str | None]:
    return {f.key: f.value for f in peer_pe_facts(words, 3)}


def _wrapped_heading_table() -> list[Word]:
    """P/E heading over two lines; face value figures sit just left of the P/E column."""
    return [
        w("Name", 95, 117, 153), w("of", 129, 137, 153), w("Standalone/", 172, 217, 153),
        w("Face", 296, 314, 153), w("P/E", 334, 348, 153), w("P/B", 380, 394, 153),
        w("Company", 95, 132, 163), w("Consolidated", 172, 222, 163),
        w("Value", 296, 318, 163), w("ratio(2)^", 334, 365, 163), w("ratio(3)^", 380, 411, 163),
        # issuer row: P/E not applicable
        w("Issuer", 95, 120, 247), w("Consolidated", 174, 222, 247), w("10", 314, 324, 247),
        w("NA", 356, 369, 247), w("NA", 402, 415, 247),
        w("Services", 95, 125, 257), w("Limited#", 127, 159, 257),
        w("Listed", 95, 119, 268), w("peers*", 121, 146, 268),
        # centred names: figures on the middle line of each name block
        w("Alpha", 95, 114, 279), w("Finance", 132, 161, 279), w("Consolidated", 172, 219, 279),
        w("2", 319, 323, 284), w("29.8", 353, 369, 284), w("5.7", 404, 415, 284),
        w("Limited", 95, 123, 290),
        w("Beta", 95, 131, 300), w("Consolidated", 172, 219, 300),
        w("10", 314, 324, 306), w("36.2", 353, 369, 306), w("4.7", 404, 415, 306),
        w("Finance", 95, 123, 311), w("Limited", 125, 154, 311),
        w("Gamma", 95, 130, 343), w("&", 154, 161, 343), w("Consolidated", 172, 219, 343),
        w("Gamma", 95, 130, 353),
        w("2", 319, 323, 358), w("17.8", 353, 369, 358), w("1.7", 404, 415, 358),
        w("Financial", 95, 128, 363), w("Services", 130, 161, 363),
        w("Limited", 95, 123, 374),
    ]  # fmt: skip


def test_a_wrapped_pe_heading_reads_its_own_column_not_the_face_value() -> None:
    got = _pe(_wrapped_heading_table())
    assert got == {
        "peer.alpha_finance_limited.pe": "29.8",
        "peer.beta_finance_limited.pe": "36.2",
        "peer.gamma_gamma_financial_services_limited.pe": "17.8",
    }


def _centred_names_table() -> list[Word]:
    """Names centred on their figures; a closing price column overlaps the P/E heading's reach."""
    return [
        w("Name", 61, 83, 394), w("of", 85, 93, 394), w("Standalone", 118, 161, 394),
        w("P/E", 323, 337, 394), w("ratio", 339, 357, 394), w("RoNW", 481, 508, 394),
        w("company", 66, 101, 404), w("(x)", 335, 345, 404), w("(%)", 487, 502, 404),
        w("[●]^", 344, 359, 440),
        w("Our", 57, 71, 441), w("Company", 73, 108, 441), w("Consolidated", 118, 166, 441),
        w("Listed", 57, 79, 452), w("industry", 82, 112, 452), w("peers", 114, 134, 452),
        w("Delta", 57, 69, 463), w("Remedies", 71, 101, 463),
        w("Laboratories", 57, 103, 473), w("Consolidated", 118, 166, 473),
        w("22.79", 338, 359, 473), w("11.75%", 485, 513, 473),
        w("1,147.60", 284, 316, 478),
        w("Limited", 57, 85, 483),
        w("Epsilon", 57, 93, 578),
        w("Pharmaceutica", 57, 110, 589), w("Consolidated", 118, 166, 589),
        w("46.30", 338, 359, 589), w("14.07%", 485, 513, 589),
        w("2,233.30", 284, 316, 594),
        w("ls", 57, 63, 599), w("Limited", 65, 94, 599),
        w("Zeta", 57, 97, 694),
        w("Consolidated", 118, 166, 710), w("NA", 346, 359, 710), w("(1.26)%", 483, 513, 710),
        w("Pharma", 57, 84, 715), w("1,621.75", 284, 316, 715),
        w("Limited", 57, 85, 725),
    ]  # fmt: skip


def test_centred_names_are_joined_and_the_closing_price_is_not_a_pe() -> None:
    got = _pe(_centred_names_table())
    assert got == {
        "peer.delta_remedies_laboratories_limited.pe": "22.79",
        "peer.epsilon_pharmaceuticals_limited.pe": "46.30",
    }


def test_one_line_names_with_a_peer_group_label_and_an_ltd_name() -> None:
    words = [
        w("Name", 78, 103, 75), w("of", 105, 113, 75), w("the", 116, 129, 75),
        w("Company", 132, 173, 75), w("Face", 223, 243, 75), w("NAV", 438, 458, 75),
        w("P/E", 492, 507, 75),
        w("as", 492, 501, 87), w("on", 524, 534, 87),
        w("March", 492, 520, 99), w("11,", 522, 534, 99), w("2026", 492, 512, 111),
        w("Eta", 78, 101, 159), w("Mills", 104, 147, 159), w("Limited", 149, 183, 159),
        w("10", 256, 266, 159), w("27.96", 458, 481, 159), w("[●]*", 517, 534, 159),
        w("Peer", 78, 97, 172), w("Group", 99, 127, 172),
        w("Theta", 78, 101, 184), w("Exports", 104, 138, 184), w("Limited", 140, 174, 184),
        w("10", 256, 266, 184), w("103.26", 453, 481, 184), w("11.02", 512, 534, 184),
        w("Iota", 78, 133, 197), w("Weaves", 135, 158, 197), w("Ltd.", 160, 178, 197),
        w("(India)", 181, 210, 197),
        w("5", 261, 266, 197), w("161.66", 453, 481, 197), w("12.94", 512, 534, 197),
        w("Kappa", 78, 102, 209), w("Fabrics", 104, 167, 209), w("Limited", 169, 203, 209),
        w("10", 256, 266, 209), w("12.17", 458, 481, 209), w("16.80", 512, 534, 209),
        w("Notes:", 72, 98, 234), w("Fiscal", 108, 133, 342), w("2025", 512, 532, 342),
    ]  # fmt: skip
    assert _pe(words) == {
        "peer.theta_exports_limited.pe": "11.02",
        "peer.iota_weaves_ltd_india.pe": "12.94",
        "peer.kappa_fabrics_limited.pe": "16.80",
    }


def test_company_in_running_text_right_of_pe_is_not_a_table_heading() -> None:
    words = [
        w("As", 72, 83, 302), w("derived", 86, 116, 302), w("of", 337, 345, 302),
        w("our", 347, 361, 302), w("Company:", 363, 405, 302),
        w("Particulars", 75, 122, 327), w("P/E", 326, 341, 327), w("at", 344, 352, 327),
        w("Based", 75, 99, 363), w("on", 106, 116, 363), w("[●]", 417, 429, 363),
        w("Draft", 464, 486, 558), w("page", 379, 399, 558), w("no.", 402, 414, 558),
        w("137", 330, 344, 558), w("of", 436, 443, 558),
        w("to", 72, 80, 388), w("be", 89, 99, 388), w("based", 253, 276, 400),
        w("average", 72, 103, 448), w("3", 330, 336, 448),
    ]  # fmt: skip
    assert _pe(words) == {}


def _page(names_and_pe: list[tuple[str, str]]) -> list[Word]:
    words = [
        w("Name", 79, 102, 74), w("of", 104, 111, 74), w("Face", 258, 276, 74),
        w("P/E", 345, 359, 74), w("Company", 84, 121, 85), w("Value", 256, 278, 85),
    ]  # fmt: skip
    for n, (name, pe) in enumerate(names_and_pe):
        top = 137 + 30 * n
        words += [w(name, 77, 77 + 6 * len(name), top), w("2.00", 265, 281, top)]
        words += [w(pe, 342, 362, top), w("Limited", 77, 108, top + 10)]
    return words


def test_a_peer_table_continued_on_the_next_page_is_read_whole() -> None:
    from app.extract.facts import extract_facts

    pages = ["listed industry peers P/E", "P/E Name of the Company", "Notes: P/E peers"]
    by_page = {
        0: _page([("Issuer", "NA"), ("Alpha", "38.98")]),
        1: _page([("Beta", "64.30"), ("Gamma", "56.24")]),
    }
    facts = extract_facts(pages, lambda i: by_page.get(i, []))
    got = {f.key: (f.value, f.page_index) for f in facts if f.key.startswith("peer.")}
    assert got == {
        "peer.alpha_limited.pe": ("38.98", 0),
        "peer.beta_limited.pe": ("64.30", 1),
        "peer.gamma_limited.pe": ("56.24", 1),
    }
