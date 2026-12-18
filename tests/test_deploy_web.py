"""The Pages deploy check must reach pages.dev, which refuses Python's default User-Agent."""

from __future__ import annotations

import re

from conftest import ROOT

WORKFLOW = (ROOT / ".github" / "workflows" / "deploy-web.yml").read_text()


def test_verify_step_sends_its_own_user_agent():
    block = WORKFLOW.split("name: Verify the production manifest and analyst origin", 1)[1].split("upload-artifact", 1)[0]
    for request in re.findall(r"urllib\.request\.Request\([^)]*\)", block):
        assert "headers=" in request
    assert re.search(r'"User-Agent":\s*"datapilot-[\w-]+"', block)
