"""Core logic: read a coded survey Excel, apply its codebook, filter and summarise.

Kept free of any UI code so it can be tested and reused (the Streamlit app and the
static preview both use it).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

CONSENT_VAR = "Q2"          # question whose code 0 means "do not consent"
NO_CONSENT_CODE = 0
TYPES = {"id", "text", "single", "multi", "numeric", "percent", "scale", "nps"}


@dataclass
class Question:
    var: str
    text: str
    qtype: str
    labels: dict[int, str] = field(default_factory=dict)
    base: str = ""          # e.g. "Q7=1": who was asked

    def label(self, code) -> str:
        if pd.isna(code):
            return "No answer"
        try:
            return self.labels.get(int(code), f"Code {int(code)} (not in codebook)")
        except (TypeError, ValueError):
            return str(code)


@dataclass
class Survey:
    data: pd.DataFrame              # consenting respondents only
    questions: dict[str, Question]
    total: int
    no_consent: int
    groups: dict[str, list[str]]    # multi-select stem -> its columns


def parse_labels(text) -> dict[int, str]:
    """'1=Male; 2=Female' -> {1: 'Male', 2: 'Female'}"""
    out: dict[int, str] = {}
    if not isinstance(text, str):
        return out
    for part in text.split(";"):
        if "=" in part:
            code, label = part.split("=", 1)
            try:
                out[int(float(code.strip()))] = label.strip()
            except ValueError:
                continue
    return out


def infer_codebook(df: pd.DataFrame) -> pd.DataFrame:
    """Fallback when the file has no Codebook sheet: guess a type per column."""
    rows = []
    for i, col in enumerate(df.columns):
        s = df[col].dropna()
        if i == 0:
            t = "id"
        elif not pd.api.types.is_numeric_dtype(s):
            t = "text"
        elif s.nunique() <= 12 and (s % 1 == 0).all():
            t = "single"
        elif s.between(0, 100).all():
            t = "percent"
        else:
            t = "numeric"
        rows.append((col, col, t, "", ""))
    return pd.DataFrame(rows, columns=["Variable", "Question", "Type", "Labels", "Base"])


def load_survey(file) -> Survey:
    sheets = pd.read_excel(file, sheet_name=None)
    names = {k.lower(): k for k in sheets}
    data = sheets[names.get("data", list(sheets)[0])]
    cb = sheets[names["codebook"]] if "codebook" in names else infer_codebook(data)
    cb.columns = [c.strip().title() for c in cb.columns]

    questions: dict[str, Question] = {}
    for _, r in cb.iterrows():
        var = str(r["Variable"]).strip()
        if var not in data.columns:
            continue
        qtype = str(r.get("Type", "single")).strip().lower()
        questions[var] = Question(
            var=var,
            text=str(r.get("Question", var)),
            qtype=qtype if qtype in TYPES else "single",
            labels=parse_labels(r.get("Labels")),
            base=str(r.get("Base", "") or "").replace("nan", "").strip(),
        )

    total = len(data)
    no_consent = 0
    if CONSENT_VAR in data.columns:
        mask = data[CONSENT_VAR] == NO_CONSENT_CODE
        no_consent = int(mask.sum())
        data = data.loc[~mask].copy()
        q = questions.get(CONSENT_VAR)
        if q:
            q.labels.pop(NO_CONSENT_CODE, None)

    groups: dict[str, list[str]] = {}
    for var, q in questions.items():
        if q.qtype == "multi":
            groups.setdefault(var.split("_")[0], []).append(var)
    return Survey(data, questions, total, no_consent, groups)


def apply_filters(df: pd.DataFrame, filters: dict[str, list[int]]) -> pd.DataFrame:
    for var, codes in filters.items():
        if codes:
            df = df[df[var].isin(codes)]
    return df


def base_of(df: pd.DataFrame, q: Question) -> pd.Series:
    """Answers from the people who were asked (non-blank)."""
    return df[q.var].dropna()


def single_summary(df: pd.DataFrame, q: Question) -> pd.DataFrame:
    s = base_of(df, q)
    codes = sorted(set(q.labels) | set(s.astype(int).unique()))
    counts = s.astype(int).value_counts().reindex(codes, fill_value=0)
    out = pd.DataFrame({"Answer": [q.label(c) for c in codes], "Count": counts.values})
    out["Percent"] = (out["Count"] / max(len(s), 1) * 100).round(1)
    return out


def multi_summary(df: pd.DataFrame, survey: Survey, stem: str) -> pd.DataFrame:
    cols = survey.groups[stem]
    answered = df[cols].notna().any(axis=1)
    n = int(answered.sum())
    rows = []
    for c in cols:
        text = survey.questions[c].text
        option = text.split(":", 1)[-1].strip()
        k = int((df.loc[answered, c] == 1).sum())
        rows.append((option, k, round(k / max(n, 1) * 100, 1)))
    return pd.DataFrame(rows, columns=["Answer", "Count", "Percent"]).sort_values("Percent")


def numeric_stats(df: pd.DataFrame, q: Question) -> dict:
    s = pd.to_numeric(base_of(df, q), errors="coerce").dropna()
    if s.empty:
        return {"n": 0}
    return {"n": len(s), "mean": s.mean(), "median": s.median(),
            "min": s.min(), "max": s.max()}


def scale_stats(df: pd.DataFrame, q: Question) -> dict:
    s = base_of(df, q)
    top = max(q.labels) if q.labels else s.max()
    return {"n": len(s), "mean": s.mean() if len(s) else np.nan,
            "top2": (s >= top - 1).mean() * 100 if len(s) else np.nan}


def nps(df: pd.DataFrame, q: Question) -> dict:
    s = base_of(df, q)
    if s.empty:
        return {"n": 0}
    pro, det = (s >= 9).mean() * 100, (s <= 6).mean() * 100
    return {"n": len(s), "nps": pro - det, "promoters": pro,
            "passives": 100 - pro - det, "detractors": det}


def _ordered(s: pd.Series, q: Question) -> pd.Categorical:
    codes = sorted(set(q.labels) | set(s.astype(int).unique()))
    cats = [q.label(c) for c in codes]
    return pd.Categorical(s.astype(int).map(q.label), categories=cats, ordered=True)


def crosstab(df: pd.DataFrame, rq: Question, cq: Question, pct: str = "column") -> pd.DataFrame:
    sub = df[[rq.var, cq.var]].dropna()
    rows = _ordered(sub[rq.var], rq)
    cols = _ordered(sub[cq.var], cq)
    if pct == "count":
        return pd.crosstab(rows, cols, margins=True, margins_name="Total",
                           rownames=[rq.var], colnames=[cq.var], dropna=False)
    norm = {"column": "columns", "row": "index", "total": "all"}[pct]
    return (pd.crosstab(rows, cols, normalize=norm, margins=True, margins_name="Total",
                        rownames=[rq.var], colnames=[cq.var], dropna=False)
            * 100).round(1)


def labelled(df: pd.DataFrame, survey: Survey) -> pd.DataFrame:
    """Copy of the data with codes replaced by their labels."""
    out = df.copy()
    for var, q in survey.questions.items():
        if q.qtype in ("single", "scale") and q.labels and var in out:
            out[var] = out[var].map(lambda v, q=q: q.label(v) if pd.notna(v) else v)
    return out


def quality_checks(survey: Survey) -> pd.DataFrame:
    """Simple QC: codes outside the codebook, percents outside 0-100,
    answers from people outside a question's base, and blanks inside the base."""
    df, issues = survey.data, []
    for var, q in survey.questions.items():
        s = df[var]
        if q.qtype in ("single", "scale") and q.labels:
            bad = s.dropna()[~s.dropna().astype(int).isin(q.labels)]
            for idx, v in bad.items():
                issues.append((df.at[idx, df.columns[0]], var, "Code not in codebook", v))
        if q.qtype == "percent":
            for idx, v in s[(s < 0) | (s > 100)].items():
                issues.append((df.at[idx, df.columns[0]], var, "Percent outside 0-100", v))
        if q.qtype == "nps":
            for idx, v in s[(s < 0) | (s > 10)].items():
                issues.append((df.at[idx, df.columns[0]], var, "Score outside 0-10", v))
        if q.base and "=" in q.base:
            bvar, bval = q.base.split("=", 1)
            if bvar in df:
                in_base = df[bvar] == float(bval)
                n_out = int((~in_base & s.notna()).sum())
                n_blank = int((in_base & s.isna()).sum())
                if n_out:
                    issues.append(("(several)", var, f"Answered by {n_out} people outside base {q.base}", ""))
                if n_blank and q.qtype != "text":
                    issues.append(("(several)", var, f"{n_blank} blanks inside base {q.base}", ""))
    return pd.DataFrame(issues, columns=["RespID", "Question", "Issue", "Value"])


