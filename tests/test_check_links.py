"""The offline Markdown link check behind `make check`."""

import importlib.util
import subprocess

from conftest import ROOT

spec = importlib.util.spec_from_file_location("check_links", ROOT / "scripts" / "check_links.py")
assert spec and spec.loader
links = importlib.util.module_from_spec(spec)
spec.loader.exec_module(links)


def _repo(tmp_path, text: str):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("# Guide\n")
    (tmp_path / "README.md").write_text(text)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    return [issue for path in links.markdown_files(tmp_path) for issue in links.problems(path, tmp_path)]


def test_resolved_links_pass(tmp_path):
    text = "[guide](docs/guide.md#guide) · [site](https://example.org/?tour=1) · [top](#top)\n"
    assert _repo(tmp_path, text) == []


def test_unresolved_placeholder_fails(tmp_path):
    issues = _repo(tmp_path, "A [tour]({S}/?tour=1) and [status](%7BS%7D/#status).\n")
    assert len(issues) == 2 and all("placeholder" in issue for issue in issues)


def test_missing_relative_file_fails_but_code_blocks_are_ignored(tmp_path):
    text = "[gone](docs/missing.md)\n\n```md\n[example](not/checked.md)\n```\n"
    issues = _repo(tmp_path, text)
    assert issues == ["README.md:1: link to missing file docs/missing.md"]


def test_repository_links_resolve():
    assert [issue for path in links.markdown_files(ROOT) for issue in links.problems(path, ROOT)] == []
