"""The first screen says the same thing as the page title and the social card."""

from __future__ import annotations

import importlib.util
import json
import re

from conftest import ROOT

INDEX = (ROOT / "frontend" / "index.html").read_text()
spec = importlib.util.spec_from_file_location("build_front_page", ROOT / "scripts" / "build_front_page.py")
front = importlib.util.module_from_spec(spec)
spec.loader.exec_module(front)


def meta(name: str) -> str:
    return re.search(rf'<meta (?:property|name)="{name}" content="([^"]*)"', INDEX).group(1)


def test_title_card_and_heading_agree():
    title = re.search(r"<title>(.*?)</title>", INDEX).group(1)
    assert title == f"{front.TITLE} · DataPilot"
    assert meta("og:title") == meta("twitter:title") == title
    assert f'<h1 id="front-title">{front.TITLE}</h1>' in INDEX
    assert meta("description") == meta("og:description") == meta("twitter:description")
    site = json.loads((ROOT / "frontend" / "site-config.json").read_text())["live_url"]
    assert f'<link rel="canonical" href="{site}/" />' in INDEX


def test_result_matches_the_committed_sample():
    found = front.result()
    assert (found["promise_hits"], found["model_hits"], found["positives"]) == (6, 1, 11)
    assert found["p"] == 0.125
    description = meta("description")
    assert f"review {found['capacity']} of {found['sample_size']} orders" in description
    assert f"finds {found['promise_hits']} of the {found['positives']} late ones" in description
    assert f"The trained model finds {found['model_hits']}." in description


def test_exact_paired_test():
    assert front.paired_p(0, 0) == 1
    assert front.paired_p(3, 3) == 1
    assert front.paired_p(5, 0) == front.paired_p(0, 5) == 0.0625


def test_every_linked_file_exists():
    for path in re.findall(r"github\.com/JASHD12/datapilot/blob/main/([\w./-]+)", INDEX):
        assert (ROOT / path).is_file(), path
