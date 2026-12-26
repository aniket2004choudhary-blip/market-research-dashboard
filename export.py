"""Export the survey readout to PowerPoint (python-pptx) and PDF (matplotlib).

Charts are drawn with matplotlib so export works without a browser.
"""
from __future__ import annotations

import io
from pathlib import Path

import matplotlib
import numpy as np
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.backends.backend_pdf import PdfPages

import survey_core as sc
import theme as T

FONT_DIR = Path(__file__).parent / "assets" / "fonts"
for f in FONT_DIR.glob("*.ttf"):
    fm.fontManager.addfont(str(f))
HEAD = fm.FontProperties(fname=str(FONT_DIR / "BricolageGrotesque-Bold.ttf"))
plt.rcParams.update({"font.family": "Public Sans", "font.size": 11, "text.color": T.INK,
                     "axes.edgecolor": T.RULE, "axes.spines.top": False, "axes.spines.right": False,
                     "xtick.color": T.INK_2, "ytick.color": T.INK, "axes.labelcolor": T.INK_2})


def _items(survey: sc.Survey):
    out = []
    for v, q in survey.questions.items():
        if q.qtype in ("id", "text", "weight", "consent"):
            continue
        if q.qtype == "multi":
            stem = sc.multi_stem(v)
            if ("multi", stem) not in out:
                out.append(("multi", stem))
        else:
            out.append(("q", v))
    return out


def draw_item(ax, df, survey, kind, v) -> tuple[str, str, str]:
    """Draw one question on ax. Returns (code, question text, base note)."""
    if kind == "multi":
        sm = sc.multi_summary(df, survey, v).iloc[::-1]
        first = survey.questions[survey.groups[v][0]]
        text = first.text.split(":")[0] + " (pick all that apply)"
        _hbar(ax, sm)
        return v, text, f"{sc.base_text(first, survey)}. n = {int(sc.multi_answered(df, survey, v).sum())}"
    q = survey.questions[v]
    base = sc.base_text(q, survey)
    if q.qtype == "single":
        sm = sc.single_summary(df, q, survey.weight)
        _hbar(ax, sm)
        return v, q.text, f"{base}. n = {int(sm['Count'].sum())}"
    if q.qtype == "scale":
        sm = sc.single_summary(df, q, survey.weight); st = sc.scale_stats(df, q, survey.weight)
        colors = T.SCALE[:len(sm)] if len(sm) <= len(T.SCALE) else T.DATA
        ax.bar(range(len(sm)), sm["Percent"], color=colors, width=0.62)
        for i, p in enumerate(sm["Percent"]):
            ax.text(i, p + 1, f"{p:.0f}%", ha="center", fontsize=10)
        ax.set_xticks(range(len(sm)), [a.replace(" ", "\n", 1) for a in sm["Answer"]], fontsize=9.5)
        ax.set_yticks([]); ax.spines["left"].set_visible(False); ax.tick_params(length=0)
        ax.set_ylim(0, max(np.nan_to_num(sm["Percent"].max()), 1) * 1.2)
        return v, q.text, f"{base}. n = {st['n']}, mean {st['mean']:.2f}, top-2 box {st['top2']:.0f}%"
    if q.qtype in ("numeric", "percent"):
        st = sc.numeric_stats(df, q, survey.weight)
        if not st["n"]:
            ax.axis("off")
            return v, q.text, f"{base}. Nobody in this selection answered."
        vals = sc.base_of(df, q)
        unit = "%" if q.qtype == "percent" else ""
        ax.hist(vals.clip(0, 100) if unit else vals, bins=10 if unit else 20, range=(0, 100) if unit else None,
                color=T.DATA, edgecolor=T.PANEL, linewidth=2)
        ax.axvline(st["mean"], ls=":", color=T.INK, lw=1.5)
        ax.text(st["mean"], ax.get_ylim()[1] * 0.95, f"  mean {st['mean']:,.0f}{unit}", fontsize=10, va="top")
        if not unit:
            from matplotlib.ticker import FuncFormatter
            ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:,.0f}"))
        ax.set_ylabel("Respondents"); ax.grid(axis="y", color="#EDF0F3"); ax.set_axisbelow(True)
        ax.tick_params(length=0)
        return v, q.text, f"{base}. n = {st['n']}, mean {st['mean']:,.1f}{unit}, median {st['median']:,.0f}{unit}"
    if q.qtype == "nps":
        r = sc.nps(df, q, survey.weight)
        if not r["n"]:
            ax.axis("off")
            return v, q.text, f"{base}. Nobody in this selection answered."
        left = 0
        for name, col in T.NPS.items():
            ax.barh([0], [r[name]], left=left, color=col, height=0.5, edgecolor=T.PANEL, linewidth=2)
            ax.text(left + r[name] / 2, 0, f"{name.title()} {r[name]:.0f}%", ha="center", va="center",
                    fontsize=11, color=T.INK if name == "passives" else "white", fontweight="semibold")
            left += r[name]
        ax.text(0, 0.55, f"NPS {r['nps']:+.0f}", fontproperties=HEAD, fontsize=34, va="bottom")
        ax.set_xlim(0, 100); ax.set_ylim(-0.5, 1.4); ax.axis("off")
        return v, q.text, f"{base}. n = {r['n']}. NPS = % promoters (9 to 10) minus % detractors (0 to 6)."
    ax.axis("off")
    return v, q.text, base


