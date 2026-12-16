"""Copy files onto the orphan `status` branch and push, for scheduled workflows.

The branch holds only probe history and scorecards, never code. Two workflows
write to it; each run fetches the branch first and retries the push after a
rebase, so they do not overwrite each other.

  python scripts/publish_status.py --message "Live evaluation" eval-live.json
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

BRANCH = "status"


def git(*args: str, cwd: Path, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=cwd, check=check, text=True, capture_output=True)


def checkout(repo: Path, work: Path) -> None:
    exists = git("ls-remote", "--exit-code", "--heads", "origin", BRANCH, cwd=repo, check=False).returncode == 0
    if exists:
        git("fetch", "--depth=50", "origin", BRANCH, cwd=repo)
        git("worktree", "add", "--force", str(work), "FETCH_HEAD", cwd=repo)
        git("checkout", "-B", BRANCH, cwd=work)
    else:
        git("worktree", "add", "--force", "--detach", str(work), cwd=repo)
        git("checkout", "--orphan", BRANCH, cwd=work)
        git("rm", "-rf", "--quiet", ".", cwd=work, check=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+", type=Path, help="Files to place at the branch root (name kept)")
    parser.add_argument("--message", required=True)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="status-")) / "tree"
    checkout(args.repo, work)
    for name in ("user.name", "user.email"):
        value = git("config", name, cwd=args.repo, check=False).stdout.strip()
        if not value:
            git(
                "config",
                name,
                "github-actions[bot]"
                if name == "user.name"
                else "41898282+github-actions[bot]@users.noreply.github.com",
                cwd=work,
            )
    for path in args.files:
        shutil.copyfile(path, work / path.name)
    git("add", *[p.name for p in args.files], cwd=work)
    if git("diff", "--cached", "--quiet", cwd=work, check=False).returncode == 0:
        print("No change.")
        return
    git("commit", "--quiet", "-m", args.message, cwd=work)
    for attempt in range(4):
        if git("push", "origin", f"HEAD:{BRANCH}", cwd=work, check=False).returncode == 0:
            print(f"Pushed to {BRANCH}.")
            return
        time.sleep(2**attempt)
        git("pull", "--rebase", "origin", BRANCH, cwd=work, check=False)
    raise SystemExit("Could not push the status branch.")


if __name__ == "__main__":
    main()
