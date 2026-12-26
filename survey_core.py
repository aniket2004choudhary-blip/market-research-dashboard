"""Core logic: read a coded survey Excel, apply its codebook, filter and summarise.

Kept free of any UI code so it can be tested and reused (the Streamlit app, the
exports and the AI features all use it).
"""
from __future__ import annotations

import io
import math
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

TYPES = {"id", "text", "single", "multi", "numeric", "percent", "scale", "nps", "weight", "consent"}
CODED = ("single", "scale", "consent")
NUMERIC = ("numeric", "percent", "nps", "weight")

MIN_BASE = 30                       # columns smaller than this are flagged as low base
MAX_UPLOAD_MB = 50
MAX_UNZIPPED_MB = 400               # an .xlsx is a zip: stops "zip bomb" files
MAX_ROWS = 200_000
MAX_COLUMNS = 1_000

DONT_KNOW = re.compile(r"\b(don'?t know|do not know|not sure|can'?t say|not applicable|n/?a|refused|no answer)\b", re.I)
NO_CONSENT = re.compile(r"\b(do(es)? not consent|don'?t consent|did not consent|no consent|declined? to take part)\b", re.I)
YES_WORDS = {"1", "yes", "y", "true", "x", "selected", "checked", "✓"}
NO_WORDS = {"0", "no", "n", "false", "not selected", "unchecked"}


class SurveyError(ValueError):
    """A problem with the uploaded file, worded for the person who uploaded it."""


@dataclass
class Question:
    var: str
    text: str
    qtype: str
    labels: dict[int, str] = field(default_factory=dict)
    base: str = ""                              # e.g. "Q7=1": who was asked
    missing: set[int] = field(default_factory=set)   # codes such as 99 = Don't know

    def label(self, code) -> str:
        if pd.isna(code):
            return "No answer"
        try:
            return self.labels.get(int(code), f"Code {int(code)} (not in codebook)")
        except (TypeError, ValueError):
            return str(code)

    @property
    def scale_labels(self) -> dict[int, str]:
        """Labels that are real points on the scale, without Don't know codes."""
        return {c: t for c, t in self.labels.items() if c not in self.missing}


@dataclass
class Survey:
    data: pd.DataFrame              # consenting respondents only
    questions: dict[str, Question]
    total: int
    no_consent: int
    groups: dict[str, list[str]]    # multi-select stem -> its columns
    weight: str | None = None       # name of the weight column, if the file has one
    load_issues: list[tuple] = field(default_factory=list)   # (RespID, question, issue, value)


# ---------------- Loading ----------------
def parse_labels(text) -> dict[int, str]:
    """'1=Male; 2=Female' -> {1: 'Male', 2: 'Female'}"""
    out: dict[int, str] = {}
    if not isinstance(text, str):
        return out
    for part in re.split(r"[;\n]", text):
        if "=" in part:
            code, label = part.split("=", 1)
            try:
                out[int(float(code.strip()))] = label.strip()
            except (ValueError, OverflowError):
                continue
    return out


def _to_number(value):
    """'12,000' -> 12000, '45%' -> 45, 'Rs 3,000' -> 3000, 'about 5' -> None."""
    if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
        return float(value) if np.isfinite(value) else None
    text = re.sub(r"^(rs\.?|inr|usd|\$|₹|€|£)\s*", "", str(value).strip().lower())
    text = text.rstrip("%").replace(",", "").strip()
    if not re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)", text):
        return None
    return float(text)


def _clean_column(s: pd.Series, q: Question) -> tuple[pd.Series, list]:
    """Turn one column into numbers. Returns (clean column, [(row index, bad value)])."""
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
        out = s.astype(float).replace([np.inf, -np.inf], np.nan)
        if q.qtype in CODED or q.qtype == "multi":
            broken = out.notna() & (out % 1 != 0)
            return out.mask(broken), [(i, s[i]) for i in out.index[broken]]
        return out, []
    by_label = {t.strip().lower(): c for c, t in q.labels.items()}

    def one(v):
        if pd.isna(v) or str(v).strip() == "":
            return np.nan
        word = str(v).strip().lower()
        if word in by_label:
            return float(by_label[word])
        if q.qtype == "multi":
            return 1.0 if word in YES_WORDS else 0.0 if word in NO_WORDS else None
        num = _to_number(v)
        if num is not None and q.qtype in CODED and num % 1:
            return None
        return num

    unique = {v: one(v) for v in s.dropna().unique()}
    bad_values = {v for v, n in unique.items() if n is None}
    out = s.map(lambda v: np.nan if pd.isna(v) or v in bad_values else unique[v]).astype(float)
    return out, [(i, s[i]) for i in s.index[s.isin(bad_values)]]


