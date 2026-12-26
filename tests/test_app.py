"""Runs the real Streamlit page, without a browser."""
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import stress_files as sf  # noqa: E402


def run(path=None):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90)
    at.run()
    if path:
        at.file_uploader[0].upload(path.name, path.read_bytes(),
                                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet").run()
    return at


def test_sample_page_and_question():
    at = run()
    assert not at.exception and any("Key findings" in m.value for m in at.markdown)
    assert not any(m.value.strip("` ") == "None" for m in at.markdown)   # a stray value printed on the page
    at.text_input[0].set_value("What is the NPS by zone?").run()
    assert not at.exception and any("highest for" in m.value for m in at.markdown)


@pytest.mark.parametrize("name", [n for n in sf.ALL if n != "fifty_thousand"])
def test_page_opens_every_stress_file(tmp_path, name):
    at = run(sf.write(name, tmp_path))
    assert not at.exception, at.exception[0].message


def test_bad_file_shows_a_message(tmp_path):
    p = tmp_path / "bad.xlsx"
    p.write_bytes(b"nope")
    at = run(p)
    assert not at.exception and "valid .xlsx" in at.error[0].value
