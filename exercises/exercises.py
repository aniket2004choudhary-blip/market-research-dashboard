"""Write your answers here. Run: python -m pytest exercises -k ex1_"""


def ex1_label(code, labels):
    """Return the label for a code, or 'Code 9 (not in codebook)' if it is missing.
    ex1_label(1, {1: "Yes", 2: "No"}) -> "Yes"
    """
    raise NotImplementedError


def ex2_parse_labels(text):
    """Turn "1=Yes; 2=No" into {1: "Yes", 2: "No"}. Ignore extra spaces and empty parts."""
    raise NotImplementedError


def ex3_percentages(answers):
    """Return the percentage of each answer, rounded to 1 decimal. Skip None.
    ex3_percentages(["a", "a", "b", None]) -> {"a": 66.7, "b": 33.3}
    """
    raise NotImplementedError


def ex4_mean_without_dont_know(scores, missing):
    """Average the scores, leaving out None and any code in `missing`. Return None if nothing is left."""
    raise NotImplementedError


def ex5_nps(scores):
    """Net Promoter Score: % scoring 9-10 minus % scoring 0-6. Ignore anything outside 0-10."""
    raise NotImplementedError


def ex6_top2(scores, top=5):
    """Percentage of scores in the top two boxes (4 and 5 on a 5-point scale)."""
    raise NotImplementedError


def ex7_filter_rows(rows, filters):
    """Keep rows (dicts) that match every filter.
    ex7_filter_rows([{"zone": "North"}, {"zone": "South"}], {"zone": ["North"]}) -> [{"zone": "North"}]
    """
    raise NotImplementedError


def ex8_weighted_share(hits, weights):
    """Weighted percentage of True values. ex8_weighted_share([True, False], [3, 1]) -> 75.0"""
    raise NotImplementedError


def ex9_z_score(p1, n1, p2, n2):
    """z for the gap between two shares (0 to 1), using the pooled share. Return 0.0 if the error is 0."""
    raise NotImplementedError


def ex10_unknown_numbers(sentence, allowed):
    """List the numbers in a sentence that are not in `allowed` (a set of strings).
    ex10_unknown_numbers("NPS is 12 from 200 people", {"12"}) -> ["200"]
    """
    raise NotImplementedError
