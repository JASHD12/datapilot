"""Build and verify deterministic public release directories. Never package a workspace recursively."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "release-manifest.json"
# Each public asset is intentional. A stray JSON, CSV, uploaded document or debug script must stay local.
WEB_FILES = frozenset(
    """
    DATA_LICENSE.txt FONT_LICENSE.txt index.html delivery-route.svg og-image.png styles.css analyst.css
    font-dm-sans.woff2 font-plus-jakarta-sans.woff2 font-ibm-plex-mono-400.woff2
    font-ibm-plex-mono-500.woff2 font-ibm-plex-mono-600.woff2 site-config.json demo-snapshot.json
    olist-snapshot.json olist-training-sample.json generation-study.json retrieval-study.json
    review-study.json analyst-evaluation.json analyst-replays.json analyst-retrieval.json analyst-marts.json
    delivery-capacity.json monitoring-replay.json rule-study.json
    analyst-promotion.json analyst-hybrid.json analyst-wake.json analyst-suggestions.json evidence-ledger.json demo-records.json planner-errors.json
    analyst-answer.js analyst-examples.js analyst-ui.js analyst.js api-client.js app.js browser-training.js
    boot.js charts.js demo-break.js demo-connect.js demo-model.js demo-parts.js demo-planner.js demo-search.js demo-tables.js demos.js evidence-report.js finder.js front.js generation-core.js generation-live.js generation.js
    ledger.js live.js queue-chart.js
    page-data.js page-evaluations.js page-evidence.js page-models.js page-project.js page-studies.js
    planner-comparison.js queue-panel.js review-queue.js roles.js rule-study.js sample-training.js scorer.js
    semantic-search.js state.js snippets.js sql-examples.js status-proof.js status.js study-exports.js study-generation.js study-parts.js
    study-retrieval.js tour.js ui.js views.js workspace.js
""".split()
)
SPACE_FILES = frozenset(
    """
    .dockerignore Dockerfile LICENSE README.md pyproject.toml requirements.lock requirements-semantic.lock
    scripts/package_release.py scripts/benchmark_analyst_retrieval.py