def base_text(q: Question, survey: Survey) -> str:
    """'Q7=1' -> 'Asked if Q7 (Do you currently prescribe Product X?) = Yes'"""
    if not q.base or "=" not in q.base:
        return "Asked to all who consented"
    bvar, bval = q.base.split("=", 1)
    bq = survey.questions.get(bvar)
    if not bq:
        return f"Asked if {q.base}"
    try:
        label = bq.label(float(bval))
    except ValueError:
        label = bval
    return f"Asked only if {bvar} = {label}"


# ---------------- Significance testing ----------------
MIN_BASE = 30          # columns smaller than this are flagged as low base


def _norm_cdf(z: float) -> float:
    import math
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def prop_ztest(x1: int, n1: int, x2: int, n2: int) -> float:
    """Two-sided p-value for a difference between two proportions (pooled z-test)."""
    if min(n1, n2) == 0:
        return 1.0
    p = (x1 + x2) / (n1 + n2)
    se = (p * (1 - p) * (1 / n1 + 1 / n2)) ** 0.5
    if se == 0:
        return 1.0
    z = (x1 / n1 - x2 / n2) / se
    return 2 * (1 - _norm_cdf(abs(z)))


def sig_crosstab(df: pd.DataFrame, rq: Question, cq: Question, alpha: float = 0.05):
    """Column % with market-research style significance letters.

    Each column gets a letter (A, B, C...). A cell marked "B" is significantly
    higher than the same row in column B at the chosen level (two-proportion
    z-test). Returns (table of strings, column info, raw column % table).
    """
    counts = crosstab(df, rq, cq, "count")
    body = counts.drop(index="Total").drop(columns="Total")
    body = body.loc[:, body.sum() > 0]
    body = body.loc[body.sum(axis=1) > 0]
    bases = body.sum()
    letters = [chr(65 + i) for i in range(len(body.columns))]
    pct = body / bases * 100
    out = pct.round(0).astype(int).astype(str) + "%"
    for r in body.index:
        for i, c in enumerate(body.columns):
            higher = []
            for j, c2 in enumerate(body.columns):
                if i == j or bases[c] < MIN_BASE or bases[c2] < MIN_BASE:
                    continue
                if pct.at[r, c] > pct.at[r, c2] and \
                        prop_ztest(body.at[r, c], bases[c], body.at[r, c2], bases[c2]) < alpha:
                    higher.append(letters[j])
            if higher:
                out.at[r, c] += " " + "".join(higher)
    info = pd.DataFrame({"Letter": letters, "Column": list(body.columns), "Base": bases.values.astype(int),
                         "Low base": ["yes" if b < MIN_BASE else "" for b in bases.values]})
    out.columns = [f"{c} ({l})" for c, l in zip(body.columns, letters)]
    return out, info, pct


