"""Make-up IDs, shift dates, write only approved columns, then check that no identifier got through."""
import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path

import pandas as pd

AGE_CAP = 90        # ages 90 and over are reported as 90
MAX_SHIFT_DAYS = 730

# The only columns that may exist in the output. Anything else is a failure.
SCHEMA = {
    "patients": ["patient_id", "sex", "state"],
    "conditions": ["patient_id", "encounter_id", "code", "description", "start_date", "stop_date",
                   "age_at_start", "after_death"],
    "medications": ["patient_id", "encounter_id", "code", "drug", "start_date", "stop_date",
                    "age_at_start", "after_death"],
    "observations": ["patient_id", "encounter_id", "code", "description", "date", "value_num",
                     "value_text", "unit", "age", "after_death"],
    "log": ["file", "line", "action", "reason", "patient_id"],
}
TOKEN = re.compile(r"[^\W_]+(?:-[^\W_]+)*")


class LeakFound(Exception):
    pass


def load_salt(path: Path) -> bytes:
    """Read the secret salt, creating it (readable by the owner only) on first use."""
    if not path.exists():
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "w") as f:
            f.write(secrets.token_hex(32))
    salt = path.read_text().strip().encode()
    if len(salt) < 32:
        raise ValueError(f"salt in {path} is too short; delete the file to make a new one")
    return salt


def _digest(salt: bytes, text: str) -> str:
    return hmac.new(salt, text.encode(), hashlib.sha256).hexdigest()


def publish(con, salt: bytes, db_path: Path) -> None:
    """Write the private dataset to db_path, attached as `out`."""
    patients = [r[0] for r in con.execute("""
        select patient from clean_patients union select patient from log where patient is not null""").fetchall()]
    encounters = [r[0] for r in con.execute(" union ".join(
        f"select encounter from clean_{t} where encounter is not null"
        for t in ("conditions", "medications", "observations"))).fetchall()]
    pid = pd.DataFrame({
        "patient": patients,
        "patient_id": ["P" + _digest(salt, "patient:" + p)[:20] for p in patients],
        # every date of one patient moves back by the same secret number of days
        "shift": [1 + int(_digest(salt, "shift:" + p)[:8], 16) % MAX_SHIFT_DAYS for p in patients],
    })
    eid = pd.DataFrame({"encounter": encounters,
                        "encounter_id": ["E" + _digest(salt, "encounter:" + e)[:20] for e in encounters]})
    con.execute("create table pid as select * from pid")
    con.execute("create table eid as select * from eid")
    # Age is worked out from the real dates, before they are shifted.
    con.execute(f"""create macro age_on(birth, d) as least({AGE_CAP},
        year(d) - year(birth) - (strftime(d, '%m%d') < strftime(birth, '%m%d'))::int)""")
    con.execute("attach '{}' as out".format(str(db_path).replace("'", "''")))
    con.execute("""create table out.patients as
                   select patient_id, sex, state from clean_patients join pid using (patient) order by 1""")
    common = "from clean_{t} t join pid using (patient) left join eid using (encounter) order by patient_id, line"
    for t, label in (("conditions", "description"), ("medications", "drug")):
        con.execute(f"""create table out.{t} as select patient_id, encounter_id, code, {label},
                        start_date - shift::int as start_date, stop_date - shift::int as stop_date,
                        age_on(birth, start_date) as age_at_start, after_death {common.format(t=t)}""")
    con.execute(f"""create table out.observations as select patient_id, encounter_id, code, description,
                    date - shift::int as date, value_num, value_text, unit, age_on(birth, date) as age,
                    after_death {common.format(t='observations')}""")
    con.execute("""create table out.log as select file, line, action, reason, patient_id
                   from log left join pid using (patient) order by file, line, action, reason""")


def leak_check(con, extra_text: str = "") -> None:
    """Search everything we are about to publish for the raw identifiers. Raise LeakFound if any appear."""
    for table, columns in SCHEMA.items():
        found = [r[0] for r in con.execute(f"describe out.{table}").fetchall()]
        if found != columns:
            raise LeakFound(f"table {table} has unapproved columns: {sorted(set(found) - set(columns))}")

    id_values, texts = [], [extra_text]
    for table in SCHEMA:
        for name, kind, *_ in con.execute(f"describe out.{table}").fetchall():
            if kind != "VARCHAR":
                continue
            values = [r[0] for r in con.execute(
                f'select distinct "{name}" from out.{table} where "{name}" is not null').fetchall()]
            (id_values if name in ("patient_id", "encounter_id") else texts).extend(values)
    blob = "\n".join(texts).lower()
    tokens = set(TOKEN.findall(blob)) | {v.lower() for v in id_values}

    columns = {r[0] for r in con.execute("describe raw_patients").fetchall()}
    sources = [("raw_patients", c) for c in ("Id", "SSN", "DRIVERS", "PASSPORT", "FIRST", "LAST", "MAIDEN",
                                             "ADDRESS", "BIRTHPLACE", "LAT", "LON") if c in columns]
    sources += [(f"raw_{t}", c) for t in ("conditions", "medications", "observations")
                for c in ("PATIENT", "ENCOUNTER")]
    leaked = {}
    for table, column in sources:
        for (value,) in con.execute(f'select distinct "{column}" from {table} where "{column}" is not null').fetchall():
            value = value.strip().lower()
            if len(value) < 3:
                continue
            hit = value in tokens if TOKEN.fullmatch(value) else value in blob
            if hit:
                leaked[column] = leaked.get(column, 0) + 1
    if leaked:
        # Report which column leaked and how often, never the value itself.
        raise LeakFound(f"raw identifiers found in the output (column: count): {leaked}")
