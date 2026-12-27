# Design, limits and AI log

## Design
One command loads the four files into DuckDB in memory, cleans them, replaces identity, checks for leaks
and only then saves. Raw data is never written to disk.

Three checks make the result hard to get silently wrong:

1. **Every row is accounted for.** Rows in (counted by a second CSV parser) must equal kept + removed + rejected.
2. **Nothing is saved until it is safe.** Only an approved list of columns is allowed, and the output is
   searched for every raw identifier.
3. **The answer is calculated twice.** `check_answer.py` reads the raw files with only the standard library.
   The report says whether it matches the clean dataset. This is our added feature: the idea is the
   "double programming" used to check clinical trial analyses, where two people code a result separately.

The units were the surprise: serum protein was labelled g/dL with values of 60-80, and globulin g/L with
values of 2-3.5, on the same number of rows. The labels look swapped. Both are fixed, logged and listed.

## Limits
Synthetic patients from one state, so the answer says nothing about real people or whether metformin works.
It counts "had at least one HbA1c above 5.7% later", not control or improvement. IDs and shifted dates
lower the risk of identification but do not remove it.

## Several queries that reveal one person
A limit of 10 stops one small query, not two large ones. If "diabetes and metformin" and "diabetes,
metformin and a later test" differ by one, subtracting them describes one person. Changing a threshold
from 5.7 to 5.8 does the same. We would:

1. Run queries through a server, so users cannot open the database, and log each query per user.
2. Compare each new set of patients with earlier ones; refuse if they differ by 1 to 9 patients.
3. Refuse a count when the *rest* of the population would be under 10.
4. Offer fixed cut-offs and age bands instead of free numbers, and round counts to the nearest 5.
5. Limit queries per user. Since users can work together, add random noise (differential privacy)
   if the data were real.

## Left out, and why
No web server, frontend, logins or Docker: the brief needs a way to query, not a product. No mmol/mol
conversion and no combined-query blocking code (the brief asks for an explanation).

## AI log
**Used Claude Code for:** reading the brief, profiling the data, proposing cleaning rules, writing the code,
tests and these documents, and the demo video (real command output with a computer voice). I approved the rules and the phased plan before code was written.

**What it got wrong:**

- A test with one broken line crashed the loader. The AI first blamed DuckDB's format auto-detection.
  The real cause was mixed line endings in the test file it had generated. It now stops with a clear message.
- Its drug-name rules missed the salt "hydrobromide", found by reading the full list of mapped names.
- Its first cleaning query joined a table to itself and failed on an ambiguous column name.
- Its first row check ended in a raw traceback on an unclosed quote.

**What I changed or rejected:**

- My own starting rule was to generalise dates. We rejected it, because the question needs day order,
  and shifted dates instead.
- Saving whole rejected rows was rejected, because they contain identifiers.
- Open SQL access for researchers was rejected in favour of a count-only tool.
