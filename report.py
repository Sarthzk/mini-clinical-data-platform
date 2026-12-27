"""The data quality report, written in Markdown. It holds counts only, never patient values."""


def build(con, row_table: list) -> str:
    lines = ["# Data quality report", "", "## Rows per file", "",
             "rows in = kept + removed + rejected (the run fails if this is not true)", "",
             "| file | rows in | kept | removed | rejected |", "|---|---|---|---|---|"]
    lines += [f"| {f} | {i:,} | {k:,} | {d:,} | {r:,} |" for f, i, k, d, r in row_table]
    lines += ["", "## Every rule and the rows it affected", "",
              "`removed` and `rejected` rows are not in the dataset. `changed` and `flagged` rows are.",
              "Line numbers for each are in `rejected_rows.csv`.", "",
              "| file | action | reason | rows |", "|---|---|---|---|"]
    lines += [f"| {f} | {a} | {r} | {n:,} |" for f, a, r, n in con.execute(
        "select file, action, reason, count(*) from log group by all order by 1, 2, 3").fetchall()]
    lines += ["", "## Drug names", "", "| name in the file | generic name |", "|---|---|"]
    lines += [f"| {d} | {g}{'' if m else ' (NOT MAPPED)'} |" for d, g, m in con.execute(
        "select DESCRIPTION, drug, mapped from drug_map order by drug, DESCRIPTION").fetchall()]
    return "\n".join(lines) + "\n"
