"""Survey Excel -> interactive dashboard (Streamlit).

Run:  streamlit run app.py
"""
import hashlib
import textwrap
from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import survey_core as sc
import theme as T
import export as ex
import ai

SAMPLE = Path(__file__).parent / "sample_data" / "sample_survey.xlsx"

st.set_page_config(page_title="Survey readout", page_icon="📋", layout="wide")
st.markdown(T.CSS, unsafe_allow_html=True)

LAYOUT = dict(font=dict(family=f"{T.BODY_FONT}, sans-serif", color=T.INK, size=13),
              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
              margin=dict(l=8, r=24, t=8, b=8), showlegend=False,
              hoverlabel=dict(bgcolor=T.PANEL, bordercolor=T.RULE, font_color=T.INK))
AXIS = dict(gridcolor="#EDF0F3", zeroline=False, linecolor=T.RULE, tickfont=dict(color=T.INK_2))


@st.cache_data(show_spinner="Reading your file...", max_entries=4)
def load(file_bytes: bytes | None):
    import io
    return sc.load_survey(io.BytesIO(file_bytes) if file_bytes else SAMPLE)


def chart(fig, key):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=key)


def qheader(code: str, text: str, base: str):
    st.markdown(f'<div class="qhead"><span class="code">{escape(code)}</span>'
                f'<span class="text">{escape(text)}</span></div>', unsafe_allow_html=True)
    st.markdown(f'<div class="qbase">{escape(base)}</div>', unsafe_allow_html=True)


def bar(summary: pd.DataFrame, horizontal: bool = True, colors=None):
    summary = summary[summary["Count"] > 0] if len(summary) > 8 else summary.copy()
    summary["Answer"] = summary["Answer"].map(lambda a: "<br>".join(map(escape, textwrap.wrap(str(a), 20))) or " ")
    fig = go.Figure(go.Bar(
        x=summary["Percent"] if horizontal else summary["Answer"],
        y=summary["Answer"] if horizontal else summary["Percent"],
        orientation="h" if horizontal else "v",
        marker=dict(color=colors or T.DATA, cornerradius=4),
        text=summary["Percent"].map(lambda v: f"{v:.0f}%"), textposition="outside", cliponaxis=False,
        textfont=dict(color=T.INK),
        customdata=summary["Count"],
        hovertemplate="%{y}: %{x:.1f}% (n = %{customdata})<extra></extra>" if horizontal
        else "%{x}: %{y:.1f}% (n = %{customdata})<extra></extra>"))
    fig.update_layout(**LAYOUT, height=60 + 38 * len(summary) if horizontal else 300, bargap=0.38)
    if horizontal:
        fig.update_xaxes(visible=False, range=[0, max(summary["Percent"].max(), 1) * 1.22])
        fig.update_yaxes(autorange="reversed", automargin=True, **AXIS, showgrid=False)
    else:
        fig.update_yaxes(visible=False, range=[0, max(summary["Percent"].max(), 1) * 1.2])
        fig.update_xaxes(**AXIS)
    return fig


