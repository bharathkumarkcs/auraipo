"""P7.3 confidentiality levels are applied to role-switched views."""

from app.workflow.access import AccessPolicy, LabelledItem, visible_items


def test_role_and_label_filter() -> None:
    items = (
        LabelledItem("public", "PUBLIC"),
        LabelledItem("internal", "INTERNAL"),
        LabelledItem("restricted", "CONFIDENTIAL"),
        LabelledItem("unknown", "SECRET"),
    )
    assert [item.key for item in visible_items(items, ("MAKER",), AccessPolicy())] == [
        "public",
        "internal",
    ]
    assert [item.key for item in visible_items(items, ("CHECKER",), AccessPolicy())] == [
        "public",
        "internal",
        "restricted",
    ]
    assert [item.key for item in visible_items(items, ("AI",), AccessPolicy())] == ["public"]
