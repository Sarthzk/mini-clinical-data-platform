"""Second, independent calculation of the research question, straight from the raw files.

It uses only the Python standard library and none of the cleaning code, so a mistake in the
pipeline is unlikely to be repeated here.
"""
import csv
from datetime import date
from pathlib import Path


def _rows(folder: Path, name: str):
    csv.field_size_limit(10_000_000)
    with open(folder / f"{name}.csv", encoding="utf-8-sig", errors="replace", newline="") as f:
        yield from csv.DictReader(f)


def _day(text):
    try:
        return date.fromisoformat((text or "")[:10])      # the calendar date as written
    except ValueError:
        return None


def raw_answer(folder: Path, q: dict) -> int:
    """q is the saved question. Returns the exact number of patients."""
    born = {r["Id"]: _day(r["BIRTHDATE"]) for r in _rows(folder, "patients")}
    diagnosed = {r["PATIENT"] for r in _rows(folder, "conditions") if r["CODE"] == q["diagnosis"]}
    first = {}
    for r in _rows(folder, "medications"):
        day = _day(r["START"])
        if day and q["drug"] in (r["DESCRIPTION"] or "").lower():
            first[r["PATIENT"]] = min(day, first.get(r["PATIENT"], day))
    matched = set()
    for r in _rows(folder, "observations"):
        patient, day = r["PATIENT"], _day(r["DATE"])
        if r["CODE"] != q["lab"] or patient not in diagnosed or patient not in first or not born.get(patient):
            continue
        start, birth = first[patient], born[patient]
        age = start.year - birth.year - ((start.month, start.day) < (birth.month, birth.day))
        try:
            value = float(r["VALUE"])
        except (TypeError, ValueError):
            continue
        if age >= q["min_age"] and day and day > start and r["UNITS"] == "%" and value > q["above"]:
            matched.add(patient)
    return len(matched)
