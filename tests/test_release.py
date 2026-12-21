"""Containment, reproducibility, rollback and health checks without a live deployment."""

from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from datapilot.serving.settings import verify_release
from test_security import csp_sources

ROOT = Path(__file__).resolve().parents[1]


def script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release = script("package_release")
smoke = script("smoke_release")


@pytest.fixture
def staged_inputs(tmp_path):
    """Make a controlled copy, including files that are forbidden in both targets."""
    root = tmp_path / "input"
    for filename in sorted(
        release._paths("space")
        | {"space/README.md", "scripts/build_generation_worker.mjs", "cloudflare/generation-worker.js"}
    ):
        dst = root / filename
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / filename, dst)
    for name in (
        ".env",
        "data/raw/orders.csv",
        "artifacts/private.gguf",
        "frontend/leaked.json",
        "src/datapilot/analyst/local_notes.py",
        "frontend/visitor.csv",
        ".datapilot/requests.db",
    ):
        dst = root / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("KEEP_LOCAL")
    return root


def test_space_is_reproducible_across_build_and_rollback(staged_inputs, tmp_path):
    first = tmp_path / "first"
    manifest = release.package(staged_inputs, first, "space")
    assert manifest["release_id"] == verify_release(first / release.MANIFEST)
    assert manifest["target"] == "space" and manifest["version"] == "0.10.0"
    assert (first / "README.md").read_text().startswith("---\ntitle: DataPilot")
    assert all(b"KEEP_LOCAL" not in (first / name).read_bytes() for name in manifest["files"])
    assert "src/datapilot/api.py" not in manifest["files"]
    assert "src/datapilot/analyst/api.py" in manifest["files"]
    assert "analyst-retrieval.json" in manifest["index_inputs"]
    assert release.package(first, tmp_path / "image", "space") == manifest
    # Change an implementation, then rebuild the frozen old inputs as a new release.
    path = staged_inputs / "src/datapilot/analyst/planner.py"
    previous = path.read_bytes()
    path.write_bytes(previous + b"\n")
    second = release.package(staged_inputs, tmp_path / "second", "space")
    assert second["release_id"] != manifest["release_id"]
    path.write_bytes(previous)
    assert release.package(staged_inputs, tmp_path / "rollback", "space") == manifest
    index_file = first / "frontend/analyst-retrieval.json"
    index_file.write_text(index_file.read_text() + "\n")
    with pytest.raises(ValueError, match="digest mismatch"):
        verify_release(first / release.MANIFEST)
    with pytest.raises(ValueError, match="manifest mismatch"):
        release.verify(first, "space")
    with pytest.raises(ValueError, match="Docker build inputs"):
        release.package(first, tmp_path / "tampered", "space")


def test_docker_context_tracks_explicit_release_inputs():
    rules = (ROOT / ".dockerignore").read_text().splitlines()
    assert rules[0] == "**"
    assert set(rules[1:]) == {"!" + f for f in release._paths("space") | {"space/README.md", release.MANIFEST}}


def test_package_rejects_symlink_and_stale_directory(staged_inputs, tmp_path):
    target = tmp_path / "staging"
    target.mkdir()
    (target / ".env").write_text("private")
    with pytest.raises(ValueError, match="empty"):
        release.package(staged_inputs, target, "space")
    source = staged_inputs / "frontend/olist-snapshot.json"
    source.unlink()
    source.symlink_to(staged_inputs / ".env")
    with pytest.raises(ValueError, match="symlink"):
        release.package(staged_inputs, tmp_path / "untrusted", "space")


@pytest.mark.skipif(not shutil.which("node"), reason="Pages builds require Node")
def test_pages_release_external_origin_and_static_fallback(staged_inputs, tmp_path):
    for suffix, origin in [("live", "https://example.hf.space/"), ("static", "")]:
        folder = tmp_path / suffix
        release.package(staged_inputs, folder, "web", origin)
        config = json.loads((folder / "site-config.json").read_text())
        assert config["analyst_api_url"] == origin.rstrip("/")
        assert (folder / "_worker.js").is_file() and (folder / "_routes.json").is_file()
        headers = (folder / "_headers").read_text()
        assert "default-src 'self'" in headers and "X-Content-Type-Options: nosniff" in headers
        policy = next(line.split(":", 1)[1] for line in headers.splitlines() if "Content-Security-Policy:" in line)
        assert csp_sources(policy, "connect-src").count("https://example.hf.space") == int(bool(origin))
        assert "fonts.googleapis.com" not in (folder / "styles.css").read_text()
        assert not (folder / "leaked.json").exists()
        assert release.verify(folder, "web")["version"] == config["version"]
        (folder / "stale.json").write_text("{}")
        with pytest.raises(ValueError, match="unexpected"):
            release.verify(folder, "web")


@pytest.mark.parametrize(
    "url",
    [
        "http://api.example",
        "https://host.example/path",
        "https://user:token@host.example",
        "https://host.example?key=abc",
        "https://host.example#token",
        "https://host.example:8080",
    ],
)
def test_pages_rejects_credentials_and_non_origins(url):
    with pytest.raises(ValueError, match="HTTPS"):
        release.api_origin(url)