def infer_codebook(df: pd.DataFrame) -> pd.DataFrame:
    """Fallback when the file has no Codebook sheet: guess a type per column."""
    rows = []
    for i, col in enumerate(df.columns):
        s = df[col].dropna()
        name = str(col).strip().lower()
        if i == 0 or name in ("respid", "respondent id", "response id"):
            t = "id"
        elif s.empty or not pd.api.types.is_numeric_dtype(s):
            t = "text"
        elif name in ("weight", "wt", "wgt"):
            t = "weight"
        elif s.nunique() <= 12 and (s % 1 == 0).all():
            t = "single"
        elif s.between(0, 100).all():
            t = "percent"
        else:
            t = "numeric"
        rows.append((col, col, t, "", ""))
    return pd.DataFrame(rows, columns=["Variable", "Question", "Type", "Labels", "Base"])


def _read_sheets(file) -> dict[str, pd.DataFrame]:
    raw = Path(file).read_bytes() if isinstance(file, (str, Path)) else file.read()
    if len(raw) > MAX_UPLOAD_MB * 1024 ** 2:
        raise SurveyError(f"The file is over {MAX_UPLOAD_MB} MB. Please upload a smaller one.")
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_MB * 1024 ** 2:
                raise SurveyError("The file unpacks to an unsafe size, so it was not opened.")
        return pd.read_excel(io.BytesIO(raw), sheet_name=None, engine="openpyxl")
    except SurveyError:
        raise
    except Exception as e:
        raise SurveyError("This does not look like a valid .xlsx file. "
                          "Open it in Excel, save it as .xlsx and try again.") from e


def _match_columns(data: pd.DataFrame) -> pd.DataFrame:
    """Trim headers and drop repeats of the same column name."""
    data = data.copy()
    data.columns = [re.sub(r"\s+", " ", str(c)).strip() for c in data.columns]
    return data.loc[:, ~pd.Index([c.lower() for c in data.columns]).duplicated()]


def multi_stem(var: str) -> str:
    """'Q16_1' -> 'Q16', 'BRAND_AWARE_2' -> 'BRAND_AWARE'"""
    return var.rsplit("_", 1)[0]


