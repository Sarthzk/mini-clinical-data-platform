"""Load the four raw CSVs as text into DuckDB. Nothing is dropped silently."""
import csv
from pathlib import Path

import duckdb

# Columns we need. Extra columns are loaded but never written to the output.
REQUIRED = {
    "patients": ["Id", "BIRTHDATE", "DEATHDATE", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST",
                 "MAIDEN", "ADDRESS", "BIRTHPLACE", "LAT", "LON", "GENDER", "STATE"],
    "conditions": ["START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"],
    "medications": ["START", "STOP", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION"],
    "observations": ["DATE", "PATIENT", "ENCOUNTER", "CODE", "DESCRIPTION", "VALUE", "UNITS", "TYPE"],
}


class BadInput(Exception):
    """The data folder cannot be processed at all."""


def read_header(path: Path) -> list:
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        return next(csv.reader(f), [])


def check_folder(folder: Path) -> None:
    for name, needed in REQUIRED.items():
        path = folder / f"{name}.csv"
        if not path.is_file():
            raise BadInput(f"missing file: {name}.csv")
        header = read_header(path)
        missing = [c for c in needed if c not in header]
        if missing:
            raise BadInput(f"{name}.csv is missing columns: {', '.join(missing)}")


def count_records(path: Path) -> int:
    """Count data records with a second parser, so the row check is independent of DuckDB."""
    csv.field_size_limit(10_000_000)
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as f:
        return sum(1 for row in csv.reader(f) if row) - 1


def load(con: duckdb.DuckDBPyConnection, folder: Path) -> dict:
    """Create raw_<name> tables with a `line` column. Return {name: (rows_in, unreadable_lines)}."""
    check_folder(folder)
    result = {}
    for name in REQUIRED:
        path = folder / f"{name}.csv"
        con.execute("drop table if exists reject_errors")
        con.execute("drop table if exists reject_scans")
        # The format is stated, not guessed, so one odd line cannot change how the file is read.
        columns = {column: "VARCHAR" for column in read_header(path)}
        # parallel=false keeps file order, so we can give every record its line number.
        try:
            con.execute(
                f"""create table tmp as select row_number() over () as n, * from read_csv(
                        ?, auto_detect=false, columns=?, header=true, delim=',', quote='"', escape='"',
                        nullstr='', parallel=false, store_rejects=true, max_line_size=10000000)""",
                [str(path), columns],
            )
        except duckdb.InvalidInputException:
            raise BadInput(f"{name}.csv could not be parsed. Check for mixed line endings "
                           "(Windows and Unix) or an unclosed quote.") from None
        bad = [r[0] for r in con.execute("select distinct line from reject_errors order by 1").fetchall()]
        loaded = con.execute("select count(*) from tmp").fetchone()[0]
        # The n-th loaded record sits on the n-th line that was not rejected (line 1 is the header).
        con.execute(
            f"""create table raw_{name} as
                with lines as (
                    select line, row_number() over (order by line) as n
                    from range(2, ? + 2) t(line)
                    where line not in (select line from reject_errors))
                select lines.line, tmp.* exclude (n) from tmp join lines using (n)""",
            [loaded + len(bad)],
        )
        con.execute("drop table tmp")
        result[name] = (count_records(path), bad)
    return result