def test_publisher_commits_to_pinned_parent_and_rejects_unmanaged_files(staged_inputs, tmp_path, monkeypatch):
    folder = tmp_path / "staging"
    release.package(staged_inputs, folder, "space")
    files = [".gitattributes", "README.md"]
    commits = []
    remote_manifest = tmp_path / "previous.json"
    api = SimpleNamespace(
        space_info=lambda repo: SimpleNamespace(sha="previous", private=False, sdk="docker"),
        list_repo_files=lambda repo, **kwargs: files,
        create_commit=lambda repo, changes, **kwargs: commits.append((changes, kwargs)) or SimpleNamespace(oid="new"),
    )
    monkeypatch.setitem(
        sys.modules,
        "huggingface_hub",
        SimpleNamespace(
            HfApi=lambda token: api,
            CommitOperationAdd=SimpleNamespace,
            CommitOperationDelete=SimpleNamespace,
            hf_hub_download=lambda *args, **kwargs: str(remote_manifest),
        ),
    )
    monkeypatch.setenv("HF_TOKEN", "test-token")
    assert release.publish_space(folder, "example/space") == "new"
    assert commits[0][1]["parent_commit"] == "previous"
    assert {op.path_in_repo for op in commits[0][0]} == release._paths("space") | {release.MANIFEST}
    for filename in ["personal.md", "src/datapilot/analyst/api.py"]:
        files.append(filename)
        with pytest.raises(ValueError, match="Unmanaged"):
            release.publish_space(folder, "example/space")
        files.pop()
    assert len(commits) == 1
    # Rollback removes obsolete managed files only, and refuses an altered manifest.
    previous = release.verify(folder, "space")
    del previous["release_id"]
    previous["files"]["frontend/obsolete.json"] = "0" * 64
    files[:] = [".gitattributes", release.MANIFEST, *previous["files"]]
    previous["release_id"] = release._digest(release._json(previous))
    remote_manifest.write_bytes(release._json(previous))
    assert release.publish_space(folder, "example/space") == "new"
    deleted = [op.path_in_repo for op in commits[-1][0] if not hasattr(op, "path_or_fileobj")]
    assert deleted == ["frontend/obsolete.json"]
    previous["files"]["personal.md"] = "0" * 64
    remote_manifest.write_bytes(release._json(previous))
    with pytest.raises(ValueError, match="prior Space manifest"):
        release.publish_space(folder, "example/space")
    assert len(commits) == 2


def test_smoke_rejects_old_release_and_false_acceptance():
    manifest = {"release_id": "expected", "version": "0.6.0", "planner": "rules-v1", "retrieval": "rerank"}
    ready = {
        "release_id": "old",
        "ready": True,
        "analyst_ready": True,
        "synthetic": False,
        "bundle_version": "olist-abc",
    }
    replies = {
        "/ready": ready,
        "/v1/analyst/version": {"version": "0.6.0", "model_version": "rules-v1", "retrieval": "rerank"},
        "/v1/models": {"bundle_version": "olist-abc", "synthetic": False},
        "/v1/predict/late-delivery": {
            "model": {"bundle_version": "olist-abc"},
            "late_probability": 0.44949980603152817,
        },
        "/v1/evaluations/latest": {"results": [{"name": "test"}]},
    }
    refusal = "answered"

    def fetch(path, body=None):
        if path == "/v1/analyst/ask":
            if "refund" in body["question"]:
                return {"status": refusal}
            if "redistribution" in body["question"]:
                return {
                    "status": "answered",
                    "citations": [{"id": "source"}],
                    "tools": [{"name": "search_evidence", "arguments": {"method": "rerank"}}],
                }
            return {
                "status": "answered",
                "citations": [{"id": "queue-v1"}],
                "facts": [
                    {"label": k, "value": v} for k, v in (("Reviewed", 40), ("Logistic", 1), ("Shortest promise", 6))
                ],
            }
        return replies[path]

    with pytest.raises(ValueError, match="not ready"):
        smoke.check_release(fetch, manifest)
    ready["release_id"] = "expected"
    with pytest.raises(ValueError, match="refused"):
        smoke.check_release(fetch, manifest)
    refusal = "refused"
    assert smoke.check_release(fetch, manifest)["smoke"] == "passed"
    # A route whose switch is off must be gone.
    replies["/v1/analyst/version"] |= {"sql_sandbox": False, "mcp": False}

    def without(path, body=None):
        if path in ("/v1/analyst/sql", "/mcp"):
            raise HTTPError(path, 404, "Not Found", None, None)
        return fetch(path, body)

    assert smoke.check_release(without, manifest)["smoke"] == "passed"
    replies["/mcp"] = replies["/v1/analyst/sql"] = {}
    with pytest.raises(ValueError, match="switch is off"):
        smoke.check_release(fetch, manifest)


def test_manifest_planner_is_the_rules_constant():
    from datapilot.analyst.planner import RULES_VERSION

    assert release._rules_version() == RULES_VERSION
    assert "src/datapilot/agent/sql_guard.py" in release.PYTHON_FILES
