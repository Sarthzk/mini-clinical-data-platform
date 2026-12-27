"""Turn raw_* tables into clean_* tables. Every row that is removed, rejected or changed goes into `log`.

removed  = repeat row, or content we cannot safely keep
rejected = bad data
changed  = kept, but corrected        flagged = kept as it is, but worth knowing
"""
import math

import pandas as pd

from load import BadInput
from rules import HBA1C, HBA1C_MAX, LONG_TEXT, UNIT_ALIASES, fix_unit, generic_name, lab_units

EVENT_DATE = {"conditions": "START", "medications": "START", "observations": "DATE"}


def clean(con) -> None:
    # The calendar date exactly as written: no time zone conversion. NULL if impossible.
    con.execute(r"""create macro written_day(x) as case when regexp_full_match(x, '\d{4}-\d{2}-\d{2}(T.*)?')
                    then try_cast(x[1:10] as date) end""")
    con.execute("create table log(file varchar, line bigint, action varchar, reason varchar, patient varchar)")
    _patients(con)
    for name in EVENT_DATE:
        _events(con, name)


def _repeat_flag(con, name: str) -> str:
    """SQL that is true for the second and later copies of a row identical in every raw column."""
    cols = [r[0] for r in con.execute(f"describe raw_{name}").fetchall() if r[0] != "line"]
    keys = ", ".join(f'"{c}"' for c in cols)
    return f"row_number() over (partition by {keys} order by line) > 1"


def _log_dropped(con, name: str, staged: str, patient: str) -> None:
    con.execute(f"""insert into log select '{name}.csv', line,
                    case when why like 'removed:%' then 'removed' else 'rejected' end,
                    regexp_replace(why, '^removed: ', ''), {patient} from {staged} where why is not null""")


def _patients(con) -> None:
    con.execute(f"""
        create table staged as
        with r as (select *, {_repeat_flag(con, 'patients')} as repeat from raw_patients),
             c as (select *, count(*) filter (not repeat) over (partition by Id) as copies from r)
        select *, written_day(BIRTHDATE) as birth, written_day(DEATHDATE) as death,
            case when repeat then 'removed: identical repeat row'
                 when Id is null then 'blank patient ID'
                 when copies > 1 then 'same patient ID with different details'
                 when written_day(BIRTHDATE) is null or written_day(BIRTHDATE) > current_date
                      then 'impossible or missing birth date'
            end as why
        from c""")
    _log_dropped(con, "patients", "staged", "Id")
    bad_death = "DEATHDATE is not null and (death is null or death < birth or death > current_date)"
    con.execute(f"""insert into log select 'patients.csv', line, 'changed', 'impossible death date blanked', Id
                    from staged where why is null and {bad_death}""")
    con.execute(f"""create table clean_patients as
                    select Id as patient, GENDER as sex, STATE as state, birth,
                           case when not coalesce({bad_death}, false) then death end as death
                    from staged where why is null""")
    con.execute("drop table staged")