def load_survey(file) -> Survey:
    sheets = _read_sheets(file)
    names = {str(k).strip().lower(): k for k in sheets}
    data = _match_columns(sheets[names.get("data", list(sheets)[0])]).dropna(how="all")
    if data.empty or data.shape[1] < 2:
        raise SurveyError("The Data sheet is empty. It needs one row per respondent and one column per question.")
    if len(data) > MAX_ROWS or data.shape[1] > MAX_COLUMNS:
        raise SurveyError(f"The file has {len(data):,} rows and {data.shape[1]:,} columns. "
                          f"The limit is {MAX_ROWS:,} rows and {MAX_COLUMNS:,} columns.")
    data = data.reset_index(drop=True)

    cb = sheets[names["codebook"]].copy() if "codebook" in names else infer_codebook(data)
    cb.columns = [str(c).strip().title() for c in cb.columns]
    if "Variable" not in cb.columns:
        raise SurveyError("The Codebook sheet needs a column called Variable.")
    lookup = {c.lower(): c for c in data.columns}

    def cell(row, name):
        v = row.get(name)
        return "" if v is None or pd.isna(v) else str(v).strip()

    questions: dict[str, Question] = {}
    rename, issues = {}, []
    for _, r in cb.iterrows():
        var = re.sub(r"\s+", " ", cell(r, "Variable"))
        if not var or var in questions:
            continue
        if var.lower() not in lookup:
            issues.append(("(codebook)", var, "In the codebook but not in the data", ""))
            continue
        rename[lookup[var.lower()]] = var
        qtype = cell(r, "Type").lower() or "single"
        if qtype not in TYPES:
            issues.append(("(codebook)", var, f"Unknown type '{qtype[:30]}', treated as single", ""))
            qtype = "single"
        labels = parse_labels(r.get("Labels"))
        missing = {c for c, t in labels.items() if DONT_KNOW.search(t)} if qtype in ("scale", "nps", "numeric", "percent") else set()
        questions[var] = Question(var, cell(r, "Question") or var, qtype, labels, cell(r, "Base"), missing)
    if not questions:
        raise SurveyError("None of the Codebook variables match a column in the Data sheet. "
                          "Check that the names are spelled the same.")
    data = data.rename(columns=rename)

    id_col = next((v for v, q in questions.items() if q.qtype == "id"), data.columns[0])
    for var, q in questions.items():
        if q.qtype in CODED + NUMERIC + ("multi",):
            data[var], bad = _clean_column(data[var], q)
            issues += [(data.at[i, id_col], var, "Could not be read as an answer, left out", str(v)[:60]) for i, v in bad]

    total, no_consent = len(data), 0
    for var, q in questions.items():
        refused = [c for c, t in q.labels.items() if NO_CONSENT.search(t)] if q.qtype in ("single", "consent") else []
        if refused:
            mask = data[var].isin(refused)
            no_consent += int(mask.sum())
            data = data.loc[~mask].copy()
            for c in refused:
                q.labels.pop(c)

    weight = next((v for v, q in questions.items() if q.qtype == "weight"), None)
    if weight:
        bad = data[weight].isna() | (data[weight] < 0)
        issues += [(data.at[i, id_col], weight, "Weight is blank or negative, so this person counts as 0", "")
                   for i in data.index[bad]]
        data[weight] = data[weight].mask(bad, 0.0)
        if data[weight].sum() <= 0:
            raise SurveyError(f"The weight column {weight} adds up to zero.")

    groups: dict[str, list[str]] = {}
    for var, q in questions.items():
        if q.qtype == "multi":
            groups.setdefault(multi_stem(var), []).append(var)
    return Survey(data, questions, total, no_consent, groups, weight, issues)


# ---------------- Filters and bases ----------------
def apply_filters(df: pd.DataFrame, filters: dict[str, list[int]]) -> pd.DataFrame:
    for var, codes in filters.items():
        if codes:
            df = df[df[var].isin(codes)]
    return df


BASE_PART = re.compile(r"^\s*(.+?)\s*(!=|>=|<=|=|>|<)\s*(-?[\d.]+(?:\s*,\s*-?[\d.]+)*)\s*$")


def parse_base(base: str) -> list[tuple[str, str, list[float]]]:
    """'Q7=1 and Q3=1,2' -> [('Q7', '=', [1.0]), ('Q3', '=', [1.0, 2.0])]"""
    parts = []
    for piece in re.split(r"\s+and\s+|&", base or "", flags=re.I):
        m = BASE_PART.match(piece)
        if m:
            parts.append((m[1], m[2], [float(x) for x in m[3].split(",")]))
    return parts


def base_mask(df: pd.DataFrame, q: Question) -> pd.Series | None:
    """Who should have answered this question, or None if everyone."""
    parts = [p for p in parse_base(q.base) if p[0] in df]
    if not parts:
        return None
    mask = pd.Series(True, index=df.index)
    for var, op, vals in parts:
        s = pd.to_numeric(df[var], errors="coerce")
        mask &= {"=": s.isin(vals), "!=": s.notna() & ~s.isin(vals), ">": s > vals[0], "<": s < vals[0],
                 ">=": s >= vals[0], "<=": s <= vals[0]}[op]
    return mask


def base_of(df: pd.DataFrame, q: Question) -> pd.Series:
    """Usable answers: not blank, not Don't know, and possible (0-10 for NPS, 0-100 for percent)."""
    s = pd.to_numeric(df[q.var], errors="coerce") if q.qtype != "text" else df[q.var]
    s = s.dropna()
    if q.qtype == "text":
        return s
    if q.missing:
        s = s[~s.isin(q.missing)]
    if q.qtype == "nps":
        s = s[s.between(0, 10)]
    elif q.qtype == "percent":
        s = s[s.between(0, 100)]
    elif q.qtype == "scale" and q.labels:
        s = s[s.isin(q.scale_labels)]
    return s


