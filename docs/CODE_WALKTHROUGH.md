# Code walkthrough

Read this with the code open. The order below is the order in which a file moves through the app.

## The one-minute version

An Excel file has two sheets: coded answers and a codebook that says what the codes mean. `survey_core.py` reads both and does all the maths. `app.py` shows the results. `ai.py` turns a typed question into a calculation. `export.py` builds the slides.

The main design choice is that **all the maths sits in one file with no screen code**. That is why it can be tested without a browser, and why the page, the slides and the question box always agree.

## survey_core.py: loading and maths

| Part | What it does |
|---|---|
| `Question` | One row of the codebook: name, wording, type, answer labels, who was asked |
| `Survey` | The whole file after cleaning: data, questions, weight column, people removed |
| `load_survey` | Opens the file, refuses unsafe ones, matches headers to the codebook, removes refusals |
| `parse_base`, `base_mask` | Turn `Q7=1` into "keep people who answered 1 on Q7" |
| `base_of` | The usable answers to one question: no blanks, no "Don't know", no impossible values |
| `single_summary`, `multi_summary` | Percentages for pick-one and pick-many questions |
| `numeric_stats`, `scale_stats`, `nps` | Averages, top-2 box, Net Promoter Score |
| `sig_crosstab` | Compares columns and adds letters where a gap is unlikely to be chance |
| `biggest_gap`, `finding_facts` | Search all groups for the largest real gap and write it as a fact |
| `quality_checks` | Lists impossible, repeated or misplaced answers |

**The base** is the set of people a percentage is out of. Most wrong survey numbers come from a wrong base. If only prescribers were asked Q8, then the average of Q8 is about prescribers, not everyone.

**Weights** make a sample look like the real population. If women are 30% of the sample but 50% of doctors, each woman counts for more. Weighting makes a sample less precise, so the tests use a smaller "effective" sample size.

**Significance**, worked by hand: 60% of 100 people against 45% of 100 people.
Pooled share = 52.5%. Standard error = sqrt(0.525 × 0.475 × (1/100 + 1/100)) = 0.0706. z = 0.15 / 0.0706 = 2.12. That is above 1.96, so the gap is significant at 95%.

**Why correct for many comparisons?** At 95%, about 1 in 20 comparisons looks significant by luck. The sample file has 118 comparisons, so about 6 would. The app divides 5% by 118 before it calls anything a finding. This is the Bonferroni correction. It is strict and can miss real gaps.

## ai.py: questions in plain English

1. `catalogue` lists the questions and answer options. It leaves out names, IDs, comments and all answers.
2. A model turns the typed question into a **plan**: operation, question, answer, filter, split.
3. `run_plan` checks the plan against the codebook and calculates. A plan that does not fit is refused.

There are two models with the same two methods, `plan` and `write`. `RuleModel` matches keywords and is free. `ClaudeModel` calls the Claude API. Because they are interchangeable, the app works with no key and the tests need no internet.

`check_sentence` reads a drafted summary sentence and rejects it if it holds a number that was not calculated. `summarise` then uses the plain fact instead.

## app.py: the page

Streamlit runs the whole file from top to bottom each time someone clicks. Two things follow:

- `@st.cache_data` remembers slow results, such as reading the file.
- `st.session_state` keeps values between runs, such as the crosstab you picked.

`escape` is used wherever survey text goes into HTML, so an answer containing code is shown as text.

## The other files

| File | Purpose |
|---|---|
| `export.py` | Builds PowerPoint (editable charts, python-pptx) and PDF (matplotlib) |
| `theme.py` | Colours, fonts and page styling |
| `evals.py` | 42 questions with the right plan for each; prints the scores |
| `generate_sample_data.py` | Makes the made-up survey |
| `scripts/make_preview.py` | Draws a picture of the dashboard without a browser |
| `tests/stress_files.py` | Makes ten awkward files: no codebook, weights, typed answers and more |
| `.github/workflows/tests.yml` | Runs the tests on GitHub after each push |

## Questions an interviewer may ask

**Why not let the AI calculate?** Language models can get arithmetic wrong and sound sure. Here a model only chooses the calculation, and a person can read the "How" line to check it.

**How do you know it works?** 67 tests, including checks against numbers worked out by hand. For questions, 11 of 12 on questions kept aside. That is a small set, so I would collect real ones next.

**What was the worst bug?** The first version treated any 0 on Q2 as "did not consent". On a file where 0 meant "no children", 60 of 100 people were left out. The page did show the count, but called them people who had refused.

**Why Streamlit?** It gives a usable page in one Python file. The cost is less control over layout, and the script reruns on each click.

**Why a z-test and not a t-test?** Shares of people are yes/no data with groups of 30 or more, where the z-test is standard. Averages would need a t-test, which the app does not do.

**What would you do next?** Test on real, permitted files; add t-tests for averages; add a login before any confidential use.

**Did you write this yourself?** Give the true answer: you directed it and used AI to write code. Then show you understand it by changing something live. The exercises are practice for that.
