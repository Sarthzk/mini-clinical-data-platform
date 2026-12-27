# Mini Clinical Data Platform

Turns four raw clinical CSV files into one private dataset that researchers can count against.

Project page: https://sarthzk.github.io/mini-clinical-data-platform/

## Setup (Python 3.11 or newer, tested on 3.14)

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

The data is not in this repository. Download it from the link in the problem statement.

## Run it

One command. `--data` is any folder with `patients.csv`, `conditions.csv`, `medications.csv` and `observations.csv`.

```bash
.venv/bin/python pipeline.py --data path/to/coherent-clinical-data-csv --out out
```

It writes three files to `out/`:

| file | what it holds |
|---|---|
| `clinical.duckdb` | the clean, private dataset |
| `quality_report.md` | rows in, kept, removed, rejected, and why |
| `rejected_rows.csv` | file, line number, action, reason, made-up patient ID. No raw values |

## Ask questions

The query tool only returns a number of patients, and refuses any number under 10.

```bash
.venv/bin/python query.py --saved research_question
.venv/bin/python query.py --diagnosis 44054006
.venv/bin/python query.py --drug simvastatin --min-age 50 --lab 4548-4 --above 6
```

`--help` lists all filters. From Python: `query.count_patients("out/clinical.duckdb", drug="metformin")`.

The research question is saved in `queries/research_question.json`, and the SQL is in `queries/cohort.sql`.

## Tests and demo

```bash
.venv/bin/pytest -q
bash demo.sh path/to/coherent-clinical-data-csv
```

`tests/bad_data/` holds invented patients and one row for each kind of bad input.

## How the code is laid out

| file | job |
|---|---|
| `pipeline.py` | runs the steps in order |
| `load.py` | reads the CSVs, logs unreadable lines |
| `clean.py` | cleaning steps, row log, row check |
| `rules.py` | every medical assumption: units, drug names, limits |
| `privacy.py` | made-up IDs, date shift, approved columns, leak check |
| `report.py` | the quality report |
| `query.py` | count-only queries |
| `check_answer.py` | recalculates the research answer from the raw files, without the cleaning code |

## Cleaning rules

**Removed** (repeat or unsafe): rows identical in every column; text values over 200 characters
(ECG images and waveforms, which cannot be checked for identifiers).

**Rejected** (bad data): unreadable lines; unknown patient; impossible, future or before-birth dates;
blank code or value; text where a number is needed; a unit we do not accept; HbA1c of 0 or below, or
above 25%; a patient ID given to two different people; a patient with no valid birth date.

**Changed**: stop date before start date is blanked; `[iU]/L` becomes `U/L`; eGFR gets one unit label;
serum protein labelled `g/dL` with values above 20 is divided by 10; serum globulin labelled `g/L`
with values under 10 is relabelled `g/dL`; drug names become generic ingredient names.

**Flagged**: records dated after death are kept, because death certificates are written later.

**Dates** are the calendar date as written in the file. No time zone conversion.

**Blanks**: a blank stop date means still active. A blank encounter ID is kept.

**Same patient, time and test with different values**: both kept, because we cannot tell which is right.

## Privacy

- Names, SSN, licence, passport, address, city, county, ZIP, coordinates, birthplace, birth date, race,
  ethnicity, payer and costs are not written.
- Patient and encounter IDs become HMAC-SHA256 codes using a secret salt in `.salt` (git-ignored,
  created on first run). Same salt, same IDs. Keep it private.
- All dates of a patient move back by the same secret 1 to 730 days. Age is worked out first, from the
  real dates. Ages 90 and over are stored as 90.
- Before anything is saved, the output is searched for the raw identifiers. One hit and nothing is written.

## Limitations

- **Pseudonymised, not anonymous.** Someone who already knows a person's history (a rare diagnosis,
  a cause of death, exact gaps between visits) could still find them. Age next to a shifted date gives
  birth year to within about two years. `clinical.duckdb` stays with the data team; researchers get only
  `query.py`.
- **The 10-patient limit does not stop combined queries.** See `WRITEUP.md`.
- The protein and globulin unit fixes are our reading of the values. The source does not confirm them.
- HbA1c in mmol/mol is rejected, not converted.
- Brand-only drugs are mapped with a short list in `rules.py`. A new brand is kept under its own name and
  marked NOT MAPPED in the report.
- A lab code that is not in `reference/lab_units.csv` uses the most common unit in that folder.
- The leak check matches whole words. It can block a run if a real name is also a common word.
- The files must use one kind of line ending and close their quotes, or the run stops with a message.

## Data

Coherent Data Set, MITRE, CC BY 4.0. All patients are synthetic.