def _w(df: pd.DataFrame, index, weight: str | None) -> np.ndarray:
    """Weights for these rows. Without a weight column everyone counts as 1."""
    return np.ones(len(index)) if not weight else df.loc[index, weight].to_numpy(float)


def effective_base(w) -> float:
    """Kish effective sample size: how many unweighted people the weighted ones are worth."""
    w = np.asarray(w, float)
    return float(w.sum() ** 2 / (w ** 2).sum()) if (w ** 2).sum() > 0 else 0.0


# ---------------- Summaries (n is always real people; percentages use weights) ----------------
def single_summary(df: pd.DataFrame, q: Question, weight: str | None = None) -> pd.DataFrame:
    s = df[q.var].dropna().astype(int)
    codes = sorted(set(q.labels) | set(s.unique()))
    counts = s.value_counts().reindex(codes, fill_value=0)
    w = pd.Series(_w(df, s.index, weight), index=s.index)
    sums = w.groupby(s).sum().reindex(codes, fill_value=0.0)
    out = pd.DataFrame({"Answer": [q.label(c) for c in codes], "Count": counts.values})
    out["Percent"] = (sums.values / (w.sum() or 1) * 100).round(1)
    return out


def multi_answered(df: pd.DataFrame, survey: Survey, stem: str) -> pd.Series:
    """People who answered a pick-all question: any cell filled in, inside its base."""
    cols = survey.groups[stem]
    answered = df[cols].notna().any(axis=1)
    mask = base_mask(df, survey.questions[cols[0]])
    return answered if mask is None else answered & mask


def multi_summary(df: pd.DataFrame, survey: Survey, stem: str) -> pd.DataFrame:
    """Share of people who picked each option. Shares can add to more than 100%."""
    cols = survey.groups[stem]
    sub = df[multi_answered(df, survey, stem)]
    w = _w(sub, sub.index, survey.weight)
    rows = []
    for c in cols:
        option = survey.questions[c].text.split(":", 1)[-1].strip()
        hit = (sub[c] == 1).to_numpy()
        rows.append((option, int(hit.sum()), round(float((hit * w).sum() / (w.sum() or 1) * 100), 1)))
    return pd.DataFrame(rows, columns=["Answer", "Count", "Percent"]).sort_values("Percent")


def _weighted_median(x: np.ndarray, w: np.ndarray) -> float:
    if np.allclose(w, w[0]):
        return float(np.median(x))
    order = np.argsort(x)
    cum = np.cumsum(w[order])
    return float(x[order][np.searchsorted(cum, cum[-1] / 2)])


def numeric_stats(df: pd.DataFrame, q: Question, weight: str | None = None) -> dict:
    s = base_of(df, q)
    w = _w(df, s.index, weight)
    if s.empty or w.sum() == 0:
        return {"n": 0}
    x = s.to_numpy(float)
    return {"n": len(s), "mean": float(np.average(x, weights=w)), "median": _weighted_median(x, w),
            "min": float(x.min()), "max": float(x.max())}


def scale_stats(df: pd.DataFrame, q: Question, weight: str | None = None) -> dict:
    s = base_of(df, q)
    w = _w(df, s.index, weight)
    if s.empty or w.sum() == 0:
        return {"n": 0, "mean": np.nan, "top2": np.nan}
    top = max(q.scale_labels) if q.scale_labels else s.max()
    return {"n": len(s), "mean": float(np.average(s, weights=w)),
            "top2": float(np.average(s >= top - 1, weights=w) * 100)}


def nps(df: pd.DataFrame, q: Question, weight: str | None = None) -> dict:
    s = base_of(df, q)
    w = _w(df, s.index, weight)
    if s.empty or w.sum() == 0:
        return {"n": 0}
    pro = float(np.average(s >= 9, weights=w) * 100)
    det = float(np.average(s <= 6, weights=w) * 100)
    return {"n": len(s), "nps": pro - det, "promoters": pro, "passives": 100 - pro - det, "detractors": det}