def rich_text(fig, x, y, text, max_width, fontsize=12, line_gap=1.45, color=T.INK):
    """Draw text at figure coords (x, y top) wrapped to max_width (figure fraction),
    with numbers and percentages in bold. Returns the y below the last line."""
    import re
    r = fig.canvas.get_renderer()
    fw = fig.get_figwidth() * fig.dpi
    fh = fig.get_figheight() * fig.dpi
    space = fig.text(0, 0, "a a", fontsize=fontsize)
    one = fig.text(0, 0, "aa", fontsize=fontsize)
    sp = (space.get_window_extent(r).width - one.get_window_extent(r).width) / fw
    space.remove(); one.remove()
    line_h = fontsize * line_gap / 72 * fig.dpi / fh
    cx, cy = x, y
    for word in text.split(" "):
        bold = re.fullmatch(r"\(?" + sc.NUMBER_RE + r"[),.:]?", word) is not None
        t = fig.text(cx, cy, word, fontsize=fontsize, va="top", color=color,
                     fontweight="bold" if bold else "normal")
        w = t.get_window_extent(r).width / fw
        if cx + w > x + max_width and cx > x:
            cx, cy = x, cy - line_h
            t.set_position((cx, cy))
        cx += w + sp
    return cy - line_h


def _hbar(ax, sm):
    sm = sm[~sm["Answer"].str.startswith("Code")]
    ax.barh(range(len(sm)), sm["Percent"], color=T.DATA, height=0.55)
    for i, p in enumerate(sm["Percent"]):
        ax.text(p + 1, i, f"{p:.0f}%", va="center", fontsize=10.5)
    ax.set_yticks(range(len(sm)), sm["Answer"], fontsize=10.5)
    ax.invert_yaxis()
    ax.set_xlim(0, max(np.nan_to_num(sm["Percent"].max()), 1) * 1.25)
    ax.set_xticks([]); ax.spines["bottom"].set_visible(False); ax.tick_params(axis="y", length=0)


def _page(title_code, title, note):
    fig = plt.figure(figsize=(13.33, 7.5), facecolor=T.PANEL)
    fig.text(0.05, 0.9, title_code, fontproperties=HEAD, fontsize=30, color=T.DATA, va="baseline")
    fig.text(0.05 + 0.012 * max(len(title_code), 2) + 0.03, 0.9, title, fontsize=18, fontweight="semibold",
             va="baseline")
    fig.text(0.05 + 0.012 * max(len(title_code), 2) + 0.03, 0.86, note, fontsize=11, color=T.INK_2)
    return fig


