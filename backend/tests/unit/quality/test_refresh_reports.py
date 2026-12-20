from eval.scoring.refresh_reports import count_hand_formulas


def test_formula_count_uses_collected_hand_test_cases() -> None:
    collected = "\n".join(
        [
            "test_fm_formulas_hand.py::test_every_fm_formula_matches_hand_computed_decimal[FM-01-inputs0]",
            "test_bank_working_formulas.py::test_category_split_formulas_hand_calculated[40]",
            "test_bank_working_formulas.py::test_full_book_application_allotment_cost_and_return_formulas[FM-64-values]",
            "test_bank_working_formulas.py::test_each_new_formula_blocks_when_an_input_is_missing[41]",
        ]
    )
    assert count_hand_formulas(collected) == (3, 76)