""".split()
)
INDEX_FILES = (
    "retrieval-study.json",
    "analyst-retrieval.json",
    "review-study.json",
    "olist-snapshot.json",
    "olist-training-sample.json",
)


def api_origin(url: str) -> str:
    """Only make an explicit public HTTPS origin available to JavaScript."""
    if not url:
        return ""
    parsed = urlsplit(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.hostname != parsed.netloc
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or not all(c in "abcdefghijklmnopqrstuvwxyz0123456789.-" for c in parsed.hostname)
        or any(not part or part.startswith("-") or part.endswith("-") for part in parsed.hostname.split("."))
    ):
        raise ValueError("ANALYST_API_URL must be a public HTTPS origin without credentials, path or query.")
    return "https://" + parsed.hostname


def _rules_version() -> str:
    """The recorded rule planner version, read without importing the package (no dependencies here)."""
    match = re.search(r'^RULES_VERSION = "([^"]+)"$', (ROOT / "src/datapilot/analyst/planner.py").read_text(), re.M)
    if not match:
        raise ValueError("RULES_VERSION not found.")
    return match.group(1)


def pages_headers(api_origin: str) -> str:
    """Cloudflare Pages header rules with the same policy the Space sends."""
    spec = importlib.util.spec_from_file_location("_security", ROOT / "src/datapilot/serving/security.py")
    if spec is None or spec.loader is None:
        raise ValueError("Missing security policy module.")
    security = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(security)
    lines = ["/*", f"  Content-Security-Policy: {security.content_security_policy([api_origin] if api_origin else [])}"]
    lines += [f"  {name}: {value}" for name, value in security.SECURITY_HEADERS.items()]
    lines += ["/*.woff2", "  Cache-Control: public, max-age=31536000, immutable"]
    return "\n".join(lines) + "\n"


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _json(obj: object) -> bytes:
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False, ensure_ascii=False) + "\n").encode()


def _source(root: Path, name: str) -> Path:
    path = root / name
    if not path.is_file() or path.resolve() != root.resolve() / name:
        raise ValueError(f"Missing file or symlink in public release: {name}")
    return path


# Shipping Python is as explicit as shipping data. No local workbench and no datasets.
# The SQL sandbox reads only tables built from the JSON that ships with the site (docs/adr/0005).
MODULES = {
    "": "__init__ data ml olist public_demo retrieval_study store",
    "agent/": "__init__ executor sql_guard",
    "analyst/": "__init__ api engine feedback llm marts mcp_server observability planner prompts responses retrieval router sandbox suggestions tools",
    "serving/": "__init__ app body_limit bundle models monitoring security settings",
}
PYTHON_FILES = {f"src/datapilot/{folder}{name}.py" for folder, names in MODULES.items() for name in names.split()}


def _paths(target: str) -> set[str]:
    if target == "web":
        return set(WEB_FILES) | {"_worker.js", "_routes.json", "_headers"}
    if target != "space":
        raise ValueError("Unknown release target.")
    return {f"frontend/{file}" for file in WEB_FILES} | SPACE_FILES | PYTHON_FILES


def _manifest(root: Path, target: str) -> dict:
    paths = _paths(target)
    files = {path: _digest(_source(root, path).read_bytes()) for path in sorted(paths)}
    prefix = "frontend/" if target == "space" else ""
    version = json.loads((root / prefix / "site-config.json").read_text())["version"]
    if target == "space" and tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"] != version:
        raise ValueError("API and site-config versions disagree.")
    study = json.loads((root / prefix / "analyst-retrieval.json").read_text())
    if not {"selected", "corpus_sha256", "encoder_revision", "reranker_revision"}.issubset(study):
        raise ValueError("Invalid retrieval study metadata.")
    body = {
        "schema": 1,
        "planner": _rules_version(),
        "retrieval": study["selected"],
        "corpus_sha256": study["corpus_sha256"],
        "encoder_revision": study["encoder_revision"],
        "reranker_revision": study["reranker_revision"],
        "target": target,
        "version": version,
        "files": files,
        "index_inputs": {name: files[prefix + name] for name in INDEX_FILES},
    }
    return {**body, "release_id": _digest(_json(body))}


def verify(root: Path, target: str) -> dict:
    """Verify both file membership and hashes before a release leaves the runner."""
    expected = json.loads(_source(root, MANIFEST).read_text())
    actual = _manifest(root, target)
    found = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() or p.is_symlink()}
    if expected != actual or found != set(actual["files"]) | {MANIFEST}:
        raise ValueError("Release manifest mismatch or unexpected file in staging.")
    return actual


def package(root: Path, out: Path, target: str, api_url: str = "") -> dict:
    if out.is_symlink() or (out.exists() and any(out.iterdir())):
        raise ValueError("Select an empty release directory.")
    origin = api_origin(api_url)
    out.mkdir(parents=True, exist_ok=True)
    for path in sorted(_paths(target)):
        if target == "web" and path in ("_worker.js", "_routes.json", "_headers"):
            continue
        source = f"frontend/{path}" if target == "web" else path
        if target == "space" and path == "README.md" and not (root / MANIFEST).exists():
            source = "space/README.md"
        dest = out / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(_source(root, source), dest)
    if target == "web":
        config = out / "site-config.json"
        data = json.loads(config.read_text())
        data["analyst_api_url"] = origin
        config.write_bytes(_json(data))
        (out / "_headers").write_text(pages_headers(origin))
        subprocess.run(["node", str(_source(root, "scripts/build_generation_worker.mjs")), str(out)], check=True)
    manifest = _manifest(out, target)
    if target == "space" and (root / MANIFEST).exists():
        # A Space packages an already staged release at image build time.
        if json.loads(_source(root, MANIFEST).read_text()) != manifest:
            raise ValueError("Docker build inputs differ from the staged Space release.")
    (out / MANIFEST).write_bytes(_json(manifest))
    return verify(out, target)


def publish_space(root: Path, repo: str) -> str:
    """One parent-checked commit. Only prune files from the previous managed release."""
    from huggingface_hub import CommitOperationAdd, CommitOperationDelete, HfApi, hf_hub_download

    release = verify(root, "space")
    api = HfApi(token=os.environ["HF_TOKEN"])
    space = api.space_info(repo)
    if space.private is not False or space.sdk != "docker":
        raise ValueError("Use a dedicated public Docker Space.")
    parent = space.sha
    if not parent:
        raise ValueError("The target must be an existing initialized Space.")
    existing = set(api.list_repo_files(repo, repo_type="space", revision=parent))
    managed = set()
    if MANIFEST in existing:
        path = hf_hub_download(repo, MANIFEST, revision=parent, repo_type="space", token=os.environ["HF_TOKEN"])
        previous = json.loads(Path(path).read_text())
        previous_id = previous.pop("release_id")
        if _digest(_json(previous)) != previous_id or previous.get("target") != "space":
            raise ValueError("The prior Space manifest is invalid.")
        managed = set(previous["files"])
    selected = set(release["files"]) | {MANIFEST}
    # The first publication can replace a blank Docker template, never a pre-existing app.
    initial = {"README.md", "Dockerfile"} if MANIFEST not in existing else {MANIFEST}
    if existing - initial - managed - {".gitattributes"}:
        raise ValueError("Unmanaged files found. Use a dedicated Space or reconcile it before deployment.")
    changes = [CommitOperationDelete(path_in_repo=name) for name in sorted((managed & existing) - selected)]
    changes.extend(CommitOperationAdd(path_in_repo=name, path_or_fileobj=str(root / name)) for name in sorted(selected))
    response = api.create_commit(
        repo,
        changes,
        repo_type="space",
        parent_commit=parent,
        commit_message="DataPilot release " + release["release_id"],
    )
    return response.oid


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=["web", "space"])
    parser.add_argument(
        "--out", type=Path, required=True, help="Empty staging directory, or existing package to verify"
    )
    parser.add_argument("--api-url", default="", help="Public HTTPS API origin for the web build")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--verify", action="store_true")
    action.add_argument("--publish-space", metavar="OWNER/SPACE", help="Publish a verified, previously staged Space")
    args = parser.parse_args()
    if args.publish_space:
        if args.target != "space":
            parser.error("--publish-space requires the space target")
        print(json.dumps({"space_commit": publish_space(args.out, args.publish_space)}))
        return
    release = verify(args.out, args.target) if args.verify else package(ROOT, args.out, args.target, args.api_url)
    print(json.dumps({key: release[key] for key in ("target", "release_id", "version")}))


if __name__ == "__main__":
    main()
