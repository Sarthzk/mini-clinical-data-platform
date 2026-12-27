"""Count patients. Never returns rows, IDs, or a count under 10.

    python query.py --saved research_question
    python query.py --diagnosis 44054006
    python query.py --drug metformin --min-age 18 --lab 4548-4 --above 5.7 --after-drug
"""
import argparse
import json
import sys
from pathlib import Path

import duckdb

MIN_COUNT = 10
QUERIES = Path(__file__).parent / "queries"
FILTERS = ("diagnosis", "drug", "min_age", "max_age", "lab", "above", "below", "after_drug")


class Refused(Exception):
    pass


def _count(db: Path, **filters) -> int:
    """The exact count. Private: everything outside tests goes through count_patients."""
    unknown = set(filters) - set(FILTERS)
    if unknown:
        raise ValueError(f"unknown filter: {', '.join(sorted(unknown))}")
    f = {name: filters.get(name) for name in FILTERS}
    f["after_drug"] = bool(f["after_drug"])
    f["drug"] = f["drug"].lower() if f["drug"] else None
    if not f["drug"] and (f["min_age"] is not None or f["max_age"] is not None or f["after_drug"]):
        raise ValueError("age and after-drug filters need a drug")
    if not f["lab"] and (f["above"] is not None or f["below"] is not None or f["after_drug"]):
        raise ValueError("above, below and after-drug filters need a lab code")
    with duckdb.connect(str(db), read_only=True) as con:
        sql = (QUERIES / "cohort.sql").read_text(encoding="utf-8")
        return con.execute(sql, f).fetchone()[0]     # values are bound, never pasted into the SQL


def count_patients(db: Path, **filters) -> int:
    n = _count(db, **filters)
    if n < MIN_COUNT:
        # Same message for 0 and 9, so a refusal does not say whether anyone matched.
        raise Refused(f"fewer than {MIN_COUNT} patients match, so no number is shown")
    return n


def saved_question(name: str) -> dict:
    return json.loads((QUERIES / f"{Path(name).name}.json").read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--db", default=Path("out/clinical.duckdb"), type=Path)
    parser.add_argument("--saved", help="name of a saved question in queries/")
    parser.add_argument("--diagnosis", help="SNOMED code or exact description")
    parser.add_argument("--drug", help="generic name, for example metformin")
    parser.add_argument("--min-age", type=int, help="age on the first dose of --drug")
    parser.add_argument("--max-age", type=int, help="age on the first dose of --drug")
    parser.add_argument("--lab", help="LOINC code, for example 4548-4")
    parser.add_argument("--above", type=float, help="value strictly above")
    parser.add_argument("--below", type=float, help="value strictly below")
    parser.add_argument("--after-drug", action="store_true", default=None,
                        help="lab taken on a later day than the first dose")
    args = vars(parser.parse_args())
    db, saved = args.pop("db"), args.pop("saved")
    filters = {k: v for k, v in args.items() if v is not None}
    if saved and filters:
        parser.error("use --saved or filters, not both")
    if not db.is_file():
        parser.error(f"{db} not found: run pipeline.py first")
    try:
        print(count_patients(db, **(saved_question(saved) if saved else filters)))
    except Refused as error:
        print(f"Refused: {error}")
        return 1
    except (ValueError, FileNotFoundError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
