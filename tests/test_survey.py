import io
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import export as ex  # noqa: E402
import stress_files as sf  # noqa: E402
import survey_core as sc  # noqa: E402

SAMPLE = ROOT / "sample_data" / "sample_survey.xlsx"


@pytest.fixture(scope="session")
def files(tmp_path_factory):
    folder = tmp_path_factory.mktemp("stress")
    return {name: sc.load_survey(sf.write(name, folder)) for name in sf.ALL}


@pytest.fixture(scope="session")
def sample():
    return sc.load_survey(SAMPLE)


def book(data, cb=None) -> io.BytesIO:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        data.to_excel(xw, sheet_name="Data", index=False)
        if cb is not None:
            pd.DataFrame(cb, columns=sf.CB).to_excel(xw, sheet_name="Codebook", index=False)
    buf.seek(0)
    return buf


@pytest.mark.parametrize("name", list(sf.ALL))
def test_every_stress_file_runs_end_to_end(files, name):
    s = files[name]
    sc.quality_report(s)
    findings = sc.key_findings(s.data, s)
    assert ex.to_pptx(s.data, s, findings, "No filters")[:2] == b"PK"
    assert ex.to_pdf(s.data, s, findings, "No filters")[:4] == b"%PDF"
    assert len(sc.labelled(s.data, s)) == len(s.data)


# ---- each file's own trap ----
def test_blank_rows_are_dropped_and_blanks_not_counted(files):
    s = files["missing_values"]
    q = s.questions["Q11"]
    assert sc.scale_stats(s.data, q)["n"] == s.data["Q11"].notna().sum()


def test_multi_selects_with_shared_first_word_stay_separate(files):
    s = files["multi_select"]
    assert {k: len(v) for k, v in s.groups.items()} == {"BRAND_AWARE": 4, "BRAND_USED": 3}
    used = sc.multi_summary(s.data, s, "BRAND_USED").set_index("Answer")
    assert used.at["Brand 1", "Count"] == (sf.multi_select()[0]["BRAND_USED_1"] == "Yes").sum()


def test_weights_change_the_answer(files):
    s = files["weights"]
    q = s.questions["BUY"]
    assert sc.single_summary(s.data, q)["Percent"].tolist() == [40.0, 60.0]
    assert sc.single_summary(s.data, q, s.weight)["Percent"].tolist() == [50.0, 50.0]   # .5*30% + .5*70%
    assert sc.quality_report(s)["weight"]["effective_n"] == 300


def test_odd_headers_are_matched(files):
    s = files["odd_headers"]
    assert {"Q3", "Q7", "Q9"} <= set(s.data.columns) and s.data.columns.is_unique


def test_fifty_thousand_rows_is_quick(files):
    s = files["fifty_thousand"]
    t = time.time()
    sc.key_findings(s.data, s)
    sc.quality_checks(s)
    assert len(s.data) > 45_000 and time.time() - t < 10


def test_dont_know_codes_are_not_scores(files):
    s = files["special_codes"]
    assert sc.scale_stats(s.data, s.questions["SAT"])["mean"] <= 5
    r = sc.nps(s.data, s.questions["REC"])
    assert r["promoters"] == 0 and r["n"] == 160


def test_zero_is_only_a_refusal_when_the_label_says_so(files):
    s = files["zero_is_an_answer"]
    assert s.no_consent == 0 and len(s.data) == 100


def test_typed_answers_are_read_or_reported(files):
    s = files["text_in_numbers"]
    assert sc.numeric_stats(s.data, s.questions["SPEND"])["n"] == 5
    assert s.data["GEN"].tolist()[:6] == [1, 2, 1, 2, 1, 2]
    assert {"?", "about 5"} <= set(sc.quality_checks(s)["Value"])


def test_letters_continue_after_z(files):
    s = files["wide_banner"]
    table, info, _ = sc.sig_crosstab(s.data, s.questions["USE"], s.questions["CITY"])
    assert info["Letter"].tolist()[25:28] == ["Z", "AA", "AB"]
    assert table.iloc[0, -1].endswith("Z,AA,AB,AC")


# ---- maths, checked against hand-worked numbers ----
def test_ztest_matches_known_value():
    # 60/100 v 45/100: pooled p .525, se .07062, z 2.124, p .0337
    assert sc.prop_ztest(.60, 100, .45, 100) == pytest.approx(.0337, abs=.0005)


