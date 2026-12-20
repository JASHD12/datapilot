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


def test_deployed_frontend_requires_matching_bytes_version_and_origin():
    import hashlib
    import importlib.util
    import json

    import pytest

    spec = importlib.util.spec_from_file_location("check_frontend_release", ROOT / "scripts/check_frontend_release.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    api, site = "https://api.example", "https://site.example"
    files = {f.name: f.read_bytes() for f in (ROOT / "frontend").iterdir() if f.is_file()}
    manifest = {
        "target": "web",
        "version": "test",
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()},
    }
    files["site-config.json"] = json.dumps({"analyst_api_url": api, "version": "test"}).encode()
    files["version"] = b'{"version":"test"}'

    def verify():
        module.check(manifest, site, api, lambda url: files[url.rsplit("/", 1)[1]])

    verify()
    files["app.js"] += b"// stale"
    with pytest.raises(ValueError, match="app.js"):
        verify()
    files["app.js"] = files["app.js"][:-8]
    with pytest.raises(ValueError, match="origin"):
        module.check(manifest, site, "https://other.example", lambda url: files[url.rsplit("/", 1)[1]])
    files["version"] = b'{"version":"older"}'
    with pytest.raises(ValueError, match="versions"):
        verify()