def show_question(df, survey, var, prefix="ov"):
    q = survey.questions[var]
    base = sc.base_text(q, survey)
    if q.qtype == "single":
        s = sc.single_summary(df, q, survey.weight)
        qheader(var, q.text, f"{base}. n = {int(s['Count'].sum())}")
        chart(bar(s), f"{prefix}_{var}")
    elif q.qtype == "scale":
        s = sc.single_summary(df, q, survey.weight)
        stats = sc.scale_stats(df, q, survey.weight)
        if not stats["n"]:
            qheader(var, q.text, f"{base}. Nobody in this selection answered.")
            return
        qheader(var, q.text, f"{base}. n = {stats['n']}, mean {stats['mean']:.2f}, top-2 box {stats['top2']:.0f}%")
        cols = T.SCALE[:len(s)] if len(s) <= len(T.SCALE) else None
        chart(bar(s, horizontal=False, colors=cols), f"{prefix}_{var}")
    elif q.qtype in ("numeric", "percent"):
        vals = pd.to_numeric(sc.base_of(df, q), errors="coerce").dropna()
        stats = sc.numeric_stats(df, q, survey.weight)
        if not stats["n"]:
            qheader(var, q.text, f"{base}. Nobody in this selection answered.")
            return
        unit = "%" if q.qtype == "percent" else ""
        qheader(var, q.text, f"{base}. n = {stats['n']}, mean {stats['mean']:,.1f}{unit}, "
                             f"median {stats['median']:,.0f}{unit}")
        fig = go.Figure(go.Histogram(
            x=vals, nbinsx=20 if q.qtype == "numeric" else 10,
            xbins=dict(start=0, end=100, size=10) if q.qtype == "percent" else None,
            marker=dict(color=T.DATA, line=dict(color=T.PANEL, width=2), cornerradius=3),
            hovertemplate="%{x}: %{y} respondents<extra></extra>"))
        fig.add_vline(stats["mean"], line=dict(color=T.INK, width=1.5, dash="dot"),
                      annotation_text=f"mean {stats['mean']:,.0f}{unit}", annotation_font_color=T.INK)
        fig.update_layout(**LAYOUT, height=280)
        fig.update_xaxes(**AXIS, title=None)
        fig.update_yaxes(**AXIS, title="Respondents")
        chart(fig, f"{prefix}_{var}")
    elif q.qtype == "nps":
        r = sc.nps(df, q, survey.weight)
        if not r["n"]:
            qheader(var, q.text, f"{base}. Nobody in this selection answered.")
            return
        qheader(var, q.text, f"{base}. n = {r['n']}. NPS is the share of promoters (9 to 10) "
                             f"minus detractors (0 to 6).")
        st.markdown(f'<div class="nps-score" style="font-family:{T.HEAD_FONT};font-weight:800;'
                    f'font-size:2.6rem;color:{T.INK};margin:-.4rem 0 .2rem 4rem">NPS {r["nps"]:+.0f}</div>',
                    unsafe_allow_html=True)
        fig = go.Figure()
        for name, color in T.NPS.items():
            fig.add_bar(y=[""], x=[r[name]], name=name.title(), orientation="h",
                        marker=dict(color=color, line=dict(color=T.PANEL, width=2)),
                        text=f"{name.title()} {r[name]:.0f}%", textposition="inside",
                        insidetextanchor="middle",
                        textfont=dict(color=T.INK if name == "passives" else "white"),
                        hovertemplate=f"{name.title()}: %{{x:.1f}}%<extra></extra>")
        fig.update_layout(**{**LAYOUT, "margin": dict(l=8, r=8, t=4, b=8)}, barmode="stack", height=110)
        fig.update_xaxes(visible=False, range=[0, 100])
        chart(fig, f"{prefix}_{var}")
    elif q.qtype == "text":
        vals = sc.base_of(df, q).astype(str)
        vals = vals[vals.str.strip() != ""]
        qheader(var, q.text, f"{len(vals)} written answers, {vals.nunique()} different")
        st.dataframe(vals.value_counts().rename("Count").to_frame(), width="stretch", height=220)


def show_multi(df, survey, stem, prefix="ov"):
    s = sc.multi_summary(df, survey, stem).iloc[::-1]
    first = survey.questions[survey.groups[stem][0]]
    n = int(sc.multi_answered(df, survey, stem).sum())
    qheader(stem, f"{first.text.split(':')[0]} (pick all that apply)", f"{sc.base_text(first, survey)}. n = {n}")
    chart(bar(s), f"{prefix}_{stem}")