def test_nps_by_hand():
    s = sc.load_survey(book(pd.DataFrame({"ID": range(10), "N": [10, 9, 9, 8, 7, 6, 5, 0, 10, 99]}),
                            [("ID", "", "id", "", ""), ("N", "Recommend", "nps", "", "")]))
    r = sc.nps(s.data, s.questions["N"])
    assert r["n"] == 9 and r["nps"] == pytest.approx((4 - 3) / 9 * 100)


def test_pick_all_uses_its_base_and_can_pass_100():
    d = pd.DataFrame({"ID": range(4), "U": [1, 1, 2, 2], "M_1": [1, 1, np.nan, np.nan], "M_2": [1, 0, np.nan, np.nan]})
    s = sc.load_survey(book(d, [("ID", "", "id", "", ""), ("U", "User", "single", "1=Yes; 2=No", ""),
                                ("M_1", "Used: A", "multi", "", "U=1"), ("M_2", "Used: B", "multi", "", "U=1")]))
    assert sc.multi_summary(s.data, s, "M").set_index("Answer")["Percent"].to_dict() == {"A": 100.0, "B": 50.0}


def test_base_with_several_conditions():
    d = pd.DataFrame({"ID": range(4), "A": [1, 2, 3, 1], "B": [1, 1, 1, 2], "C": [5, 5, np.nan, np.nan]})
    s = sc.load_survey(book(d, [("ID", "", "id", "", ""), ("A", "", "single", "1=x; 2=y; 3=z", ""),
                                ("B", "", "single", "1=x; 2=y", ""), ("C", "", "numeric", "", "A=1,2 and B=1")]))
    assert sc.base_mask(s.data, s.questions["C"]).tolist() == [True, True, False, False]


def test_random_data_rarely_gives_a_significant_gap():
    """Without the correction, noise 'finds' a gap in most files. With it, about 1 in 20 at worst."""
    hits = 0
    for seed in range(40):
        rng = np.random.default_rng(seed)
        d = pd.DataFrame({"ID": range(300), **{f"V{i}": rng.integers(1, 4, 300) for i in range(8)}})
        s = sc.load_survey(book(d, [("ID", "", "id", "", "")] + [(f"V{i}", f"V{i}", "single", "1=a; 2=b; 3=c", "") for i in range(8)]))
        hits += sc.biggest_gap(s.data, s) is not None
    assert hits <= 5


def test_sample_numbers_match_a_direct_count(sample):
    raw = pd.read_excel(SAMPLE)
    raw = raw[raw["Q2"] != 0]
    t = sc.single_summary(sample.data, sample.questions["Q7"]).set_index("Answer")
    assert t.at["Yes", "Count"] == (raw["Q7"] == 1).sum()
    assert sc.numeric_stats(sample.data, sample.questions["Q6"])["mean"] == pytest.approx(raw["Q6"].mean())


# ---- bad and hostile files ----
def test_not_an_excel_file():
    with pytest.raises(sc.SurveyError, match="valid .xlsx"):
        sc.load_survey(io.BytesIO(b"hello"))


def test_zip_bomb_is_refused(monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * 5_000_000)
    monkeypatch.setattr(sc, "MAX_UNZIPPED_MB", 1)
    with pytest.raises(sc.SurveyError, match="unsafe size"):
        sc.load_survey(io.BytesIO(buf.getvalue()))


def test_empty_sheet_and_unmatched_codebook():
    with pytest.raises(sc.SurveyError):
        sc.load_survey(book(pd.DataFrame({"A": []})))
    with pytest.raises(sc.SurveyError, match="match"):
        sc.load_survey(book(pd.DataFrame({"A": [1], "B": [2]}), [("X", "", "single", "", "")]))


def test_formulas_and_html_are_defused():
    out = sc.csv_safe(pd.DataFrame({"t": ["=HYPERLINK(1)", "fine", "-1+1"], "n": [-1, 2, 3]}))
    assert out["t"].tolist() == ["'=HYPERLINK(1)", "fine", "'-1+1"] and out["n"].tolist() == [-1, 2, 3]
    html = sc.bold_numbers_html("<script>alert(5)</script> is 20% of Q7")
    assert "<script>" not in html and "<b>20%</b>" in html and "<b>7</b>" not in html


def test_powerpoint_charts_are_editable(sample):
    from pptx import Presentation
    deck = Presentation(io.BytesIO(ex.to_pptx(sample.data, sample, ["One"], "None", [("Q3", "Q7")])))
    shapes = [s for slide in deck.slides for s in slide.shapes]
    assert sum(s.has_chart for s in shapes) >= 15 and not any(s.shape_type == 13 for s in shapes)
    assert sum(s.has_table for s in shapes) == 1