# ---------------- Key findings ----------------
def _banners(survey: Survey, exclude: set) -> list[Question]:
    """Single-choice questions with 2-6 answers, used to split the sample."""
    return [q for v, q in survey.questions.items()
            if q.qtype == "single" and 2 <= len(q.labels) <= 6 and v not in exclude]


def _target_share(df: pd.DataFrame, q: Question):
    """The share each respondent group gives: top-2 box for scales, first code for singles."""
    s = df[q.var]
    if q.qtype == "scale":
        top = max(q.labels)
        return s >= top - 1, "rate it in the top two boxes"
    first = min(q.labels)
    return s == first, f"say {q.labels[first]}"


def key_findings(df: pd.DataFrame, survey: Survey, n: int = 3) -> list[str]:
    """Rule-based headline insights, written as plain sentences."""
    qs = survey.questions
    findings: list[tuple[float, str]] = []

    # 1. Biggest significant gap between respondent groups
    targets = [q for q in qs.values() if q.qtype in ("single", "scale") and q.labels
               and len(q.labels) <= 5 and q.var != CONSENT_VAR]
    best = None
    for t in targets:
        hit, phrase = _target_share(df, t)
        asked = df[t.var].notna()
        for b in _banners(survey, {t.var, CONSENT_VAR}):
            if t.base and t.base.startswith(b.var + "="):
                continue      # splitting by the filter question is trivially true
            groups = {}
            for code, label in b.labels.items():
                m = asked & (df[b.var] == code)
                if m.sum() >= MIN_BASE:
                    groups[label] = (int((hit & m).sum()), int(m.sum()))
            if len(groups) < 2:
                continue
            hi = max(groups, key=lambda g: groups[g][0] / groups[g][1])
            lo = min(groups, key=lambda g: groups[g][0] / groups[g][1])
            (x1, n1), (x2, n2) = groups[hi], groups[lo]
            gap = x1 / n1 - x2 / n2
            if prop_ztest(x1, n1, x2, n2) < 0.05 and (best is None or gap > best[0]):
                best = (gap, t, b, hi, lo, x1 / n1, x2 / n2, phrase)
    if best:
        gap, t, b, hi, lo, p1, p2, phrase = best
        findings.append((3, f"On {t.var} ({t.text}), {p1:.0%} of the {hi} group {phrase}, "
                            f"against {p2:.0%} of the {lo} group. The gap is statistically significant."))

    # 2. NPS
    for q in qs.values():
        if q.qtype == "nps":
            r = nps(df, q)
            if r["n"]:
                tone = "more detractors than promoters" if r["nps"] < 0 else "more promoters than detractors"
                findings.append((2, f"Net Promoter Score is {r['nps']:+.0f}, with {tone} "
                                    f"({r['promoters']:.0f}% promoters, {r['detractors']:.0f}% detractors)."))
            break

    # 3. Weakest-rated scale question (top-2 box)
    scales = [(scale_stats(df, q), q) for q in qs.values() if q.qtype == "scale" and q.labels]
    scales = [(s, q) for s, q in scales if s["n"] >= MIN_BASE]
    if scales:
        s, q = min(scales, key=lambda x: x[0]["top2"])
        findings.append((1, f"The weakest rating is {q.var} ({q.text}): only {s['top2']:.0f}% "
                            f"rate it in the top two boxes, mean {s['mean']:.1f} out of {max(q.labels)}."))

    # 4. Largest numeric average (fallback)
    nums = [(numeric_stats(df, q), q) for q in qs.values() if q.qtype == "numeric"]
    nums = [(s, q) for s, q in nums if s["n"] >= MIN_BASE and q.base]
    if nums:
        s, q = nums[0]
        findings.append((0, f"On {q.var} ({q.text}), the average answer is {s['mean']:,.0f} "
                            f"and the median {s['median']:,.0f}, from {s['n']} respondents."))
    return [f for _, f in sorted(findings, key=lambda x: -x[0])[:n]]


NUMBER_RE = r"(?<![A-Za-z\d])[+-]?\d[\d,.]*%?"


def bold_numbers_html(text: str) -> str:
    """Wrap every number or percentage (not question codes like Q7) in <b>."""
    import html
    import re
    return re.sub(NUMBER_RE, lambda m: f"<b>{m.group(0).rstrip('.,')}</b>" +
                  m.group(0)[len(m.group(0).rstrip('.,')):], html.escape(text))
