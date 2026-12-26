"""Build ten awkward, made-up survey files used by the tests.

Each one copies a problem that real survey exports have. Run directly to write
them to a folder:  python tests/stress_files.py out_folder
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import generate_sample_data as gen  # noqa: E402

CB = ["Variable", "Question", "Type", "Labels", "Base"]


def _cb(rows):
    return pd.DataFrame(rows, columns=CB)


def missing_values():
    """40% of cells blank, plus rows that are completely empty."""
    rng = np.random.default_rng(1)
    d = gen.make_data(300, seed=1)
    for c in d.columns[3:]:
        d.loc[rng.random(len(d)) < 0.4, c] = np.nan
    d.loc[5:9, d.columns[1:]] = np.nan
    return d, gen.make_codebook()


def multi_select():
    """Two multi-selects whose names share a first word, one coded 1/blank, one Yes/No text."""
    rng = np.random.default_rng(2)
    n = 240
    d = pd.DataFrame({"ID": range(1, n + 1), "SEG": rng.integers(1, 4, n)})
    for i, p in enumerate((.6, .4, .2), 1):
        d[f"BRAND_AWARE_{i}"] = np.where(rng.random(n) < p, 1, np.nan)
        d[f"BRAND_USED_{i}"] = np.where(rng.random(n) < p / 2, "Yes", "No")
    d["BRAND_AWARE_4"] = np.where(d[[f"BRAND_AWARE_{i}" for i in (1, 2, 3)]].isna().all(axis=1), 1, np.nan)
    rows = [("ID", "Response ID", "id", "", ""), ("SEG", "Segment", "single", "1=A; 2=B; 3=C", "")]
    rows += [(f"BRAND_AWARE_{i}", f"Brands you know: Brand {i}", "multi", "", "") for i in (1, 2, 3)]
    rows += [("BRAND_AWARE_4", "Brands you know: None of these", "multi", "", "")]
    rows += [(f"BRAND_USED_{i}", f"Brands you use: Brand {i}", "multi", "", "") for i in (1, 2, 3)]
    return d, _cb(rows)


def weights():
    """Men are over-sampled 3 to 1 and weighted back to 50:50."""
    d = pd.DataFrame({"ID": range(1, 401), "SEX": [1] * 300 + [2] * 100,
                      "BUY": [1] * 90 + [2] * 210 + [1] * 70 + [2] * 30,
                      "WT": [400 * .5 / 300] * 300 + [400 * .5 / 100] * 100})
    return d, _cb([("ID", "Response ID", "id", "", ""), ("SEX", "Gender", "single", "1=Male; 2=Female", ""),
                   ("BUY", "Would you buy?", "single", "1=Yes; 2=No", ""), ("WT", "Weight", "weight", "", "")])


def odd_headers():
    """Extra spaces, mixed case, a duplicate column and different sheet names."""
    d = gen.make_data(150, seed=4)
    d = d.rename(columns={"Q3": " q3 ", "Q7": "Q7\n", "Q9": "q9"})
    d.insert(6, "Q3 ", d[" q3 "])
    cb = gen.make_codebook().rename(columns={"Variable": " variable ", "Labels": "LABELS", "Type": "type "})
    return d, cb


def fifty_thousand():
    """50,000 rows, built by repeating a 2,000-row sample with new IDs."""
    d = gen.make_data(2000, seed=5)
    d = pd.concat([d] * 25, ignore_index=True)
    d["RespID"] = range(1, len(d) + 1)
    return d, gen.make_codebook()


def no_codebook():
    d = gen.make_data(120, seed=6)
    return d, None


def special_codes():
    """99 = Don't know on a 1-5 scale and on a 0-10 score."""
    rng = np.random.default_rng(7)
    n = 200
    d = pd.DataFrame({"ID": range(n), "SAT": rng.integers(1, 6, n), "REC": rng.integers(0, 7, n)})
    d.loc[:39, ["SAT", "REC"]] = 99
    return d, _cb([("ID", "Response ID", "id", "", ""),
                   ("SAT", "Satisfaction", "scale", "1=Very low; 2=Low; 3=Neutral; 4=High; 5=Very high; 99=Don't know", ""),
                   ("REC", "Likelihood to recommend (0-10)", "nps", "99=Don't know", "")])


def zero_is_an_answer():
    """Q2 is 'number of children' and 0 means none. Nobody refused consent."""
    d = pd.DataFrame({"ID": range(100), "Q1": [1, 2] * 50, "Q2": [0] * 60 + [1] * 25 + [2] * 15})
    return d, _cb([("ID", "Response ID", "id", "", ""), ("Q1", "Gender", "single", "1=Male; 2=Female", ""),
                   ("Q2", "Number of children", "single", "0=None; 1=One; 2=Two or more", "")])


def text_in_numbers():
    """Typed answers: '12,000', '45%', 'n/a', 'about 5', and labels instead of codes."""
    d = pd.DataFrame({"ID": range(1, 9), "GEN": ["Male", "Female", 1, 2, "male ", "2", "?", None],
                      "SPEND": ["12,000", 5000, "n/a", "7000", None, "about 5", 9000, "Rs 3,000"],
                      "SHARE": ["45%", 50, "0.5", 120, "n/a", 10, 20, 30]})
    return d, _cb([("ID", "Response ID", "id", "", ""), ("GEN", "Gender", "single", "1=Male; 2=Female", ""),
                   ("SPEND", "Monthly spend", "numeric", "", ""), ("SHARE", "Share of patients", "percent", "", "")])


def wide_banner():
    """A 30-category question, so significance letters run past Z."""
    rng = np.random.default_rng(10)
    n = 1500
    city = np.repeat(np.arange(1, 31), 50)
    yes = rng.random(n) < np.where(city == 30, .9, .3)
    d = pd.DataFrame({"ID": range(n), "CITY": city, "USE": np.where(yes, 1, 2)})
    return d, _cb([("ID", "Response ID", "id", "", ""),
                   ("CITY", "City", "single", "; ".join(f"{i}=City {i}" for i in range(1, 31)), ""),
                   ("USE", "Uses product", "single", "1=Yes; 2=No", "")])


ALL = {f.__name__: f for f in (missing_values, multi_select, weights, odd_headers, fifty_thousand, no_codebook,
                               special_codes, zero_is_an_answer, text_in_numbers, wide_banner)}


def write(name: str, folder: Path) -> Path:
    data, cb = ALL[name]()
    path = Path(folder) / f"{name}.xlsx"
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        data.to_excel(xw, sheet_name=" data " if name == "odd_headers" else "Data", index=False)
        if cb is not None:
            cb.to_excel(xw, sheet_name="CODEBOOK" if name == "odd_headers" else "Codebook", index=False)
    return path


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "stress_files")
    out.mkdir(parents=True, exist_ok=True)
    for name in ALL:
        print(write(name, out))
