"""One command: raw folder in, clean private dataset and quality report out.

    python pipeline.py --data <folder with the four CSVs> --out <output folder>
"""
import argparse
import shutil
import sys
from pathlib import Path

import duckdb

import clean
import load
import privacy
import report

OUTPUTS = ("clinical.duckdb", "quality_report.md", "rejected_rows.csv")


def run(data: Path, out: Path, salt_file: Path) -> list:
    out.mkdir(parents=True, exist_ok=True)
    for name in OUTPUTS:                       # never leave an older result next to a failed run
        (out / name).unlink(missing_ok=True)
    building = out / ".building"
    shutil.rmtree(building, ignore_errors=True)
    building.mkdir()
    try:
        con = duckdb.connect()                 # in memory: raw data is never written to disk
        loaded = load.load(con, data)
        clean.clean(con)
        row_table = clean.row_check(con, loaded)
        privacy.publish(con, privacy.load_salt(salt_file), building / "clinical.duckdb")
        text = report.build(con, row_table)
        privacy.leak_check(con, text)          # also covers rejected_rows.csv, which is out.log
        (building / "quality_report.md").write_text(text, encoding="utf-8")
        con.execute("copy out.log to '{}' (header)".format(str(building / "rejected_rows.csv").replace("'", "''")))
        con.close()
        for name in OUTPUTS:
            (building / name).replace(out / name)
        return row_table
    finally:
        shutil.rmtree(building, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", required=True, type=Path, help="folder with the four CSV files")
    parser.add_argument("--out", default=Path("out"), type=Path, help="output folder (default: out)")
    parser.add_argument("--salt-file", default=Path(__file__).parent / ".salt", type=Path,
                        help="secret salt, created on first run (default: .salt)")
    args = parser.parse_args()
    try:
        row_table = run(args.data, args.out, args.salt_file)
    except load.BadInput as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    except privacy.LeakFound as error:
        print(f"PRIVACY CHECK FAILED, no output written: {error}", file=sys.stderr)
        return 3
    print(f"{'file':20}{'rows in':>11}{'kept':>11}{'removed':>9}{'rejected':>9}")
    for name, rows_in, kept, removed, rejected in row_table:
        print(f"{name:20}{rows_in:>11,}{kept:>11,}{removed:>9,}{rejected:>9,}")
    print(f"privacy check passed. Output in {args.out}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
