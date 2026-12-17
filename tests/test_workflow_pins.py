"""Every outside action in the workflows is pinned to a full commit id (task F12 in docs/TASKS.md).

A tag can be moved or deleted by whoever controls the action's repository; a commit id
cannot. The comment after the id names the release it was taken from, which Dependabot
updates together with the id.
"""

import re

from conftest import ROOT

WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)(.*)$")
PINNED = re.compile(r"[\w.-]+/[\w.-]+(?:/[\w./-]+)?@[0-9a-f]{40}")
RELEASE = re.compile(r"\s+#\s+v\d+\.\d+\.\d+\s*$")


def uses_lines():
    for path in WORKFLOWS:
        for number, line in enumerate(path.read_text().splitlines(), 1):
            if match := USES.match(line):
                yield f"{path.name}:{number}", match.group(1), match.group(2)


def test_there_are_workflows_with_actions():
    assert len(WORKFLOWS) >= 7
    assert sum(1 for _ in uses_lines()) > 30


def test_every_action_is_a_local_path_or_a_full_commit_id():
    bad = [f"{where} {ref}" for where, ref, _ in uses_lines() if not (ref.startswith("./") or PINNED.fullmatch(ref))]
    assert not bad, "Pin these to a 40-character commit id: " + ", ".join(bad)


def test_every_pin_names_its_release():
    bad = [
        f"{where} {ref}"
        for where, ref, rest in uses_lines()
        if not ref.startswith("./") and not RELEASE.fullmatch(rest)
    ]
    assert not bad, "Add the release after the commit id, as '# vX.Y.Z': " + ", ".join(bad)


def test_the_check_rejects_tags_and_short_ids():
    for ref in ("actions/checkout@v7", "actions/checkout@3d3c42e", "actions/checkout@main", "docker://alpine:3"):
        assert not PINNED.fullmatch(ref)
    assert PINNED.fullmatch("github/codeql-action/init@" + "a" * 40)
