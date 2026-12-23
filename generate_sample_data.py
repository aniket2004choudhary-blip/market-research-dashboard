"""Generate a synthetic pharma market-research survey in the raw, coded format
the dashboard expects. Every name and answer here is made up.

Usage:  python generate_sample_data.py [n_respondents] [output.xlsx]
"""
import sys

import numpy as np
import pandas as pd

SEED = 42

# One row per variable. Labels use "code=label; code=label".
CODEBOOK = [
    ("RespID", "Response ID", "id", "", ""),
    ("Q1_F", "Respondent first name", "text", "", ""),
    ("Q1_L", "Respondent last name", "text", "", ""),
    ("Q2", "Gender", "single",
     "1=Male; 2=Female; 3=Third gender; 4=Prefer not to say; 0=Do not consent", ""),
    ("Q3", "Specialty", "single",
     "1=Cardiologist; 2=Endocrinologist; 3=Diabetologist; 4=General physician; 5=Other", ""),
    ("Q4", "Zone of practice", "single", "1=North; 2=South; 3=East; 4=West", ""),
    ("Q5", "Years in practice", "numeric", "", ""),
    ("Q6", "Patients seen per month", "numeric", "", ""),
    ("Q7", "Do you currently prescribe Product X?", "single", "1=Yes; 2=No", ""),
    ("Q8", "How much Product X do you expect to buy next year (INR)?", "numeric", "", "Q7=1"),
    ("Q9", "What share of your patients currently use Product X?", "percent", "", "Q7=1"),
    ("Q10", "To what share of your patients do you recommend Product X?", "percent", "", "Q7=1"),
    ("Q11", "How likely are you to recommend Product X next year?", "scale",
     "1=Very unlikely; 2=Unlikely; 3=Neutral; 4=Likely; 5=Very likely", ""),
    ("Q12", "How likely are you to recommend Product X to a colleague? (0-10)", "nps", "", ""),
    ("Q13", "Satisfaction with Product X efficacy", "scale",
     "1=Very dissatisfied; 2=Dissatisfied; 3=Neutral; 4=Satisfied; 5=Very satisfied", "Q7=1"),
    ("Q14", "Satisfaction with Product X side-effect profile", "scale",
     "1=Very dissatisfied; 2=Dissatisfied; 3=Neutral; 4=Satisfied; 5=Very satisfied", "Q7=1"),
    ("Q15", "Main reason for prescribing Product X", "single",
     "1=Efficacy; 2=Safety; 3=Price; 4=Patient convenience; 5=Rep support", "Q7=1"),
    ("Q16_1", "Other products you prescribe: Competitor A", "multi", "1=Selected; 0=Not selected", ""),
    ("Q16_2", "Other products you prescribe: Competitor B", "multi", "1=Selected; 0=Not selected", ""),
    ("Q16_3", "Other products you prescribe: Competitor C", "multi", "1=Selected; 0=Not selected", ""),
    ("Q16_4", "Other products you prescribe: None of these", "multi", "1=Selected; 0=Not selected", ""),
    ("Q17", "Preferred source of product information", "single",
     "1=Medical rep; 2=Conferences; 3=Journals; 4=Digital / webinars", ""),
    ("Q18", "How do you see Product X's price?", "single",
     "1=Too expensive; 2=Slightly expensive; 3=Fair; 4=Good value", ""),
    ("Q19", "Would you switch to a cheaper alternative?", "single", "1=Yes; 2=No; 3=Maybe", ""),
    ("Q20", "Any other comments on Product X?", "text", "", ""),
]

FIRST = ["Aarav", "Vivaan", "Aditya", "Ishaan", "Kabir", "Rohan", "Arjun", "Karan", "Neha",
         "Priya", "Ananya", "Diya", "Kavya", "Meera", "Riya", "Sana", "Tara", "Zoya", "Alex",
         "Sam", "Nikhil", "Pooja", "Rahul", "Simran", "Varun", "Isha", "Dev", "Nisha"]
LAST = ["Sharma", "Verma", "Iyer", "Nair", "Reddy", "Gupta", "Mehta", "Khan", "Das", "Singh",
        "Patel", "Rao", "Bose", "Kapoor", "Joshi", "Menon", "Pillai", "Saxena", "Malhotra"]
