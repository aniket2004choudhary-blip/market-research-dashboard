import os
import sys
from importlib import import_module
from pathlib import Path

import pytest

sys.path.insert(0, os.environ.get("SOLUTIONS", str(Path(__file__).parent)))
e = import_module("exercises")


def test_ex1_label():
    assert e.ex1_label(1, {1: "Yes"}) == "Yes" and e.ex1_label(9, {1: "Yes"}) == "Code 9 (not in codebook)"


def test_ex2_parse_labels():
    assert e.ex2_parse_labels(" 1=Yes;2 = No ; ") == {1: "Yes", 2: "No"}
    assert e.ex2_parse_labels("1=a=b") == {1: "a=b"}


def test_ex3_percentages():
    assert e.ex3_percentages(["a", "a", "b", None]) == {"a": 66.7, "b": 33.3} and e.ex3_percentages([None]) == {}


def test_ex4_mean():
    assert e.ex4_mean_without_dont_know([4, 5, 99, None], {99}) == 4.5
    assert e.ex4_mean_without_dont_know([99], {99}) is None


def test_ex5_nps():
    assert e.ex5_nps([10, 9, 8, 7, 0, 99]) == pytest.approx(20)


def test_ex6_top2():
    assert e.ex6_top2([5, 4, 3, 1]) == 50 and e.ex6_top2([7, 6, 5, 5], top=7) == 50


def test_ex7_filter():
    rows = [{"zone": "N", "sex": "F"}, {"zone": "N", "sex": "M"}, {"zone": "S", "sex": "F"}]
    assert e.ex7_filter_rows(rows, {"zone": ["N"], "sex": ["F"]}) == rows[:1] and e.ex7_filter_rows(rows, {}) == rows


def test_ex8_weighted():
    assert e.ex8_weighted_share([True, False], [3, 1]) == 75


def test_ex9_z():
    assert e.ex9_z_score(.60, 100, .45, 100) == pytest.approx(2.124, abs=.001) and e.ex9_z_score(0, 50, 0, 50) == 0


def test_ex10_numbers():
    assert e.ex10_unknown_numbers("NPS is 12 from 200 people", {"12"}) == ["200"]
