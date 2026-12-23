# Survey readout

Upload a raw, coded survey Excel file and get an interactive dashboard back: labelled charts for every question, a crosstab with significance testing, automatic key findings, data-quality checks, and a one-click PowerPoint and PDF readout.

![Dashboard preview](docs/preview.png)

*All data in this repo is synthetic. The sample survey is 200 made-up doctors answering questions about a made-up "Product X".*

## Why

Market-research survey data usually arrives as a grid of codes (`Q2 = 1`, `Q7 = 2`) plus a separate questionnaire that says what each code means. Turning that into a first readout means labelling, filtering, charting and testing by hand. This app does that first pass in seconds, so the analyst's time goes to the story instead of the formatting.

## What it does

- **Reads the codebook.** A `Codebook` sheet maps each variable to its question text, type and value labels, and the app labels every chart from it.
- **Handles consent.** Respondents coded `0` on the consent question (`Q2` in the sample) are left out of all analysis, and the count is shown at the top.
- **Charts by question type.** Single choice and multi-select get bar charts, rating scales get a light-to-dark bar with mean and top-2 box, numbers and percentages get histograms with mean and median, and 0 to 10 recommendation questions get a Net Promoter Score.
- **Respects routing.** A question asked only of some people (for example `Q8`, asked only if `Q7 = Yes`) is shown on the right base, and the card says who was asked.
- **Key findings.** Three headlines written from the data by fixed rules, such as the biggest statistically significant gap between groups.
- **Significance testing.** The crosstab shows column percentages with letters, the way research reports do. "28% B" means significantly higher than column B at 95% (two-proportion z-test). Columns with fewer than 30 respondents are not tested and are flagged.
- **Filters.** Slice every view by any single-choice question, such as gender, specialty or product use.
- **Data checks.** Flags codes that aren't in the codebook, percentages outside 0 to 100, answers from people outside a question's base, and blanks inside it.
- **Export.** Builds a PowerPoint deck and a PDF of the readout for the current filter. See [docs/sample_readout.pdf](docs/sample_readout.pdf).

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

Then open the address Streamlit prints. With no file uploaded, the sample survey loads.

To make a fresh sample file (any size):

```bash
python generate_sample_data.py 500 sample_data/my_sample.xlsx
```

## Input format

One Excel file with two sheets.

**Data**: one row per respondent, first column is the response ID, answers stored as numbers.

| RespID | Q1_F | Q1_L | Q2 | Q3 | Q7 | Q8 | Q9 | ... |
|---|---|---|---|---|---|---|---|---|
| 1001 | Aditya | Joshi | 1 | 4 | 2 | | | |
| 1002 | Zoya | Nair | 1 | 5 | 1 | 51500 | 63 | |

**Codebook**: one row per variable.

| Variable | Question | Type | Labels | Base |
|---|---|---|---|---|
| Q2 | Gender | single | 1=Male; 2=Female; 3=Third gender; 4=Prefer not to say; 0=Do not consent | |
| Q7 | Do you currently prescribe Product X? | single | 1=Yes; 2=No | |
| Q8 | How much Product X do you expect to buy next year (INR)? | numeric | | Q7=1 |
| Q11 | How likely are you to recommend Product X next year? | scale | 1=Very unlikely; ...; 5=Very likely | |
| Q16_1 | Other products you prescribe: Competitor A | multi | 1=Selected; 0=Not selected | |

Types: `id`, `text`, `single`, `multi` (one 0/1 column per option, sharing a stem like `Q16_`), `numeric`, `percent`, `scale`, `nps`. `Base` is optional and says who was asked. If there is no Codebook sheet, the app guesses a type for each column.

## Project layout

```
app.py                   Streamlit dashboard
survey_core.py           loading, labelling, filters, summaries, significance tests, key findings, checks
export.py                PowerPoint and PDF export (matplotlib + python-pptx)
theme.py                 colours, fonts and CSS
generate_sample_data.py  builds the synthetic sample survey
scripts/make_preview.py  renders docs/preview.png without a browser
sample_data/             synthetic sample survey
assets/fonts/            Bricolage Grotesque and Public Sans (SIL Open Font License)
```

## Deploy a free live demo

1. Push this repo to GitHub.
2. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub and choose **Create app**.
3. Pick this repo, branch `main` and file `app.py`, then deploy.

Anyone with the link can then upload their own file. Uploaded files are processed in memory and not saved by the app.

## Built with

Python, pandas, Streamlit, Plotly, matplotlib and python-pptx.

## License

Code: MIT, see [LICENSE](LICENSE). Fonts: SIL Open Font License, see [assets/fonts/OFL.txt](assets/fonts/OFL.txt).
