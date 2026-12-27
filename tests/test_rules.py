import pytest

from rules import fix_unit, generic_name


@pytest.mark.parametrize("description, expected", [
    ("24 HR Metformin hydrochloride 500 MG Extended Release Oral Tablet", "metformin"),
    ("Metformin hydrochloride 500 MG / sitagliptin 50 MG Oral Tablet", "metformin / sitagliptin"),
    ("amLODIPine 2.5 MG Oral Tablet", "amlodipine"),
    ("Amlodipine 5 MG Oral Tablet", "amlodipine"),
    ("Acetaminophen/Hydrocodone", "acetaminophen / hydrocodone"),
    ("Sodium Chloride 9 MG/ML Injectable Solution", "sodium chloride"),
    ("Penicillin V Potassium 500 MG Oral Tablet", "penicillin v"),
    ("Mirena 52 MG Intrauterine System", "levonorgestrel"),
    ("Yaz 28 Day Pack", "drospirenone / ethinyl estradiol"),
])
def test_generic_name(description, expected):
    assert generic_name(description) == (expected, True)


def test_unknown_brand_pack_is_reported_not_guessed():
    assert generic_name("Newbrand 28 Day Pack") == ("newbrand 28 day pack", False)


@pytest.mark.parametrize("code, unit, value, expected_unit, result", [
    ("2885-2", "g/dL", 70.0, "g/dL", (7.0, "g/dL")),    # mislabelled protein
    ("2885-2", "g/dL", 7.0, "g/dL", (7.0, "g/dL")),     # already right
    ("10834-0", "g/L", 2.7, "g/dL", (2.7, "g/dL")),     # mislabelled globulin
    ("10834-0", "g/L", 27.0, "g/dL", (2.7, "g/dL")),    # genuine g/L
    ("1742-6", "[iU]/L", 30.0, "U/L", (30.0, "U/L")),
    ("4548-4", "mmol/mol", 48.0, "%", (48.0, None)),    # wrong unit: rejected
])
def test_fix_unit(code, unit, value, expected_unit, result):
    assert fix_unit(code, unit, value, expected_unit)[:2] == result