COMMENTS = ["Works well for most patients", "Price is a barrier for some patients",
            "Would like more patient education material", "Good results in elderly patients",
            "Supply was patchy last quarter", "Side effects are manageable",
            "Rep visits are helpful", "Need a lower-dose option", ""]


def make_data(n: int, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        r = {"RespID": 1001 + i,
             "Q1_F": rng.choice(FIRST), "Q1_L": rng.choice(LAST)}
        r["Q2"] = int(rng.choice([1, 2, 3, 4, 0], p=[0.52, 0.36, 0.02, 0.04, 0.06]))
        if r["Q2"] == 0:          # no consent: nothing else is asked
            rows.append(r)
            continue
        r["Q3"] = int(rng.choice([1, 2, 3, 4, 5], p=[0.22, 0.2, 0.18, 0.32, 0.08]))
        r["Q4"] = int(rng.choice([1, 2, 3, 4], p=[0.32, 0.28, 0.15, 0.25]))
        r["Q5"] = int(np.clip(rng.gamma(4, 3.2), 1, 40))
        r["Q6"] = int(np.clip(rng.normal(380, 140), 40, 900))
        specialist = r["Q3"] in (1, 2, 3)
        uses = rng.random() < (0.72 if specialist else 0.45)
        r["Q7"] = 1 if uses else 2
        affinity = rng.normal(0.6 if uses else -0.4, 0.8)   # drives attitudes
        if uses:
            r["Q8"] = int(np.clip(rng.lognormal(10.6, 0.6), 5000, 200000) // 500 * 500)
            r["Q9"] = int(np.clip(rng.normal(28 + 10 * affinity, 12), 1, 90))
            r["Q10"] = int(np.clip(r["Q9"] + rng.normal(8, 8), 0, 100))
            r["Q13"] = int(np.clip(round(3.6 + 0.8 * affinity + rng.normal(0, 0.7)), 1, 5))
            r["Q14"] = int(np.clip(round(3.3 + 0.6 * affinity + rng.normal(0, 0.8)), 1, 5))
            r["Q15"] = int(rng.choice([1, 2, 3, 4, 5], p=[0.38, 0.22, 0.12, 0.18, 0.10]))
        r["Q11"] = int(np.clip(round(3.2 + 0.9 * affinity + rng.normal(0, 0.6)), 1, 5))
        r["Q12"] = int(np.clip(round(6.8 + 1.8 * affinity + rng.normal(0, 1.2)), 0, 10))
        comps = [int(rng.random() < p) for p in (0.55, 0.4, 0.25)]
        r.update({"Q16_1": comps[0], "Q16_2": comps[1], "Q16_3": comps[2],
                  "Q16_4": int(sum(comps) == 0)})
        r["Q17"] = int(rng.choice([1, 2, 3, 4], p=[0.35, 0.2, 0.15, 0.30]))
        r["Q18"] = int(rng.choice([1, 2, 3, 4], p=[0.25, 0.35, 0.28, 0.12]))
        r["Q19"] = int(rng.choice([1, 2, 3], p=[0.3 if affinity < 0 else 0.15, 0.45, 0.25]
                                  / np.sum([0.3 if affinity < 0 else 0.15, 0.45, 0.25])))
        r["Q20"] = rng.choice(COMMENTS)
        rows.append(r)
    cols = [c[0] for c in CODEBOOK]
    df = pd.DataFrame(rows).reindex(columns=cols)
    # A couple of deliberate data problems so the quality checks have something to show
    users = df.index[df["Q7"] == 1]
    df.loc[users[3], "Q9"] = 140     # percent above 100
    df.loc[users[11], "Q3"] = 9      # code not in the codebook
    return df


def make_codebook() -> pd.DataFrame:
    return pd.DataFrame(CODEBOOK, columns=["Variable", "Question", "Type", "Labels", "Base"])


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    out = sys.argv[2] if len(sys.argv) > 2 else "sample_data/sample_survey.xlsx"
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        make_data(n).to_excel(xw, sheet_name="Data", index=False)
        make_codebook().to_excel(xw, sheet_name="Codebook", index=False)
    print(f"Wrote {n} respondents to {out}")


if __name__ == "__main__":
    main()
