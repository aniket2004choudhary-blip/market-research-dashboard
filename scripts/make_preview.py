"""Render a static PNG preview of the dashboard's Overview tab from a survey file,
using the same survey_core functions and theme tokens as the app. Useful for a
README image when no browser is around to take a screenshot.

Usage:  python scripts/make_preview.py [input.xlsx] [output.png]
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import FancyBboxPatch, Rectangle

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import survey_core as sc  # noqa: E402
import theme as T  # noqa: E402

for f in (ROOT / "assets" / "fonts").glob("*.ttf"):
    fm.fontManager.addfont(str(f))
HEAD = fm.FontProperties(fname=str(ROOT / "assets/fonts/BricolageGrotesque-Bold.ttf"))
plt.rcParams.update({"font.family": "Public Sans", "font.size": 10, "text.color": T.INK,
                     "axes.edgecolor": T.RULE, "axes.spines.top": False, "axes.spines.right": False,
                     "xtick.color": T.INK_2, "ytick.color": T.INK, "axes.labelcolor": T.INK_2})

FIG_W, FIG_H = 16, 23.5


def panel(fig, x, y, w, h, fc=T.PANEL, ec=T.RULE, r=0.004):
    fig.patches.append(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                      transform=fig.transFigure, fc=fc, ec=ec, lw=1, zorder=-5))


CARDS = []
CH = 0.158


def qhead(fig, i, code, text, base):
    x0, y0 = CARDS[i]
    y = y0 + CH - 0.03
    fig.text(x0 + 0.012, y - 0.002, code, fontproperties=HEAD, fontsize=20, color=T.DATA, va="baseline")
    fig.text(x0 + 0.057, y, text, fontsize=11, fontweight="semibold", va="baseline")
    fig.text(x0 + 0.057, y - 0.012, base, fontsize=8.8, color=T.INK_2, va="baseline")


def hbar(ax, summ):
    ax.barh(range(len(summ)), summ["Percent"], color=T.DATA, height=0.55)
    for i, p in enumerate(summ["Percent"]):
        ax.text(p + 1, i, f"{p:.0f}%", va="center", fontsize=9.5)
    ax.set_yticks(range(len(summ)), summ["Answer"], fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlim(0, summ["Percent"].max() * 1.25)
    ax.set_xticks([]); ax.spines["bottom"].set_visible(False); ax.spines["left"].set_color(T.RULE)
    ax.tick_params(axis="y", length=0)


def hist(ax, vals, mean, label, bins, rng=None):
    ax.hist(vals, bins=bins, range=rng, color=T.DATA, edgecolor=T.PANEL, linewidth=2)
    ax.axvline(mean, ls=":", color=T.INK, lw=1.5)
    ax.text(mean, ax.get_ylim()[1] * 0.95, f"  {label}", fontsize=9, va="top")
    ax.set_ylabel("Respondents", fontsize=9)
    ax.grid(axis="y", color="#EDF0F3"); ax.set_axisbelow(True)
    ax.tick_params(length=0, labelsize=9)


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "sample_data/sample_survey.xlsx")
    out = sys.argv[2] if len(sys.argv) > 2 else str(ROOT / "docs/preview.png")
    s = sc.load_survey(src)
    df, q = s.data, s.questions

    fig = plt.figure(figsize=(FIG_W, FIG_H), dpi=110, facecolor=T.SURFACE)

    # Sidebar
    fig.patches.append(Rectangle((0, 0), 0.185, 1, transform=fig.transFigure, fc=T.PANEL, ec="none", zorder=-10))
    fig.lines.append(plt.Line2D([0.185, 0.185], [0, 1], transform=fig.transFigure, color=T.RULE))
    fig.text(0.015, 0.978, "Survey readout", fontproperties=HEAD, fontsize=17)
    panel(fig, 0.015, 0.925, 0.155, 0.036, fc="#F7F9FB", ec="#C3CBD5")
    fig.text(0.0925, 0.943, "Drop your survey Excel here", ha="center", va="center", fontsize=9, color=T.INK_2)
    y = 0.9
    fig.text(0.015, y, "Filter by", fontsize=10.5, fontweight="semibold")
    for var in ("Q2", "Q3", "Q7"):
        y -= 0.022
        fig.text(0.015, y, q[var].text, fontsize=9.2)
        cx, y = 0.015, y - 0.02
        for c in q[var].labels.values():
            w = 0.0052 * len(c) + 0.013
            if cx + w > 0.172:
                cx, y = 0.015, y - 0.018
            panel(fig, cx, y - 0.004, w, 0.014, fc="#E4EEFB", ec="none", r=0.003)
            fig.text(cx + 0.0065, y + 0.003, c, fontsize=7.8, color="#1F55A8", va="center")
            cx += w + 0.004
        y -= 0.01

    # Header
    L = 0.205
    fig.text(L, 0.971, "Survey readout", fontproperties=HEAD, fontsize=30)
    fig.text(L, 0.957, "sample_survey.xlsx, made-up data. Codes are turned into labels using the Codebook sheet.",
             fontsize=10, color=T.INK_2)
    # Respondent flow strip: the one bold element besides the question codes
    steps = [("", s.total, "responses in the file"), ("out", s.no_consent, "did not consent, left out"),
             ("", len(df), "respondents analysed"), ("now", len(df), "in your current filter")]
    fx, fw, fy, fh = L, 0.78, 0.897, 0.047
    panel(fig, fx, fy, fw, fh)
    sw = fw / len(steps)
    for i, (cls, n, lab) in enumerate(steps):
        x0 = fx + i * sw
        if cls == "now":
            fig.patches.append(Rectangle((x0, fy), sw - 0.001, fh, transform=fig.transFigure, fc="#EEF4FD", ec="none"))
        if i:
            fig.lines.append(plt.Line2D([x0, x0], [fy, fy + fh], transform=fig.transFigure, color=T.RULE))
        col = {"out": "#B4383C", "now": T.DATA}.get(cls, T.INK)
        fig.text(x0 + 0.012, fy + 0.024, str(n), fontproperties=HEAD, fontsize=24, color=col)
        fig.text(x0 + 0.012, fy + 0.014, lab, fontsize=9, color=T.INK_2)
        share = n / s.total
        fig.patches.append(Rectangle((x0 + 0.012, fy + 0.007), sw - 0.024, 0.0025, transform=fig.transFigure,
                                     fc=T.DATA_SOFT, ec="none"))
        fig.patches.append(Rectangle((x0 + 0.012, fy + 0.007), (sw - 0.024) * share, 0.0025,
                                     transform=fig.transFigure, fc=T.DATA, ec="none"))
    # Key findings
    import textwrap
    findings = sc.key_findings(df, s)
    ky, kh = 0.781, 0.105
    panel(fig, L, ky, 0.78, kh)
    fig.patches.append(Rectangle((L, ky), 0.0035, kh, transform=fig.transFigure, fc=T.DATA, ec="none"))
    fig.text(L + 0.018, ky + kh - 0.02, "Key findings", fontproperties=HEAD, fontsize=15)
    yy = ky + kh - 0.036
    for i, f in enumerate(findings):
        fig.text(L + 0.018, yy, f"{i + 1}", fontproperties=HEAD, fontsize=13, color=T.DATA, va="top")
        from export import rich_text
        yy = rich_text(fig, L + 0.035, yy, f, 0.73, fontsize=10, line_gap=1.5) - 0.002
    fig.text(L + 0.018, ky + 0.006, "Written automatically from the data, using significance tests at 95%. "
             "Check them before you share.", fontsize=8.5, color=T.INK_2)
    # Tabs
    tx = L
    for i, t in enumerate(["Overview", "Question explorer", "Crosstab", "Data checks", "Data"]):
        fig.text(tx, 0.764, t, fontsize=10.5, fontweight="semibold", color=T.DATA if i == 0 else T.INK_2)
        if i == 0:
            fig.lines.append(plt.Line2D([tx, tx + 0.053], [0.759, 0.759], transform=fig.transFigure,
                                        color=T.DATA, lw=2.5))
        tx += 0.0068 * len(t) + 0.032
    fig.lines.append(plt.Line2D([L, 0.985], [0.758, 0.758], transform=fig.transFigure, color=T.RULE))

    # Card grid: 4 rows x 2 cols
    col_x = [L, L + 0.397]
    cw, ch, gap = 0.383, CH, 0.016
    row_top = 0.745
    cards = []
    for r in range(4):
        for c in range(2):
            y0 = row_top - (r + 1) * ch - r * gap
            panel(fig, col_x[c], y0, cw, ch)
            cards.append((col_x[c], y0)); CARDS.append((col_x[c], y0))

    def axes_in(i, left=0.11, right=0.04, top=0.052, bottom=0.02):
        x0, y0 = cards[i]
        return fig.add_axes([x0 + left, y0 + bottom, cw - left - right, ch - top - bottom])

    sm = sc.single_summary(df, q["Q3"]); sm = sm[~sm["Answer"].str.startswith("Code")]
    a = axes_in(0); hbar(a, sm)
    qhead(fig, 0, "Q3", "Specialty", f"Asked to all who consented. n = {int(sm['Count'].sum()) + 1}")

    sm = sc.single_summary(df, q["Q7"])
    a = axes_in(1); hbar(a, sm)
    qhead(fig, 1, "Q7", "Do you currently prescribe Product X?", f"Asked to all who consented. n = {sm['Count'].sum()}")

    st8 = sc.numeric_stats(df, q["Q8"])
    a = axes_in(2, bottom=0.035); hist(a, sc.base_of(df, q["Q8"]) / 1000, st8["mean"] / 1000,
                                        f"mean Rs {st8['mean']/1000:,.0f}k", 20)
    a.set_xlabel("Rs thousand", fontsize=9)
    qhead(fig, 2, "Q8", "Expected Product X purchase next year (INR)",
          f"Asked only if Q7 = Yes. n = {st8['n']}, median Rs {st8['median']:,.0f}")

    st9 = sc.numeric_stats(df, q["Q9"])
    a = axes_in(3, bottom=0.035); hist(a, sc.base_of(df, q["Q9"]).clip(0, 100), st9["mean"],
                                        f"mean {st9['mean']:.0f}%", 10, (0, 100))
    a.set_xlabel("% of patients", fontsize=9)
    qhead(fig, 3, "Q9", "Share of your patients on Product X",
          f"Asked only if Q7 = Yes. n = {st9['n']}, median {st9['median']:.0f}%")

    sm = sc.single_summary(df, q["Q11"]); ss = sc.scale_stats(df, q["Q11"])
    a = axes_in(4, left=0.08, bottom=0.04)
    a.bar(range(len(sm)), sm["Percent"], color=T.SCALE, width=0.62)
    for i, p in enumerate(sm["Percent"]):
        a.text(i, p + 1, f"{p:.0f}%", ha="center", fontsize=9.5)
    a.set_xticks(range(len(sm)), [x.replace("Very ", "Very\n") for x in sm["Answer"]], fontsize=9)
    a.set_yticks([]); a.spines["left"].set_visible(False); a.tick_params(length=0)
    a.set_ylim(0, sm["Percent"].max() * 1.2)
    qhead(fig, 4, "Q11", "How likely are you to recommend Product X next year?",
          f"Asked to all who consented. n = {ss['n']}, mean {ss['mean']:.2f}, top-2 box {ss['top2']:.0f}%")

    r = sc.nps(df, q["Q12"])
    x0, y0 = cards[5]
    fig.text(x0 + 0.035, y0 + 0.07, f"NPS {r['nps']:+.0f}", fontproperties=HEAD, fontsize=34)
    a = fig.add_axes([x0 + 0.035, y0 + 0.028, cw - 0.07, 0.03])
    left = 0
    for name, col in T.NPS.items():
        a.barh([0], [r[name]], left=left, color=col, height=1, edgecolor=T.PANEL, linewidth=2)
        a.text(left + r[name] / 2, 0, f"{name.title()} {r[name]:.0f}%", ha="center", va="center", fontsize=9.5,
               color=T.INK if name == "passives" else "white", fontweight="semibold")
        left += r[name]
    a.set_xlim(0, 100); a.axis("off")
    fig.text(x0 + 0.035, y0 + 0.012, "Share of promoters (9 to 10) minus detractors (0 to 6)", fontsize=8.8,
             color=T.INK_2)
    qhead(fig, 5, "Q12", "Would you recommend Product X to a colleague? (0 to 10)", f"Asked to all who consented. n = {r['n']}")

    sm = sc.multi_summary(df, s, "Q16").iloc[::-1]
    a = axes_in(6); hbar(a, sm)
    qhead(fig, 6, "Q16", "Other products you prescribe (pick all that apply)", f"Asked to all who consented. n = {len(df)}")

    table, info, pct = sc.sig_crosstab(df, q["Q3"], q["Q7"])
    keep = [i for i in table.index if not str(i).startswith("Code")]
    table, pct = table.loc[keep], pct.loc[keep]
    a = axes_in(7, left=0.12, right=0.03, bottom=0.03, top=0.065)
    a.set_xlim(-0.5, table.shape[1] - 0.5); a.set_ylim(table.shape[0] - 0.5, -1.7)
    for j, (col, base) in enumerate(zip(table.columns, info["Base"])):
        a.text(j, -1.05, f"{col}\nn = {base}", ha="center", va="center", fontsize=9, color=T.INK_2)
    for i in range(table.shape[0]):
        for j in range(table.shape[1]):
            v = table.values[i, j]
            sig = " " in v
            a.add_patch(Rectangle((j - 0.48, i - 0.42), 0.96, 0.84, fc="#E4EEFB" if sig else "#F7F9FB", ec="none"))
            a.text(j, i, v, ha="center", va="center", fontsize=10.5,
                   color="#1F55A8" if sig else T.INK, fontweight="semibold" if sig else "normal")
    a.set_yticks(range(table.shape[0]), table.index, fontsize=9.5); a.set_xticks([])
    a.tick_params(length=0)
    for sp in a.spines.values():
        sp.set_visible(False)
    qhead(fig, 7, "Q3×Q7", "", "")
    fig.text(CARDS[7][0] + 0.1, CARDS[7][1] + CH - 0.03, "Crosstab: specialty by Product X use", fontsize=11,
             fontweight="semibold")
    fig.text(CARDS[7][0] + 0.1, CARDS[7][1] + CH - 0.042, "Column %. A letter means significantly higher than "
             "that column at 95%.", fontsize=8.8, color=T.INK_2)

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, facecolor=T.SURFACE)
    from PIL import Image          # trim the empty strip below the last row of cards
    im = Image.open(out)
    bottom = row_top - 4 * ch - 3 * gap - 0.015
    im.crop((0, 0, im.width, int(im.height * (1 - bottom)))).save(out)
    print("Saved", out)


if __name__ == "__main__":
    main()