def build_figures(df, survey, findings, filters_text, crosstabs=()):
    """Yield matplotlib figures: title, key findings, one per question, crosstabs."""
    fig = plt.figure(figsize=(13.33, 7.5), facecolor=T.SURFACE)
    fig.text(0.07, 0.6, "Survey readout", fontproperties=HEAD, fontsize=54)
    fig.text(0.07, 0.5, f"{len(df)} respondents analysed out of {survey.total} in the file. "
                        f"{survey.no_consent} did not consent and are left out.", fontsize=15, color=T.INK_2)
    fig.text(0.07, 0.45, filters_text, fontsize=13, color=T.INK_2)
    yield fig

    fig = _page("", "Key findings", "Written automatically from the data. Check them before you share.")
    for i, f in enumerate(findings):
        fig.text(0.07, 0.7 - i * 0.17, f"{i + 1}", fontproperties=HEAD, fontsize=30, color=T.DATA, va="top")
        rich_text(fig, 0.12, 0.7 - i * 0.17, f, 0.8, fontsize=15)
    yield fig

    for kind, v in _items(survey):
        fig = plt.figure(figsize=(13.33, 7.5), facecolor=T.PANEL)
        ax = fig.add_axes([0.22, 0.1, 0.7, 0.66])
        code, text, note = draw_item(ax, df, survey, kind, v)
        fig.text(0.05, 0.9, code, fontproperties=HEAD, fontsize=30, color=T.DATA, va="baseline")
        fig.text(0.14, 0.9, text, fontsize=18, fontweight="semibold", va="baseline")
        fig.text(0.14, 0.86, note, fontsize=11, color=T.INK_2)
        yield fig

    for rv, cv in crosstabs:
        rq, cq = survey.questions[rv], survey.questions[cv]
        table, info, pct = sc.sig_crosstab(df, rq, cq, weight=survey.weight)
        table = table.loc[[i for i in table.index if not str(i).startswith("Code")]]
        fig = _page(f"{rv}×{cv}", f"{rq.text} by {cq.text}",
                    "Column %. A letter means the cell is significantly higher than that column (95%, z-test). "
                    f"Columns under {sc.MIN_BASE} respondents are not tested.")
        ax = fig.add_axes([0.22, 0.08, 0.73, 0.7]); ax.axis("off")
        cols = [f"{c}\nn = {b}{' (low base)' if lb else ''}" for c, b, lb in
                zip(table.columns, info["Base"], info["Low base"])]
        tb = ax.table(cellText=table.values, rowLabels=list(table.index), colLabels=cols, loc="upper center",
                      cellLoc="center")
        tb.auto_set_font_size(False); tb.set_fontsize(12); tb.scale(1, 2.2)
        for (r, c), cell in tb.get_celld().items():
            cell.set_edgecolor(T.RULE)
            if r == 0:
                cell.set_text_props(fontweight="semibold"); cell.set_facecolor(T.SURFACE); cell.set_height(0.12)
            elif " " in cell.get_text().get_text() and c >= 0:
                cell.set_facecolor("#E4EEFB"); cell.set_text_props(color="#1F55A8", fontweight="semibold")
        yield fig


def to_pdf(df, survey, findings, filters_text, crosstabs=()) -> bytes:
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        for fig in build_figures(df, survey, findings, filters_text, crosstabs):
            pdf.savefig(fig, facecolor=fig.get_facecolor())
            plt.close(fig)
    return buf.getvalue()


def _rgb(hex_colour):
    from pptx.dml.color import RGBColor
    return RGBColor.from_string(hex_colour.lstrip("#"))


def _text(slide, x, y, w, h, text, size, colour=T.INK, bold=False):
    from pptx.util import Inches, Pt
    tf = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
    tf.word_wrap = True
    run = tf.paragraphs[0].add_run()
    run.text = text
    run.font.name = "Arial"          # on every computer, unlike the web fonts
    run.font.size, run.font.bold, run.font.color.rgb = Pt(size), bold, _rgb(colour)
    return tf