def crosstab(df: pd.DataFrame, rq: Question, cq: Question, pct: str = "column", weight: str | None = None) -> pd.DataFrame:
    sub = df[[rq.var, cq.var]].dropna().astype(int)
    rcodes = sorted(set(rq.labels) | set(sub[rq.var].unique()))
    ccodes = sorted(set(cq.labels) | set(sub[cq.var].unique()))
    w = _w(df, sub.index, None if pct == "count" else weight)
    t = (pd.Series(w, index=sub.index).groupby([sub[rq.var], sub[cq.var]]).sum()
         .unstack(fill_value=0.0).reindex(index=rcodes, columns=ccodes, fill_value=0.0).fillna(0.0))
    t.index = pd.Index([rq.label(c) for c in rcodes], name=rq.var)
    t.columns = pd.Index([cq.label(c) for c in ccodes], name=cq.var)
    t["Total"] = t.sum(axis=1)
    t.loc["Total"] = t.sum()
    if pct == "count":
        return t.astype(int)
    if pct == "column":
        t = t / t.loc["Total"].replace(0, np.nan)
    elif pct == "row":
        t = t.div(t["Total"].replace(0, np.nan), axis=0)
    else:
        t = t / (t.at["Total", "Total"] or 1)
    return (t * 100).fillna(0).round(1)


def labelled(df: pd.DataFrame, survey: Survey) -> pd.DataFrame:
    """Copy of the data with codes replaced by their labels."""
    out = df.copy()
    for var, q in survey.questions.items():
        if q.qtype in CODED and q.labels and var in out:
            names = {v: q.label(v) for v in out[var].dropna().unique()}
            out[var] = out[var].map(names)
    return out


def csv_safe(df: pd.DataFrame) -> pd.DataFrame:
    """Stop text answers that start with = + - @ from running as formulas in Excel."""
    out = df.copy()
    for c in out.columns:
        if not pd.api.types.is_numeric_dtype(out[c]):
            out[c] = out[c].map(lambda v: "'" + v if isinstance(v, str) and v[:1] in "=+-@\t\r" else v)
    return out


def base_text(q: Question, survey: Survey) -> str:
    """'Q7=1' -> 'Asked only if Q7 = Yes'"""
    parts = parse_base(q.base)
    if not parts:
        return f"Asked if {q.base}" if q.base else "Asked to everyone"
    words = []
    for var, op, vals in parts:
        bq = survey.questions.get(var)
        names = [bq.label(v) if bq and bq.labels else f"{v:g}" for v in vals]
        words.append(f"{var} {op} {' or '.join(names)}")
    return "Asked only if " + " and ".join(words)


# ---------------- Data quality ----------------
def quality_checks(survey: Survey) -> pd.DataFrame:
    """Everything odd about the file, one row per problem."""
    df, issues = survey.data, list(survey.load_issues)
    id_col = next((v for v, q in survey.questions.items() if q.qtype == "id"), df.columns[0])
    ids = df[id_col]
    dup = ids[ids.notna() & ids.duplicated(keep=False)]
    issues += [(v, id_col, "Response ID used more than once", int(k)) for v, k in dup.value_counts().items()]

    for var, q in survey.questions.items():
        s = df[var]
        if q.qtype in ("single", "scale") and q.labels:
            bad, why = s.dropna()[~s.dropna().isin(q.labels)], "Code not in codebook"
        elif q.qtype == "percent":
            bad, why = s[((s < 0) | (s > 100)) & ~s.isin(q.missing)], "Percent outside 0-100, left out of averages"
        elif q.qtype == "nps":
            bad, why = s[((s < 0) | (s > 10)) & ~s.isin(q.missing)], "Score outside 0-10, left out of NPS"
        else:
            bad, why = s.iloc[0:0], ""
        issues += [(ids[i], var, why, v) for i, v in bad.items()]

        in_base = base_mask(df, q)
        if q.base and in_base is None:
            issues.append(("(codebook)", var, f"Base '{q.base[:40]}' could not be read", ""))
        elif in_base is not None:
            n_out, n_blank = int((~in_base & s.notna()).sum()), int((in_base & s.isna()).sum())
            if n_out:
                issues.append(("(several)", var, f"Answered by {n_out} people outside base {q.base}", ""))
            if n_blank and q.qtype not in ("text", "multi"):
                issues.append(("(several)", var, f"{n_blank} blanks inside base {q.base}", ""))
    return pd.DataFrame(issues, columns=["RespID", "Question", "Issue", "Value"]).astype({"Value": str, "RespID": str})


