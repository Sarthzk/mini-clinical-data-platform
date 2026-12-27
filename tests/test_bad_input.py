import shutil
from pathlib import Path

import duckdb
import pytest

import load
import pipeline
import query

BAD = Path(__file__).parent / "bad_data"
QUESTION = query.saved_question("research_question")


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("bad")
    pipeline.run(BAD, tmp / "out", tmp / "salt")
    return tmp / "out" / "clinical.duckdb"


@pytest.mark.parametrize("file, action, reason", [
    ("observations.csv", "rejected", "unit not accepted for this test"),
    ("observations.csv", "rejected", "impossible or unreadable date"),
    ("observations.csv", "rejected", "unknown or rejected patient"),
    ("observations.csv", "rejected", "blank value"),
    ("observations.csv", "rejected", "value is not a number"),
    ("observations.csv", "rejected", "HbA1c outside possible range"),
    ("observations.csv", "rejected", "date in the future"),
    ("observations.csv", "rejected", "date before birth"),
    ("observations.csv", "removed", "identical repeat row"),
    ("observations.csv", "rejected", "line could not be read (wrong layout)"),
    ("patients.csv", "rejected", "impossible or missing birth date"),
    ("patients.csv", "rejected", "same patient ID with different details"),
    ("medications.csv", "changed", "stop before start: stop blanked"),
])
def test_each_bad_input_is_logged_with_its_reason(db, file, action, reason):
    with duckdb.connect(str(db), read_only=True) as con:
        assert con.execute("select count(*) from log where file=? and action=? and reason=?",
                           [file, action, reason]).fetchone()[0] >= 1


def test_good_rows_still_answer_the_question(db):
    assert query.count_patients(db, **QUESTION) == 12


def test_query_that_singles_out_one_patient_is_refused(db):
    with pytest.raises(query.Refused):
        query.count_patients(db, diagnosis="427089005")


def test_refusal_is_the_same_for_one_patient_and_none(db):
    messages = []
    for code in ("427089005", "no-such-code"):
        with pytest.raises(query.Refused) as refused:
            query.count_patients(db, diagnosis=code)
        messages.append(str(refused.value))
    assert messages[0] == messages[1]


def test_sql_injection_is_treated_as_a_drug_name(db):
    with pytest.raises(query.Refused):
        query.count_patients(db, drug="x' or 1=1 --")


@pytest.mark.parametrize("damage, message", [
    (lambda d: (d / "medications.csv").unlink(), "missing file: medications.csv"),
    (lambda d: (d / "conditions.csv").write_text("START,PATIENT\n"), "conditions.csv is missing columns"),
])
def test_missing_file_or_column_stops_with_a_message(tmp_path, damage, message):
    data = shutil.copytree(BAD, tmp_path / "data")
    damage(data)
    with pytest.raises(load.BadInput, match=message):
        pipeline.run(data, tmp_path / "out", tmp_path / "salt")


def test_raw_files_are_not_changed(tmp_path):
    before = {p.name: p.read_bytes() for p in BAD.glob("*.csv")}
    pipeline.run(BAD, tmp_path / "out", tmp_path / "salt")
    assert before == {p.name: p.read_bytes() for p in BAD.glob("*.csv")}


def test_mixed_line_endings_stop_with_a_message_not_a_crash(tmp_path):
    data = shutil.copytree(BAD, tmp_path / "data")
    path = data / "conditions.csv"
    lines = path.read_bytes().split(b"\n")
    path.write_bytes(lines[0] + b"\r\n" + b"\n".join(lines[1:]))
    with pytest.raises(load.BadInput, match="conditions.csv could not be parsed"):
        pipeline.run(data, tmp_path / "out", tmp_path / "salt")


def test_unclosed_quote_fails_the_row_check(tmp_path):
    data = shutil.copytree(BAD, tmp_path / "data")
    with open(data / "conditions.csv", "a") as f:
        f.write('2015-01-01,2015-01-01,t01,e,1,"never closed\n')
    with pytest.raises(load.BadInput, match="row check failed for conditions.csv"):
        pipeline.run(data, tmp_path / "out", tmp_path / "salt")


def test_header_only_files_give_an_empty_dataset(tmp_path):
    data = shutil.copytree(BAD, tmp_path / "data")
    for path in data.glob("*.csv"):
        path.write_text(path.read_text().split("\n")[0] + "\n")
    pipeline.run(data, tmp_path / "out", tmp_path / "salt")
    with pytest.raises(query.Refused):
        query.count_patients(tmp_path / "out" / "clinical.duckdb")
