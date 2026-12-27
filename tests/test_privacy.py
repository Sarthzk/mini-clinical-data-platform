import pytest
from conftest import event, patient

import privacy


@pytest.mark.parametrize("planted", ["999-00-101", "Testlast101", "101 Invented Street", "S999101", "101"])
def test_identifier_in_a_free_text_field_blocks_all_output(run, tmp_path, planted):
    planted = "patient-101" if planted == "101" else planted
    pid = "patient-101"
    person = patient(pid, SSN="999-00-101", DRIVERS="S999101", LAST="Testlast101", ADDRESS="101 Invented Street")
    with pytest.raises(privacy.LeakFound):
        run(patients=[person], conditions=[event(pid, "2020-01-01", description=f"Note about {planted}")])
    assert not list((tmp_path / "out").iterdir())


def test_same_salt_same_ids_different_salt_different_ids(run):
    data = dict(patients=[patient("p1")], conditions=[event("p1", "2020-01-01")])
    ids = [run(salt=salt, **data).execute("select patient_id, start_date from conditions").fetchone()
           for salt in ("a" * 64, "a" * 64, "b" * 64)]
    assert ids[0] == ids[1]
    assert ids[0][0] != ids[2][0]
    assert ids[0][0] != "p1" and str(ids[0][1]) < "2020-01-01"   # made-up ID, date moved back
