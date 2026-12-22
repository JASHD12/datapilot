"""Check deployed UI bytes and the live analyst version against a staged release."""

import argparse
import hashlib
import json
import time
from pathlib import Path
from urllib.request import Request, urlopen


def check(manifest: dict, site: str, api: str, read) -> None:
    prefix = "frontend/" if manifest["target"] == "space" else ""
    files = manifest["files"]
    code = sorted(name.removeprefix(prefix) for name in files if name.endswith((".js", ".css")))
    for name in ["index.html", *(name for name in code if "/" not in name and not name.startswith("_"))]:
        digest = hashlib.sha256(read(f"{site}/{name}")).hexdigest()
        if digest != files[prefix + name]:
            raise ValueError(f"{name} differs from the staged frontend")
    config = json.loads(read(f"{site}/site-config.json"))
    version = json.loads(read(f"{api}/v1/analyst/version"))
    if config["version"] != manifest["version"] or version["version"] != manifest["version"]:
        raise ValueError("Site and analyst versions differ")
    if site != api and config["analyst_api_url"] != api:
        raise ValueError("Unexpected analyst origin")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", required=True)
    parser.add_argument("--api")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--wait", type=float, default=0)
    args = parser.parse_args()
    site, api = args.site.rstrip("/"), (args.api or args.site).rstrip("/")
    manifest = json.loads(args.manifest.read_text())

    def read(url):
        request = Request(url, headers={"User-Agent": "datapilot-deploy-verify", "Cache-Control": "no-cache"})
        with urlopen(request, timeout=30) as response:
            return response.read()

    deadline = time.monotonic() + args.wait
    while True:
        try:
            check(manifest, site, api, read)
            break
        except (ValueError, KeyError, OSError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(10)
    print(f"Frontend assets and API v{manifest['version']} verified on {site}")


if __name__ == "__main__":
    main()
