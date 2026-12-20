"""Investment advice terms prohibited in generated prose."""

ADVICE_TERMS = (
    r"buy(?:s|ing)?",
    r"subscrib(?:e[ds]?|ing)",
    r"avoid(?:s|ed|ing)?",
    r"recommend(?:s|ed|ing|ations?)?",
    r"ratings?(?!\.\w)",  # not a dictionary key such as rating.grade
    r"target[\s-]+prices?",
    r"(?:should|must)\s+invest",
)