# ---------------- Sidebar: upload + filters ----------------
st.sidebar.markdown(f'<p class="readout-title" style="font-size:1.5rem">Survey readout</p>', unsafe_allow_html=True)
up = st.sidebar.file_uploader("Upload survey Excel (.xlsx)", type=["xlsx"])
st.sidebar.caption("Sheet **Data**: one row per respondent, coded answers. "
                   "Sheet **Codebook**: Variable, Question, Type, Labels, Base. "
                   "Files are read in memory and not saved by this app. "
                   "No file? The sample survey is shown.")
try:
    survey = load(up.getvalue() if up else None)
except sc.SurveyError as e:
    st.error(str(e))
    st.stop()
file_key = hashlib.sha256(up.getvalue()).hexdigest() if up else "sample"
qs = survey.questions

filterable = [v for v, q in qs.items() if q.qtype == "single" and q.labels]
default_f = [v for v in ("Q2", "Q3", "Q7") if v in filterable]
chosen = st.sidebar.multiselect("Filter by", filterable, default=default_f,
                                format_func=lambda v: f"{v}. {qs[v].text}")
filters = {}
for v in chosen:
    opts = list(qs[v].labels)
    picked = st.sidebar.multiselect(qs[v].text, opts, default=opts,
                                    format_func=qs[v].label, key=f"f_{v}")
    if set(picked) != set(opts):      # only filter when something is deselected
        filters[v] = picked
df = sc.apply_filters(survey.data, filters)

st.sidebar.markdown("---")
st.sidebar.markdown("**Export this readout**")
st.sidebar.caption("Includes key findings, every question and the crosstab you picked, "
                   "for the current filter.")
if "xt_pair" not in st.session_state:
    st.session_state.xt_pair = ("Q3", "Q7") if {"Q3", "Q7"} <= set(qs) else ()
filters_text = ("Filters: " + "; ".join(f"{qs[v].text} = " + ", ".join(qs[v].label(c) for c in codes)
                                         for v, codes in filters.items())) if filters else "No filters applied."


@st.cache_data(show_spinner="Building the file...")
def build_export(kind, _df, key, _survey, findings, filters_text, pairs):
    fn = ex.to_pptx if kind == "pptx" else ex.to_pdf
    return fn(_df, _survey, findings, filters_text, pairs)


pairs = [st.session_state.xt_pair] if st.session_state.xt_pair else []
if pairs and not set(pairs[0]) <= set(qs):      # left over from a file uploaded earlier
    pairs = []
exp_key = (file_key, tuple(sorted((k, tuple(v)) for k, v in filters.items())), tuple(pairs))
if st.sidebar.button("Prepare PowerPoint and PDF", width="stretch"):
    st.session_state.exports = {
        k: build_export(k, df, exp_key, survey, tuple(sc.key_findings(df, survey)), filters_text, tuple(pairs))
        for k in ("pptx", "pdf")}
    st.session_state.exports_key = exp_key
