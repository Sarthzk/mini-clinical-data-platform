"""The edges of the research question. Each case has one patient, so the exact count is 0 or 1."""
import pytest
from conftest import event, hba1c, metformin, patient

import query

QUESTION = query.saved_question("research_question")


def answer(run, tmp_path, meds, labs, birth="1960-01-01", salt="a" * 64):
    run(salt=salt, patients=[patient("p1", birth)], conditions=[event("p1", "2021-01-01")],
        medications=meds, observations=labs).close()
    return query._count(tmp_path / "out" / "clinical.duckdb", **QUESTION)


ON = [metformin("p1", "2018-01-10")]


@pytest.mark.parametrize("day, value, expected", [
    ("2018-01-11", "6.5", 1),   # next day, only one hour later: counts, dates are used as written
    ("2018-01-10", "6.5", 0),   # same day
    ("2018-01-09", "6.5", 0),   # before
    ("2018-02-01", "5.7", 0),   # exactly 5.7 is not above 5.7
    ("2018-02-01", "5.8", 1),
])
def test_hba1c_date_and_value(run, tmp_path, day, value, expected):
    assert answer(run, tmp_path, ON, [hba1c("p1", day, value)]) == expected


@pytest.mark.parametrize("birth, expected", [("2000-01-10", 1), ("2000-01-11", 0)])
def test_age_18_on_the_first_metformin_date(run, tmp_path, birth, expected):
    assert answer(run, tmp_path, ON, [hba1c("p1", "2019-01-01")], birth=birth) == expected


def test_only_the_earliest_metformin_date_counts(run, tmp_path):
    meds = [metformin("p1", "2020-01-01"), metformin("p1", "2018-01-10")]
    assert answer(run, tmp_path, meds, [hba1c("p1", "2019-01-01")]) == 1


def test_metformin_inside_a_combination_drug(run, tmp_path):
    meds = [event("p1", "2018-01-10", "1", "Metformin hydrochloride 500 MG / sitagliptin 50 MG Oral Tablet")]
    assert answer(run, tmp_path, meds, [hba1c("p1", "2019-01-01")]) == 1


@pytest.mark.parametrize("salt", ["a" * 64, "b" * 64, "c" * 64])
def test_date_shifting_does_not_change_the_answer(run, tmp_path, salt):
    assert answer(run, tmp_path, ON, [hba1c("p1", "2018-01-11")], salt=salt) == 1
