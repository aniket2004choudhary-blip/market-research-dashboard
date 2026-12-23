"""Visual design tokens shared by the app and the static preview.

Design notes: a physician-survey readout for a brand team. Cool clinical grey
surface, slate ink, one data blue (validated categorical slot 1), and a
red / grey / green diverging set reserved for NPS. Bricolage Grotesque carries
the question codes, the one bold element; Public Sans does the reading.
"""
INK = "#1B2A3A"
INK_2 = "#56657A"       # secondary text
SURFACE = "#F3F5F7"
PANEL = "#FFFFFF"
RULE = "#DDE2E8"
DATA = "#257DE0"        # single-series marks
DATA_SOFT = "#CFE0F7"
SCALE = ["#CFE0F7", "#A3C4EE", "#6FA2E6", "#3F84E0", "#1F63B8"]   # 1..5, one hue light->dark
NPS = {"detractors": "#D9474B", "passives": "#B8C0CB", "promoters": "#1E8A4C"}
HEAT = "Blues"

HEAD_FONT = "Bricolage Grotesque"
BODY_FONT = "Public Sans"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,600;12..96,800&family=Public+Sans:wght@400;500;600&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, input, textarea, button, select {{
  font-family: '{BODY_FONT}', system-ui, sans-serif; font-variant-numeric: tabular-nums;
}}
.block-container {{ padding-top: 2.2rem; max-width: 1320px; }}
h1, h2, h3 {{ font-family: '{HEAD_FONT}', sans-serif; color: {INK}; letter-spacing: -0.01em; }}
section[data-testid="stSidebar"] {{ background: {PANEL}; border-right: 1px solid {RULE}; }}
.readout-title {{ font-family: '{HEAD_FONT}'; font-weight: 800; font-size: 2.4rem; line-height: 1.05;
  color: {INK}; margin: 0; }}
.readout-sub {{ color: {INK_2}; margin: .35rem 0 1.4rem; font-size: .95rem; }}
.flow {{ display: flex; align-items: stretch; gap: 0; margin-bottom: 1.6rem; background: {PANEL};
  border: 1px solid {RULE}; border-radius: 8px; overflow: hidden; }}
.flow-step {{ flex: 1; padding: .9rem 1.1rem; border-right: 1px solid {RULE}; position: relative; }}
.flow-step:last-child {{ border-right: none; }}
.flow-step .n {{ font-family: '{HEAD_FONT}'; font-weight: 800; font-size: 1.9rem; color: {INK}; line-height: 1; }}
.flow-step .l {{ color: {INK_2}; font-size: .85rem; margin-top: .35rem; }}
.flow-step.out .n {{ color: #B4383C; }}
.flow-step.now {{ background: #EEF4FD; }}
.flow-step.now .n {{ color: {DATA}; }}
.flow-bar {{ height: 4px; background: {DATA_SOFT}; border-radius: 2px; margin-top: .6rem; }}
.flow-bar > span {{ display: block; height: 4px; background: {DATA}; border-radius: 2px; }}
.findings {{ background: {PANEL}; border: 1px solid {RULE}; border-left: 4px solid {DATA};
  border-radius: 8px; padding: 1rem 1.4rem .6rem; margin-bottom: 1.6rem; }}
.findings-title {{ font-family: '{HEAD_FONT}'; font-weight: 800; font-size: 1.25rem; margin: 0 0 .4rem; color: {INK}; }}
.findings ol {{ margin: 0 0 .4rem 1.1rem; padding: 0; }}
.findings li {{ margin: .35rem 0; line-height: 1.45; max-width: 78ch; }}
.findings li::marker {{ font-family: '{HEAD_FONT}'; font-weight: 800; color: {DATA}; }}
.findings li b {{ font-weight: 700; color: {INK}; }}
.findings-note {{ color: {INK_2}; font-size: .8rem; margin: .2rem 0 .4rem; }}
.qhead {{ display: flex; gap: .8rem; align-items: baseline; margin: .2rem 0 -.2rem; }}
.qhead .code {{ font-family: '{HEAD_FONT}'; font-weight: 800; font-size: 1.7rem; color: {DATA}; min-width: 3.2rem; }}
.qhead .text {{ font-weight: 600; color: {INK}; font-size: 1rem; line-height: 1.3; }}
.qbase {{ color: {INK_2}; font-size: .82rem; margin: -.4rem 0 1.2rem 4rem; }}
div[data-testid="stVerticalBlockBorderWrapper"] {{ background: {PANEL}; border-color: {RULE} !important; }}
.stTabs [data-baseweb="tab"] {{ font-weight: 600; }}
</style>
"""
