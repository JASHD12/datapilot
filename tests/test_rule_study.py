"""The side-by-side comparison and the texts that quote it come from the two committed reports."""

import json
import subprocess
import sys

from conftest import ROOT


def test_site_file_and_quoted_numbers_match_the_reports():
    subprocess.run([sys.executable, ROOT / "scripts" / "build_rule_study.py", "--check"], check=True)
    study = json.loads((ROOT / "frontend" / "rule-study.json").read_text())
    lade = study["datasets"]["lade"]
    assert lade["verdict"] == "the simple rule does not hold"
    readme = (ROOT / "README.md").read_text()
    benchmarks = (ROOT / "docs" / "BENCHMARKS.md").read_text()
    quoted = {row["name"]: row for row in study["rows"]}
    for name in ("Simple rule: deadline first", "Gradient boosting, all inputs", "Gradient boosting, no history"):
        assert f"{quoted[name]['lade']:,}" in readme and f"{quoted[name]['lade']:,}" in benchmarks
        assert f"{quoted[name]['olist']}" in readme
    for number in (lade["late"], round(lade["random_expected"])):
        assert f"{number:,}" in readme and f"{number:,}" in benchmarks
    low, high = quoted["Gradient boosting, all inputs"]["lade_difference"]["interval_95"]
    assert f"({low:.1f} to {high:.1f})" in benchmarks


def test_the_report_holds_no_rows_ids_or_coordinates():
    text = (ROOT / "training" / "reports" / "pickup-lade-v1.json").read_text()
    for word in ("courier_id", "order_id", "job_id", "aoi_id", "region_id", '"lat"', '"lng"', "gps"):
        assert word not in text