def _chart(slide, kind, categories, series, colours, legend=False, number_format='0"%"'):
    """Add a native PowerPoint chart, so numbers and colours can be edited in PowerPoint."""
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_LEGEND_POSITION
    from pptx.util import Inches, Pt
    data = CategoryChartData()
    data.categories = categories
    for name, values in series:
        data.add_series(name, values)
    chart = slide.shapes.add_chart(kind, Inches(0.7), Inches(1.7), Inches(11.9), Inches(5.3), data).chart
    chart.has_title, chart.has_legend, chart.font.name = False, legend, "Arial"
    if legend:
        chart.legend.position, chart.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
    chart.value_axis.visible = False
    chart.value_axis.has_major_gridlines = False
    chart.value_axis.minimum_scale = 0
    chart.category_axis.tick_labels.font.size = Pt(13)
    plot = chart.plots[0]
    plot.gap_width = 60
    plot.has_data_labels = True
    plot.data_labels.number_format, plot.data_labels.number_format_is_linked = number_format, False
    plot.data_labels.font.size = Pt(13)
    for i, s in enumerate(plot.series):
        if len(plot.series) == 1 and isinstance(colours, list):
            for j, c in enumerate(colours):
                pt = s.points[j].format.fill
                pt.solid()
                pt.fore_color.rgb = _rgb(c)
        else:
            s.format.fill.solid()
            s.format.fill.fore_color.rgb = _rgb(colours[i] if isinstance(colours, list) else colours)
    return chart


def _question_slide(slide, df, survey, kind, v):
    from pptx.enum.chart import XL_CHART_TYPE as X
    weight = survey.weight
    if kind == "multi":
        q = survey.questions[survey.groups[v][0]]
        title = q.text.split(":")[0] + " (pick all that apply)"
        n = int(sc.multi_answered(df, survey, v).sum())
        sm = sc.multi_summary(df, survey, v)
        note = f"n = {n}"
    else:
        q = survey.questions[v]
        title = q.text
    if kind != "multi" and q.qtype in ("single", "scale"):
        sm = sc.single_summary(df, q, weight)
        sm = sm[~sm["Answer"].str.endswith("(not in codebook)")]
        note = f"n = {int(sm['Count'].sum())}"
    if (kind == "multi" or q.qtype in ("single", "scale")) and sm.empty:
        note = "Nobody in this selection answered"
    elif kind == "multi" or q.qtype == "single":
        if kind != "multi":
            sm = sm.iloc[::-1]                       # PowerPoint draws bars bottom to top
        _chart(slide, X.BAR_CLUSTERED, list(sm["Answer"]), [("Share", list(sm["Percent"]))], T.DATA)
    elif q.qtype == "scale":
        st = sc.scale_stats(df, q, weight)
        note = f"n = {st['n']}, mean {st['mean']:.2f}, top-2 box {st['top2']:.0f}%" if st["n"] else "Nobody answered"
        cols = T.SCALE[:len(sm)] if len(sm) <= len(T.SCALE) else T.DATA
        _chart(slide, X.COLUMN_CLUSTERED, list(sm["Answer"]), [("Share", list(sm["Percent"]))], cols)
    elif q.qtype == "nps":
        r = sc.nps(df, q, weight)
        note = "Nobody in this selection answered"
        if r["n"]:
            note = f"NPS {r['nps']:+.0f}. n = {r['n']}. Promoters (9 to 10) minus detractors (0 to 6)."
            _chart(slide, X.BAR_STACKED_100, ["All"], [(k.title(), [round(r[k], 1)]) for k in T.NPS],
                   list(T.NPS.values()), legend=True)
    elif q.qtype in ("numeric", "percent"):
        st = sc.numeric_stats(df, q, weight)
        note = "Nobody in this selection answered"
        if st["n"]:
            unit = "%" if q.qtype == "percent" else ""
            note = f"n = {st['n']}, mean {st['mean']:,.1f}{unit}, median {st['median']:,.0f}{unit}"
            vals = sc.base_of(df, q)
            w = df.loc[vals.index, weight] if weight else None
            counts, edges = np.histogram(vals, bins=10, range=(0, 100) if unit else None, weights=w)
            cats = [f"{a:,.0f} to {b:,.0f}{unit}" for a, b in zip(edges, edges[1:])]
            _chart(slide, X.COLUMN_CLUSTERED, cats, [("Respondents", [round(float(c), 1) for c in counts])],
                   T.DATA, number_format="0")
    _text(slide, 0.6, 0.45, 1.5, 0.7, v, 26, T.DATA, True)
    _text(slide, 2.2, 0.45, 10.5, 0.7, title, 20, bold=True)
    _text(slide, 2.2, 1.1, 10.5, 0.4, f"{sc.base_text(q, survey)}. {note}", 12, T.INK_2)


