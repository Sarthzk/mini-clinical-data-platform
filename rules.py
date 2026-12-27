"""Every medical assumption lives here, so it can be reviewed in one place."""
import csv
import re
from pathlib import Path

LONG_TEXT = 200          # longer text values are ECG images and waveforms we cannot check for identifiers
HBA1C = "4548-4"
HBA1C_MAX = 25.0         # percent; above this (or 0 and below) is not a real result
UNIT_ALIASES = {"[iU]/L": "U/L"}
EGFR = "33914-3"
PROTEIN = "2885-2"       # serum total protein, normally 6-8 g/dL
GLOBULIN = "10834-0"     # serum globulin, normally 2-4 g/dL


def lab_units() -> dict:
    with open(Path(__file__).parent / "reference" / "lab_units.csv", encoding="utf-8") as f:
        return {r["code"]: r["unit"] for r in csv.DictReader(f)}


def fix_unit(code: str, unit: str, value: float, expected: str):
    """Return (value, unit, note). unit is None when the row must be rejected."""
    if unit == expected:
        if code == PROTEIN and unit == "g/dL" and value > 20:
            return value / 10, unit, "protein labelled g/dL but value is in g/L: divided by 10"
        return value, unit, None
    if UNIT_ALIASES.get(unit) == expected:
        return value, expected, f"unit {unit} renamed to {expected}"
    if code == EGFR and unit == "mL/min":
        return value, expected, "eGFR unit mL/min renamed to the per-1.73m2 unit"
    if unit == "g/L" and expected == "g/dL" and code in (PROTEIN, GLOBULIN):
        if code == GLOBULIN and value < 10:
            return value, expected, "globulin labelled g/L but value is in g/dL: relabelled"
        return value / 10, expected, "converted g/L to g/dL"
    return value, None, None


# Products whose name holds no ingredient. Matched as whole words.
BRANDS = {
    "camila": "norethindrone", "errin": "norethindrone", "jolivette": "norethindrone",
    "estrostep": "ethinyl estradiol / norethindrone", "norinyl": "mestranol / norethindrone",
    "levora": "ethinyl estradiol / levonorgestrel", "seasonique": "ethinyl estradiol / levonorgestrel",
    "natazia": "dienogest / estradiol valerate", "yaz": "drospirenone / ethinyl estradiol",
    "trinessa": "ethinyl estradiol / norgestimate", "ortho tri-cyclen": "ethinyl estradiol / norgestimate",
    "mirena": "levonorgestrel", "kyleena": "levonorgestrel", "liletta": "levonorgestrel",
    "nuvaring": "ethinyl estradiol / etonogestrel", "pulmozyme": "dornase alfa", "verzenio": "abemaciclib",
}
# Here the second word is part of the drug, not a salt to strip.
KEEP_WHOLE = {"sodium chloride", "ferrous sulfate", "calcium carbonate"}
SALTS = (r"hydrochloride|hydrocholoride|sodium|potassium|sulfate|bitartrate|tartrate|maleate|"
         r"succinate|bromide|hydrobromide|monohydrate|porcine|modified|macrocrystals")
STRENGTH = r"\b\d+(\.\d+)?(/\d+(\.\d+)?)?\s*(mg|mcg|ml|unt|g)(\s*/\s*(ml|mg|actuat|hr))?(?![a-z])"
FORM = (r"\b(oral|injectable|injection|prefilled|extended release|delayed release|metered|dry powder|"
        r"topical|transdermal|drug implant|chewable|pen injector|auto-injector|inhalation|inhalant|"
        r"mucosal|intrauterine|vaginal|\d+ day pack)\b.*")


def generic_name(description: str):
    """Return (generic name, mapped). Combination drugs become 'a / b' in alphabetical order."""
    text = description.lower()
    for brand, ingredients in BRANDS.items():
        if re.search(rf"\b{brand}\b", text):
            return ingredients, True
    pack = "day pack" in text or "intrauterine system" in text   # unknown brand-only product
    text = re.sub(r"\[.*?\]|\bnda\d+\b|abuse-deterrent|\b\d+\s*(hr|day|actuat)\b", " ", text)
    text = re.sub(STRENGTH, " ", text)
    text = re.sub(FORM, " ", text)
    parts = set()
    for part in text.split("/"):
        part = " ".join(part.split())
        if part not in KEEP_WHOLE:
            part = " ".join(re.sub(rf"\b({SALTS})\b", " ", part).split())
        if part:
            parts.add(part)
    if not parts or pack:
        return description.lower(), False
    return " / ".join(sorted(parts)), True