def quality_report(survey: Survey) -> dict:
    """A one-look summary shown when a file is uploaded."""
    df, checks = survey.data, quality_checks(survey)
    asked = [(v, q) for v, q in survey.questions.items() if q.qtype not in ("id", "text", "multi", "weight")]
    cells = blanks = 0
    worst = []
    for v, q in asked:
        mask = base_mask(df, q)
        s = df[v] if mask is None else df.loc[mask, v]
        cells, blanks = cells + len(s), blanks + int(s.isna().sum())
        if len(s):
            worst.append((v, round(float(s.isna().mean() * 100), 1)))
    scales = [v for v, q in asked if q.qtype == "scale" and not q.base]
    straight = 0
    if len(scales) >= 4:
        rows = df[scales].dropna()
        straight = int((rows.nunique(axis=1) == 1).sum())
    rep = {"respondents": survey.total, "analysed": len(df), "no_consent": survey.no_consent,
           "issues": len(checks), "blank_pct": round(blanks / cells * 100, 1) if cells else 0.0,
           "most_blank": sorted(worst, key=lambda x: -x[1])[:3], "straight_liners": straight,
           "straight_checked": len(scales) >= 4}
    if survey.weight:
        w = df[survey.weight]
        rep["weight"] = {"column": survey.weight, "min": float(w.min()), "max": float(w.max()),
                         "effective_n": round(effective_base(w)),
                         "efficiency_pct": round(effective_base(w) / max(len(df), 1) * 100)}
    return rep


