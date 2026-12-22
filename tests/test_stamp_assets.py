import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("stamp_assets", ROOT / "scripts" / "stamp_assets.py")
assert spec and spec.loader
stamps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stamps)


def site(folder: Path) -> Path:
    (folder / "site-config.json").write_text(json.dumps({"version": "1.2.3"}))
    (folder / "index.html").write_text('<script type="module" src="./app.js?v=old"></script>')
    (folder / "app.js").write_text("import {a} from './a.js?v=1';\nfetch(`./${kind}-study.json?v=2`);\n")
    (folder / "a.js").write_text("export const a = 1;\n")
    (folder / "main.css").write_text("body {margin:0}\n")
    return folder


def test_one_stamp_covers_every_link_and_follows_the_code(tmp_path: Path):
    folder = site(tmp_path)
    assert len(stamps.update(folder, check=True)) == 2
    assert stamps.update(folder) == []
    first = stamps.stamp(folder)
    assert first.startswith("1.2.3-")
    assert stamps.update(folder, check=True) == []  # Writing the stamp does not change it.
    text = (folder / "index.html").read_text() + (folder / "app.js").read_text()
    assert text.count(f"?v={first}") == 3

    (folder / "a.js").write_text("export const a = 2;\n")
    assert stamps.stamp(folder) != first
    assert stamps.update(folder, check=True)


def test_an_unstamped_module_link_is_reported(tmp_path: Path):
    folder = site(tmp_path)
    (folder / "a.js").write_text("const m = await import('./b.js');\n")
    assert any(problem.startswith("a.js: no stamp") for problem in stamps.update(folder))


def test_a_frozen_module_keeps_its_bytes_and_is_linked_without_a_stamp(tmp_path: Path):
    folder = site(tmp_path)
    frozen = folder / "semantic-search.js"
    frozen.write_text("new URL('./semantic-search.js?v=0.3.0', import.meta.url);\n")
    before = frozen.read_bytes()
    assert stamps.update(folder) == [] and frozen.read_bytes() == before
    (folder / "a.js").write_text("import './semantic-search.js?v=0.3.0';\n")
    assert stamps.update(folder) == ["a.js: semantic-search.js is frozen, link it without a stamp"]


def test_committed_frontend_is_stamped():
    assert stamps.update(stamps.FRONTEND, check=True) == []
