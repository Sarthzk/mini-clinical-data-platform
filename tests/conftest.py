"""Small invented data folders for tests. No real patients, no rows from the hackathon data."""
import csv

import duckdb
import pytest

import pipeline
from load import REQUIRED


def patient(pid, birth="1960-01-01", **extra):
    row = {"Id": pid, "BIRTHDATE": birth, "SSN": f"999-00-{pid}", "DRIVERS": f"S999{pid}",
           "PASSPORT": f"X{pid}X", "FIRST": f"Testfirst{pid}", "LAST": f"Testlast{pid}",
           "ADDRESS": f"{pid} Invented Street", "BIRTHPLACE": f"Nowhere{pid} Test", "LAT": f"11.{pid}",
           "LON": f"-22.{pid}", "GENDER": "F", "STATE": "Teststate"}
    return {**row, **extra}


def event(pid, date, code="44054006", description="Diabetes", **extra):
    return {"START": date, "DATE": date, "PATIENT": pid, "ENCOUNTER": f"enc-{pid}-{date}",
            "CODE": code, "DESCRIPTION": description, **extra}


def metformin(pid, date, **extra):
    return event(pid, f"{date}T23:30:00Z", "860975", "Metformin hydrochloride 500 MG Oral Tablet", **extra)


def hba1c(pid, date, value="6.5", unit="%"):
    return event(pid, f"{date}T00:30:00Z", "4548-4", "Hemoglobin A1c", VALUE=value, UNITS=unit, TYPE="numeric")


@pytest.fixture
def run(tmp_path):
    """run(patients=[...], conditions=[...], ...) writes a data folder, runs the pipeline, opens the result."""
    def _run(salt="a" * 64, **tables):
        data, out = tmp_path / "data", tmp_path / "out"
        data.mkdir(exist_ok=True)
        for name, columns in REQUIRED.items():
            with open(data / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, columns, extrasaction="ignore")
                writer.writeheader()
                writer.writerows(tables.get(name, []))
        (tmp_path / "salt").write_text(salt)
        pipeline.run(data, out, tmp_path / "salt")
        return duckdb.connect(str(out / "clinical.duckdb"), read_only=True)
    return _run