if st.session_state.get("exports") and st.session_state.get("exports_key") == exp_key:
    st.sidebar.download_button("Download PowerPoint", st.session_state.exports["pptx"], "survey_readout.pptx",
                               "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                               width="stretch")
    st.sidebar.download_button("Download PDF", st.session_state.exports["pdf"], "survey_readout.pdf",
                               "application/pdf", width="stretch")

# ---------------- Header: respondent flow ----------------
src_name = up.name if up else "sample_survey.xlsx, made-up data"
st.markdown('<p class="readout-title">Survey readout</p>'
            f'<p class="readout-sub">{escape(src_name)}. Codes are turned into labels using the Codebook sheet.</p>',
            unsafe_allow_html=True)
steps = [("", survey.total, "responses in the file"),
         ("out", survey.no_consent, "did not consent, left out"),
         ("", len(survey.data), "respondents analysed"),
         ("now", len(df), "in your current filter")]
html = '<div class="flow">'
for cls, n, label in steps:
    share = n / max(survey.total, 1) * 100
    html += (f'<div class="flow-step {cls}"><div class="n">{n}</div><div class="l">{label}</div>'
             f'<div class="flow-bar"><span style="width:{share:.0f}%"></span></div></div>')
st.markdown(html + "</div>", unsafe_allow_html=True)

rep = sc.quality_report(survey)
with st.expander(f"Data quality: {rep['issues']} thing(s) to check, {rep['blank_pct']}% of expected answers blank"):
    lines = []
    if rep["most_blank"] and rep["most_blank"][0][1] > 0:
        lines.append("Most blanks: " + ", ".join(f"{v} ({p}%)" for v, p in rep["most_blank"] if p > 0) + ".")
    if rep["straight_checked"]:
        lines.append(f"{rep['straight_liners']} people gave the same answer to every rating question.")
    if "weight" in rep:
        w = rep["weight"]
        lines.append(f"Weighted by {w['column']} ({w['min']:.2f} to {w['max']:.2f}). After weighting, the sample is "
                     f"worth about {w['effective_n']} people ({w['efficiency_pct']}% efficiency), which the "
                     "significance tests use.")
    st.write(" ".join(lines) or "Nothing unusual in blanks, rating patterns or weights.")
    st.caption("The Data checks tab lists every issue.")

if df.empty:
    st.warning("No respondents match these filters.")
    st.stop()

if "use_claude" not in st.session_state:
    st.session_state.use_claude = False


@st.cache_data(show_spinner="Writing the summary...", max_entries=50)
def build_summary(key, use_claude, _df, _survey):
    return ai.summarise(_df, _survey, ai.default_model() if use_claude else ai.RuleModel(), n_facts=6)


summary = build_summary(exp_key[:2], st.session_state.use_claude, df, survey)
if summary["sentences"]:
    kf = '<div class="findings"><p class="findings-title">Key findings</p><ol>'
    kf += "".join(f"<li>{sc.bold_numbers_html(s['text'])}</li>" for s in summary["sentences"])
    st.markdown(kf + '</ol><p class="findings-note">Every number is calculated by code, and gaps are tested at 95% '
                'with a correction for the number of comparisons. Check them before you share.</p></div>',
                unsafe_allow_html=True)
    if summary["rejected"]:
        st.caption(f"{len(summary['rejected'])} AI sentence(s) failed the number check and were replaced by the plain fact.")
tab_all, tab_ask, tab_q, tab_x, tab_qc, tab_data = st.tabs(
    ["Overview", "Ask your data", "Question explorer", "Crosstab", "Data checks", "Data"])

chartable = [v for v, q in qs.items() if q.qtype not in ("id", "text", "multi", "weight", "consent")]

with tab_all:
    items = []
    for v, q in qs.items():
        if q.qtype in ("id", "weight", "consent") or (q.qtype == "text" and "name" in q.text.lower()):
            continue
        if q.qtype == "multi":
            stem = sc.multi_stem(v)
            if ("multi", stem) not in items:
                items.append(("multi", stem))
        else:
            items.append(("q", v))
    cols = st.columns(2, gap="medium")
    for i, (kind, v) in enumerate(items):
        with cols[i % 2].container(border=True):
            # A plain if/else, because Streamlit prints the value of a bare expression ("None")
            if kind == "multi":
                show_multi(df, survey, v)
            else:
                show_question(df, survey, v)

with tab_ask:
    st.markdown("Ask a question about this survey. The model only picks which calculation to run. Code does the maths.")
    question = st.text_input("Your question", placeholder="What share of cardiologists prescribe Product X?",
                             max_chars=ai.MAX_QUESTION)
    if question:
        res = ai.ask(question, df, survey, ai.default_model() if st.session_state.use_claude else ai.RuleModel())
        if res["ok"]:
            st.markdown(f'<div class="findings"><p style="margin:0">{sc.bold_numbers_html(res["answer"])}</p></div>',
                        unsafe_allow_html=True)
            if res["table"] is not None:
                st.dataframe(res["table"].round(1), width="stretch", hide_index=True)
            st.caption(f"How: {res['how']}." + (" Your sidebar filters also apply." if filters else ""))
        else:
            st.info(res["answer"])
    st.toggle("Use Claude for the wording and for reading questions", key="use_claude",
              help="Needs Claude API credentials on the server. Sends question wording, answer options and calculated "
                   "facts to Claude, never respondent rows. Off by default.")
    if st.session_state.use_claude and ai.default_model().name != "Claude":
        st.caption("No Claude credentials were found, so the free built-in rules are being used.")

with tab_q:
    v = st.selectbox("Question", [x for x in qs if qs[x].qtype not in ("id", "multi", "weight", "consent")] + list(survey.groups),
                     format_func=lambda x: f"{x}. {qs[x].text}" if x in qs else f"{x} (multi-select)")
    if v in survey.groups:
        show_multi(df, survey, v, prefix="qx")
        st.dataframe(sc.multi_summary(df, survey, v), width="stretch", hide_index=True)
    else:
        show_question(df, survey, v, prefix="qx")
        if qs[v].qtype in ("single", "scale"):
            st.dataframe(sc.single_summary(df, qs[v], survey.weight), width="stretch", hide_index=True)

with tab_x:
    cat = [v for v, q in qs.items() if q.qtype in ("single", "scale")]
    if len(cat) < 2:
        st.info("A crosstab needs at least two questions with fixed answers.")
    else:
        c1, c2, c3 = st.columns([2, 2, 1])
        rv = c1.selectbox("Rows", cat, index=cat.index("Q3") if "Q3" in cat else 0,
                          format_func=lambda x: f"{x}. {qs[x].text}")
        cv = c2.selectbox("Columns", cat, index=cat.index("Q7") if "Q7" in cat else min(1, len(cat) - 1),
                          format_func=lambda x: f"{x}. {qs[x].text}")
        mode = c3.radio("Show", ["sig", "row", "count"],
                        format_func={"sig": "Column % with significance", "row": "Row %", "count": "Counts"}.get)
        st.session_state.xt_pair = (rv, cv)
        if mode == "sig":
            table, info, pct = sc.sig_crosstab(df, qs[rv], qs[cv], weight=survey.weight)

            def shade(col):
                return [f"background-color: #E4EEFB; color: #1F55A8; font-weight: 600" if " " in str(v) else ""
                        for v in col]
            st.dataframe(table.style.apply(shade), width="stretch")
            st.caption("A letter means the cell is significantly higher than that column at 95% "
                       "(two-proportion z-test). Shaded cells carry a letter.")
            low = info[info["Low base"] == "yes"]
            st.dataframe(info, width="stretch", hide_index=True)
            if len(low):
                st.warning(f"{len(low)} column(s) have fewer than {sc.MIN_BASE} respondents, so they are not tested: "
                           + ", ".join(low["Column"]))
        else:
            xt = sc.crosstab(df, qs[rv], qs[cv], mode, survey.weight)
            st.dataframe(xt.style.background_gradient(cmap="Blues", axis=None) if mode != "count" else xt,
                         width="stretch")

with tab_qc:
    qc = sc.quality_checks(survey)
    if qc.empty:
        st.success("No data issues found.")
    else:
        st.warning(f"{len(qc)} possible data issues found. Impossible values are left out of averages.")
        st.dataframe(qc, width="stretch", hide_index=True)
    st.caption("Checks: codes not in the codebook, typed answers that could not be read, percents outside 0-100, NPS outside 0-10, repeated IDs, "
               "answers from people outside a question's base, blanks inside the base.")

with tab_data:
    lab = sc.labelled(df, survey)
    st.dataframe(lab, width="stretch", hide_index=True)
    st.download_button("Download filtered data (labelled CSV)", sc.csv_safe(lab).to_csv(index=False).encode(),
                       "survey_filtered_labelled.csv", "text/csv")
