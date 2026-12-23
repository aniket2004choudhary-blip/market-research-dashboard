"""Export the survey readout to PowerPoint (python-pptx) and PDF (matplotlib).

Charts are drawn with matplotlib so export works without a browser.
"""
from __future__ import annotations

import io
from pathlib import Path

import matplotlib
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
        if q.qtype in ("id", "text"):
            continue
        if q.qtype == "multi":
            stem = v.split("_")[0]
            if ("multi", stem) not in out:
                out.append(("multi", stem))
        else:
            out.append(("q", v))
    return out


def draw_item(ax, df, survey, kind, v) -> tuple[str, str, str]:
    """Draw one question on ax. Returns (code, question text, base note)."""
    if kind == "multi":
        sm = sc.multi_summary(df, survey, v).iloc[::-1]
        text = survey.questions[survey.groups[v][0]].text.split(":")[0] + " (pick all that apply)"
        _hbar(ax, sm)
        return v, text, f"Asked to all who consented. n = {len(df)}"
    q = survey.questions[v]
    base = sc.base_text(q, survey)
    if q.qtype == "single":
        sm = sc.single_summary(df, q)
        _hbar(ax, sm)
        return v, q.text, f"{base}. n = {int(sm['Count'].sum())}"
    if q.qtype == "scale":
        sm = sc.single_summary(df, q); st = sc.scale_stats(df, q)
        colors = T.SCALE[:len(sm)] if len(sm) <= len(T.SCALE) else T.DATA
        ax.bar(range(len(sm)), sm["Percent"], color=colors, width=0.62)
        for i, p in enumerate(sm["Percent"]):
            ax.text(i, p + 1, f"{p:.0f}%", ha="center", fontsize=10)
        ax.set_xticks(range(len(sm)), [a.replace(" ", "\n", 1) for a in sm["Answer"]], fontsize=9.5)
        ax.set_yticks([]); ax.spines["left"].set_visible(False); ax.tick_params(length=0)
        ax.set_ylim(0, max(sm["Percent"].max(), 1) * 1.2)
        return v, q.text, f"{base}. n = {st['n']}, mean {st['mean']:.2f}, top-2 box {st['top2']:.0f}%"
    if q.qtype in ("numeric", "percent"):
        st = sc.numeric_stats(df, q)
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
        r = sc.nps(df, q)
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
    ax.set_xlim(0, max(sm["Percent"].max(), 1) * 1.25)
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
        table, info, pct = sc.sig_crosstab(df, rq, cq)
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


def to_pptx(df, survey, findings, filters_text, crosstabs=()) -> bytes:
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    for fig in build_figures(df, survey, findings, filters_text, crosstabs):
        img = io.BytesIO()
        fig.savefig(img, format="png", dpi=150, facecolor=fig.get_facecolor())
        plt.close(fig)
        img.seek(0)
        slide = prs.slides.add_slide(blank)
        slide.shapes.add_picture(img, 0, 0, width=prs.slide_width, height=prs.slide_height)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()