def _events(con, name: str) -> None:
    date_col = EVENT_DATE[name]
    extra = ""
    if name == "observations":
        _map_units(con)
        extra = f"""
            when TYPE = 'text' and length(VALUE) > {LONG_TEXT} and not is_lab
                 then 'removed: long text (ECG image or waveform) that cannot be checked for identifiers'
            when VALUE is null then 'blank value'
            when not is_lab and coalesce(TYPE, '') <> 'text' then 'unknown value type'
            when is_lab and not coalesce(isfinite(try_cast(VALUE as double)), false) then 'value is not a number'
            when is_lab and new_unit is null then 'unit not accepted for this test'
            when CODE = '{HBA1C}' and (new_value <= 0 or new_value > {HBA1C_MAX}) then 'HbA1c outside possible range'
        """
        source = """(select r.*, coalesce(u.is_lab, false) or coalesce(r.TYPE = 'numeric', false) as is_lab,
                            u.new_value, u.new_unit, u.note
                     from raw_observations r left join unit_map u
                       on u.code = r.CODE and u.unit = coalesce(r.UNITS, '') and u.value = r.VALUE)"""
    else:
        source = f"raw_{name}"
    con.execute(f"""
        create table staged as
        with r as (select line, {_repeat_flag(con, name)} as repeat from raw_{name})
        select s.*, p.birth, p.death, written_day(s.{date_col}) as day,
            case when r.repeat then 'removed: identical repeat row'
                 when p.patient is null then 'unknown or rejected patient'
                 when written_day(s.{date_col}) is null then 'impossible or unreadable date'
                 when written_day(s.{date_col}) > current_date then 'date in the future'
                 when written_day(s.{date_col}) < p.birth then 'date before birth'
                 when s.CODE is null or s.DESCRIPTION is null then 'blank code or description'
                 {extra}
            end as why
        from {source} s
        join r using (line)
        left join clean_patients p on p.patient = s.PATIENT""")
    _log_dropped(con, name, "staged", "PATIENT")
    kept = "from staged where why is null"
    con.execute(f"""insert into log select '{name}.csv', line, 'flagged', 'dated after death', PATIENT
                    {kept} and day > death""")

    common = "line, PATIENT as patient, ENCOUNTER as encounter, CODE as code, birth, coalesce(day > death, false) as after_death"
    if name == "observations":
        con.execute(f"""insert into log select 'observations.csv', line, 'changed', note, PATIENT
                        {kept} and note is not null""")
        con.execute(f"""create table clean_observations as
                        select {common}, DESCRIPTION as description, day as date,
                               case when is_lab then new_value end as value_num,
                               case when not is_lab then VALUE end as value_text,
                               case when is_lab then new_unit end as unit {kept}""")
        con.execute("drop table unit_map")
    else:
        con.execute(f"""insert into log select '{name}.csv', line, 'changed', 'unreadable stop date blanked', PATIENT
                        {kept} and STOP is not null and written_day(STOP) is null""")
        con.execute(f"""insert into log select '{name}.csv', line, 'changed', 'stop before start: stop blanked', PATIENT
                        {kept} and written_day(STOP) < day""")
        stop = "case when written_day(STOP) >= day then written_day(STOP) end as stop_date"
        if name == "conditions":
            label = "DESCRIPTION as description"
        else:
            _map_drugs(con)
            label = "d.drug"
        join = "" if name == "conditions" else "join drug_map d using (DESCRIPTION)"
        con.execute(f"""create table clean_{name} as select {common}, {label}, day as start_date, {stop}
                        from staged {join} where why is null""")
    con.execute("drop table staged")


def _map_drugs(con) -> None:
    names = [r[0] for r in con.execute("select distinct DESCRIPTION from staged where why is null").fetchall()]
    rows = [(d, *generic_name(d)) for d in names]
    drug_map = pd.DataFrame(rows, columns=["DESCRIPTION", "drug", "mapped"])
    con.execute("create table drug_map as select * from drug_map")


def _map_units(con) -> None:
    """Run rules.fix_unit once for every distinct (code, unit, value) of a numeric test."""
    known = lab_units()
    # A code we have never seen uses the most common unit in this folder.
    for code, unit, _ in con.execute("""select CODE, coalesce(UNITS, ''), count(*) from raw_observations
                                        where TYPE = 'numeric' and CODE is not null
                                        group by all order by 1, 3 desc, 2""").fetchall():
        known.setdefault(code, UNIT_ALIASES.get(unit, unit))
    combos = con.execute("""select distinct CODE, coalesce(UNITS, ''), VALUE from raw_observations
                            where CODE is not null and VALUE is not null""").fetchall()
    rows = []
    for code, unit, value in combos:
        if code not in known:
            continue
        try:
            number = float(value)
        except ValueError:
            continue
        if math.isfinite(number):
            rows.append((code, unit, value, True, *fix_unit(code, unit, number, known[code])))
    columns = ["code", "unit", "value", "is_lab", "new_value", "new_unit", "note"]
    unit_map = pd.DataFrame(rows, columns=columns)
    con.execute("create table unit_map as select * from unit_map")


def row_check(con, loaded: dict) -> list:
    """Return [(file, rows_in, kept, removed, rejected)] and fail if any row is unaccounted for."""
    table = []
    for name, (rows_in, unreadable) in loaded.items():
        file = f"{name}.csv"
        con.executemany("insert into log values (?, ?, 'rejected', 'line could not be read (wrong layout)', null)",
                        [(file, line) for line in unreadable]) if unreadable else None
        kept = con.execute(f"select count(*) from clean_{name}").fetchone()[0]
        removed, rejected = con.execute("""select count(*) filter (action = 'removed'),
                                                  count(*) filter (action = 'rejected')
                                           from log where file = ?""", [file]).fetchone()
        if rows_in != kept + removed + rejected:
            raise BadInput(f"row check failed for {file}: {rows_in} rows in, but {kept} kept + {removed} "
                           f"removed + {rejected} rejected. Look for an unclosed quote in the file.")
        table.append((file, rows_in, kept, removed, rejected))
    return table