def to_pptx(df, survey, findings, filters_text, crosstabs=()) -> bytes:
    """Editable deck: real PowerPoint charts, text boxes and tables, not pictures."""
    from pptx import Presentation
    from pptx.util import Inches, Pt
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    new = lambda: prs.slides.add_slide(prs.slide_layouts[6])

    s = new()
    _text(s, 0.9, 2.3, 11, 1.2, "Survey readout", 48, bold=True)
    left_out = f" {survey.no_consent} did not consent and are left out." if survey.no_consent else ""
    _text(s, 0.9, 3.6, 11, 0.6, f"{len(df)} respondents analysed out of {survey.total} in the file.{left_out}", 18, T.INK_2)
    _text(s, 0.9, 4.2, 11, 0.6, filters_text + (f" Weighted by {survey.weight}." if survey.weight else ""), 14, T.INK_2)

    s = new()
    _text(s, 0.6, 0.45, 12, 0.7, "Key findings", 28, bold=True)
    _text(s, 0.6, 1.1, 12, 0.4, "Written automatically from the data. Check them before you share.", 12, T.INK_2)
    for i, f in enumerate(findings):
        _text(s, 0.6, 1.9 + i * 1.6, 0.6, 0.8, str(i + 1), 28, T.DATA, True)
        _text(s, 1.3, 1.95 + i * 1.6, 11.2, 1.4, f, 17)

    for kind, v in _items(survey):
        _question_slide(new(), df, survey, kind, v)

    for rv, cv in crosstabs:
        rq, cq = survey.questions[rv], survey.questions[cv]
        table, info, _ = sc.sig_crosstab(df, rq, cq, weight=survey.weight)
        table = table.loc[[i for i in table.index if not str(i).startswith("Code")]]
        s = new()
        _text(s, 0.6, 0.45, 12, 0.7, f"{rq.text} by {cq.text}", 20, bold=True)
        _text(s, 0.6, 1.1, 12, 0.4, "Column %. A letter means significantly higher than that column (95%, z-test). "
              f"Columns under {sc.MIN_BASE} people are not tested.", 12, T.INK_2)
        g = s.shapes.add_table(len(table) + 1, table.shape[1] + 1, Inches(0.6), Inches(1.7), Inches(12.1),
                               Inches(0.45 * (len(table) + 1))).table
        heads = [""] + [f"{c}\nn = {b}" for c, b in zip(table.columns, info["Base"])]
        for c, h in enumerate(heads):
            g.cell(0, c).text = h
        for r, (name, row) in enumerate(table.iterrows(), 1):
            g.cell(r, 0).text = str(name)
            for c, val in enumerate(row, 1):
                g.cell(r, c).text = str(val)
        size = Pt(12 if table.shape[1] <= 8 else 8)
        for r in g.rows:
            for c in r.cells:
                for p in c.text_frame.paragraphs:
                    p.font.size, p.font.name = size, "Arial"
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()
