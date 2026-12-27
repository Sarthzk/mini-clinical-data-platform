"""Writes tests/bad_data: 12 good invented patients plus one row for each kind of bad input."""
import csv
from pathlib import Path

from conftest import event, hba1c, metformin, patient
from load import REQUIRED

ids = [f"t{n:02}" for n in range(1, 13)]
tables = {
    "patients": [patient(p) for p in ids]
    + [patient("t90", birth="1990-02-30"),                         # impossible birth date
       patient("t91"), patient("t91", birth="1975-05-05")],        # one ID, two different people
    "conditions": [event(p, "2015-03-01") for p in ids]
    + [event("t01", "2016-01-01", "427089005", "Diabetes from Cystic Fibrosis")],   # only one patient
    "medications": [metformin(p, "2018-01-10") for p in ids]
    + [event("t02", "2019-05-10T10:00:00Z", "310965", "Ibuprofen 200 MG Oral Tablet",
             STOP="2019-05-01T10:00:00Z")],                        # stops before it starts
    "observations": [hba1c(p, "2018-06-01") for p in ids]
    + [hba1c("t01", "2019-01-01", value="48", unit="mmol/mol"),    # wrong unit
       hba1c("t02", "2019-02-30"),                                 # impossible date
       hba1c("ghost", "2019-01-01"),                               # unknown patient
       hba1c("t03", "2019-01-01", value=""),                       # blank value
       hba1c("t04", "2019-01-01", value="high"),                   # not a number
       hba1c("t05", "2019-01-01", value="250"),                    # impossible HbA1c
       hba1c("t06", "2090-01-01"),                                 # future
       hba1c("t07", "1900-01-01"),                                 # before birth
       hba1c("t08", "2018-06-01")],                                # exact repeat
}

if __name__ == "__main__":
    folder = Path(__file__).parent / "bad_data"
    for name, columns in REQUIRED.items():
        with open(folder / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, columns, extrasaction="ignore", lineterminator="\n")
            writer.writeheader()
            writer.writerows(tables[name])
    with open(folder / "observations.csv", "a", encoding="utf-8") as f:
        f.write("this,line,has,too,few,columns\n")