# ---------------- Significance testing ----------------
def _norm_cdf(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def prop_ztest(p1: float, n1: float, p2: float, n2: float) -> float:
    """Two-sided p-value for a gap between two shares (0-1), pooled z-test.
    With weights, n is the effective base."""
    if min(n1, n2) <= 0:
        return 1.0
    p = (p1 * n1 + p2 * n2) / (n1 + n2)
    se = (p * (1 - p) * (1 / n1 + 1 / n2)) ** 0.5
    return 1.0 if se == 0 else 2 * (1 - _norm_cdf(abs(p1 - p2) / se))


def column_letter(i: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA, like Excel columns."""
    out = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        out = chr(65 + r) + out
    return out


def sig_crosstab(df: pd.DataFrame, rq: Question, cq: Question, alpha: float = 0.05, weight: str | None = None):
    """Column % with market-research style significance letters.

    Each column gets a letter (A, B, C...). A cell marked "B" is significantly
    higher than the same row in column B (two-proportion z-test). Returns
    (table of strings, column info, raw column % table).
    """
    counts = crosstab(df, rq, cq, "count")
    body = counts.drop(index="Total").drop(columns="Total")
    keep_c = body.columns[body.sum() > 0]
    keep_r = body.index[body.sum(axis=1) > 0]
    sub = df[[rq.var, cq.var]].dropna().astype(int)
    w = pd.Series(_w(df, sub.index, weight), index=sub.index)
    col_name = sub[cq.var].map({c: cq.label(c) for c in sub[cq.var].unique()})
    eff = {c: effective_base(w[col_name == c]) for c in keep_c}
    bases = body.sum()[keep_c]
    letters = [column_letter(i) for i in range(len(keep_c))]
    wsum = pd.Series(w, index=sub.index).groupby([sub[rq.var].map({c: rq.label(c) for c in sub[rq.var].unique()}),
                                                  col_name]).sum().unstack(fill_value=0.0)
    wsum = wsum.reindex(index=keep_r, columns=keep_c, fill_value=0.0).fillna(0.0)
    pct = wsum / wsum.sum().replace(0, np.nan) * 100
    pct = pct.fillna(0.0)
    out = pct.round(0).astype(int).astype(str) + "%"
    joiner = "" if len(keep_c) <= 26 else ","
    for r in keep_r:
        for c in keep_c:
            higher = [letters[j] for j, c2 in enumerate(keep_c)
                      if c != c2 and bases[c] >= MIN_BASE and bases[c2] >= MIN_BASE and pct.at[r, c] > pct.at[r, c2]
                      and prop_ztest(pct.at[r, c] / 100, eff[c], pct.at[r, c2] / 100, eff[c2]) < alpha]
            if higher:
                out.at[r, c] += " " + joiner.join(higher)
    info = pd.DataFrame({"Letter": letters, "Column": list(keep_c), "Base": bases.values.astype(int),
                         "Low base": ["yes" if b < MIN_BASE else "" for b in bases.values]})
    if weight:
        info["Effective base"] = [round(eff[c]) for c in keep_c]
    out.columns = [f"{c} ({l})" for c, l in zip(keep_c, letters)]
    return out, info, pct


# ---------------- Key findings ----------------
def _banners(survey: Survey, exclude: set) -> list[Question]:
    """Single-choice questions with 2-6 answers, used to split the sample."""
    return [q for v, q in survey.questions.items()
            if q.qtype == "single" and 2 <= len(q.labels) <= 6 and v not in exclude]


PROFILE = re.compile(r"\b(gender|sex|age|region|zone|city|state|specialty|segment)\b", re.I)   # who people are, not what they think


def _target(q: Question):
    """What to compare between groups: top-2 box for scales, the first answer for singles."""
    if q.qtype == "scale":
        top = max(q.scale_labels)
        return (lambda s: s >= top - 1), "rate it in the top two boxes"
    first = min(q.labels)
    return (lambda s: s == first), f"say {q.labels[first]}"


def biggest_gap(df: pd.DataFrame, survey: Survey) -> dict | None:
    """The largest gap between two respondent groups that survives a multiple-testing correction.

    Checking hundreds of pairs at 95% would throw up "significant" gaps by luck, so the
    5% threshold is divided by the number of pairs checked (Bonferroni).
    """
    targets = [q for q in survey.questions.values() if q.qtype in ("single", "scale")
               and 2 <= len(q.scale_labels) <= 5 and not PROFILE.search(q.text)]
    best, checked = [], 0
    for t in targets:
        hit, phrase = _target(t)
        s = base_of(df, t)
        for b in _banners(survey, {t.var}):
            if b.var in {p[0] for p in parse_base(t.base)}:
                continue                      # splitting by the filter question is trivially true
            groups = {}
            for code, label in b.labels.items():
                x = s[df.loc[s.index, b.var] == code]
                if len(x) >= MIN_BASE:
                    w = _w(df, x.index, survey.weight)
                    if w.sum() > 0:
                        groups[label] = (float(np.average(hit(x), weights=w)), effective_base(w), len(x))
            checked += len(groups) * (len(groups) - 1) // 2
            if len(groups) >= 2:
                hi, lo = max(groups, key=lambda g: groups[g][0]), min(groups, key=lambda g: groups[g][0])
                p = prop_ztest(*groups[hi][:2], *groups[lo][:2])
                best.append(dict(gap=groups[hi][0] - groups[lo][0], p=p, target=t, banner=b, hi=hi, lo=lo,
                                 p_hi=groups[hi][0], p_lo=groups[lo][0], n_hi=groups[hi][2], n_lo=groups[lo][2],
                                 phrase=phrase))
    real = [g for g in best if g["p"] < 0.05 / max(checked, 1)]
    if not real:
        return None
    top = max(real, key=lambda g: g["gap"])
    top["checked"] = checked
    return top


def finding_facts(df: pd.DataFrame, survey: Survey) -> list[dict]:
    """Headline facts, most useful first.

    `numbers` lists only the figures the code worked out. Numbers that appear inside
    question wording are left out on purpose, so text typed into an uploaded file can
    never pass as a result.
    """
    qs, w, out = survey.questions, survey.weight, []
    g = biggest_gap(df, survey)
    if g:
        t, b = g["target"], g["banner"]
        out.append(dict(kind="gap", vars=[t.var, b.var],
                        numbers=[f"{g['p_hi']:.0%}", f"{g['p_lo']:.0%}", str(g["checked"])], text=(
            f"On {t.var} ({t.text}), {g['p_hi']:.0%} of the {g['hi']} group ({b.var}) {g['phrase']}, against "
            f"{g['p_lo']:.0%} of the {g['lo']} group. The gap is statistically significant, even after "
            f"correcting for the {g['checked']} comparisons checked.")))
    for q in qs.values():
        if q.qtype == "nps":
            r = nps(df, q, w)
            if r["n"]:
                tone = ("more detractors than promoters" if r["nps"] < 0 else
                        "more promoters than detractors" if r["nps"] > 0 else "as many promoters as detractors")
                out.append(dict(kind="nps", vars=[q.var], numbers=[f"{r['nps']:+.0f}", f"{r['promoters']:.0f}%",
                                f"{r['detractors']:.0f}%", str(r["n"])], text=(
                    f"Net Promoter Score on {q.var} is {r['nps']:+.0f}, with {tone} "
                    f"({r['promoters']:.0f}% promoters, {r['detractors']:.0f}% detractors, n = {r['n']}).")))
    scales = [(scale_stats(df, q, w), q) for q in qs.values() if q.qtype == "scale" and q.labels]
    scales = [(s, q) for s, q in scales if s["n"] >= MIN_BASE]
    if scales:
        s, q = min(scales, key=lambda x: x[0]["top2"])
        lead = "The weakest rating is" if len(scales) > 1 else "The only rating question is"
        out.append(dict(kind="weakest", vars=[q.var], numbers=[f"{s['top2']:.0f}%", f"{s['mean']:.1f}",
                        str(max(q.scale_labels)), str(s["n"])], text=(
            f"{lead} {q.var} ({q.text}): {s['top2']:.0f}% rate it in the top two boxes, "
            f"mean {s['mean']:.1f} out of {max(q.scale_labels)}, n = {s['n']}.")))
    for q in qs.values():
        if q.qtype in ("numeric", "percent"):
            s = numeric_stats(df, q, w)
            if s["n"] >= MIN_BASE:
                unit = "%" if q.qtype == "percent" else ""
                out.append(dict(kind="average", vars=[q.var], numbers=[f"{s['mean']:,.0f}{unit}",
                                f"{s['median']:,.0f}{unit}", f"{s['n']:,}"], text=(
                    f"On {q.var} ({q.text}), the average answer is {s['mean']:,.0f}{unit} and the median "
                    f"{s['median']:,.0f}{unit}, from {s['n']:,} respondents.")))
    for q in qs.values():
        if q.qtype == "single" and q.labels:
            s = single_summary(df, q, w)
            tied = (s["Percent"] == s["Percent"].max()).sum() > 1
            if s["Count"].sum() >= MIN_BASE and not tied:
                top = s.loc[s["Percent"].idxmax()]
                out.append(dict(kind="top_answer", vars=[q.var],
                                numbers=[f"{top['Percent']:.0f}%", f"{int(s['Count'].sum()):,}"], text=(
                    f"On {q.var} ({q.text}), the most common answer is {top['Answer']}, "
                    f"at {top['Percent']:.0f}% of {int(s['Count'].sum()):,} respondents.")))
    return out


def key_findings(df: pd.DataFrame, survey: Survey, n: int = 3) -> list[str]:
    """Rule-based headline insights, written as plain sentences."""
    return [f["text"] for f in finding_facts(df, survey)[:n]]


NUMBER_RE = r"(?<![A-Za-z\d_])[+-]?\d[\d,.]*%?"


def bold_numbers_html(text: str) -> str:
    """Escape the text, then wrap every number (not question codes like Q7) in <b>."""
    import html
    out = []
    pos = 0
    for m in re.finditer(NUMBER_RE, text):
        num = m.group(0).rstrip(".,")
        out += [html.escape(text[pos:m.start()]), f"<b>{html.escape(num)}</b>"]
        pos = m.start() + len(num)
    return "".join(out) + html.escape(text[pos:])
