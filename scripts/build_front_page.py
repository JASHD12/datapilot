"""Write the first screen into frontend/index.html, so it shows before any script runs.

The result comes from the committed 400-order sample, the role cards from frontend/roles.js and the
contact links from frontend/site-config.json. `--check` fails when the page and its sources differ.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from html import escape
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
INDEX = FRONTEND / "index.html"
START, END = "<!-- front page: scripts/build_front_page.py -->", "<!-- /front page -->"
CAPACITY = 40
TITLE = "Which orders should you review first?"
PAIR_SQL = """SELECT count(*) FILTER (WHERE promise_rank <= $k AND model_rank > $k) AS promise_only,
    count(*) FILTER (WHERE model_rank <= $k AND promise_rank > $k) AS model_only
    FROM queue_v1 WHERE late = 1"""


def paired_p(a: int, b: int) -> float:
    """Exact two-sided paired test on the late orders that only one of two lists found."""
    n = a + b
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(a, b) + 1)) / 2**n) if n else 1.0


def result() -> dict:
    from datapilot.analyst.tools import QUEUE_SQL, Study

    study = Study(FRONTEND)
    row = study.query(QUEUE_SQL, [CAPACITY] * 4)[0]
    pair = study.query(PAIR_SQL.replace("$k", str(CAPACITY)), [])[0]
    return {**row, "p": paired_p(pair["promise_only"], pair["model_only"])}


def roles() -> dict:
    """roles.js has no imports, so Node can print its data."""
    code = "import(process.argv[1]).then(m => console.log(JSON.stringify(m.pathsByRole)))"
    command = ["node", "-e", code, (FRONTEND / "roles.js").as_uri()]
    return json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)


def outside(url: str, text: str) -> str:
    return f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(text)}</a>'


def card(role: str, path: dict, repo: str) -> str:
    front = path["front"]
    demo = front["demo"]
    number, unit, report = front.get("check") or (path["finding"], path["unit"], path["report"])
    start = (
        f'<a class="button primary" href="{escape(demo["href"])}">{escape(demo["text"])}</a>'
        if "href" in demo
        else f'<button type="button" class="button primary" data-demo="{escape(demo["run"])}">{escape(demo["text"])}</button>'
    )
    read = "".join(f"<li>{outside(f'{repo}/blob/main/{file}', label)}</li>" for file, label in front["read"])
    ask = "".join(f"<li>{escape(question)}</li>" for question in front["ask"])
    question = front.get("question") or path["question"]
    return f"""<article class="role-card" id="role-{role}" aria-labelledby="role-{role}-title" tabindex="-1">
              <h2 id="role-{role}-title">{escape(path["title"])}: {escape(question[0].lower() + question[1:])}</h2>
              <div class="role-parts">
                <section><h3>Do</h3>{start}<p>{escape(demo["note"])}</p></section>
                <section><h3>Read</h3><ul>{read}</ul></section>
                <section><h3>Check</h3><p><strong>{escape(number)}</strong> {escape(unit)}</p>
                  <p>{outside(f"{repo}/blob/main/{report}", "Recorded result")}</p></section>
                <section><h3>Ask the author</h3><ul>{ask}</ul></section>
              </div>
            </article>"""


def markup() -> str:
    found, paths = result(), roles()
    config = json.loads((FRONTEND / "site-config.json").read_text(encoding="utf-8"))
    repo = config["github_url"]
    links = "\n            ".join(
        f'<a href="#analyst?role={role}" data-role="{role}" aria-expanded="false" aria-controls="role-{role}">'
        f"<strong>{escape(path['front']['name'])}</strong> <span>{escape(path['front']['action'])}</span></a>"
        for role, path in paths.items()
    )
    cards = "\n            ".join(card(role, path, repo) for role, path in paths.items())
    people = "".join(outside(url, name) for name, url in config.get("contact", {}).items() if url)
    seeking = config.get("roles_sought")
    return f"""{START}
        <section id="front" class="dp-analyst front" aria-labelledby="front-title">
          <div class="front-result">
            <h1 id="front-title">{TITLE}</h1>
            <p class="front-finding">With time to review {found["capacity"]} of {found["sample_size"]} orders, sorting by the
              shortest delivery promise finds <strong>{found["promise_hits"]} of the {found["positives"]} late ones</strong>.
              The trained model finds <strong>{found["model_hits"]}</strong>.</p>
            <p>With {found["positives"]} late orders, this sample cannot settle which list is better (exact paired test,
              p = {found["p"]:.3f}).</p>
          </div>
          <nav class="role-links" aria-label="Choose your field">
            {links}
          </nav>
          <div class="role-cards">
            {cards}
          </div>
          <p class="front-links"><button type="button" class="dp-link dp-tour-start">Take the 2-minute tour</button>
            <a href="#project?view=ai">What I built and why</a>
            {outside(repo, "Source code")}</p>
          <p class="front-contact">Jashdeep Singh{" · " + escape(seeking) if seeking else ""} {people}</p>
          <noscript><p>The demos on this page need JavaScript. The code, tests and recorded results do not.</p></noscript>
        </section>
        {END}"""


def page(text: str) -> str:
    pattern = re.compile(re.escape(START) + ".*?" + re.escape(END), re.S)
    if len(pattern.findall(text)) != 1:
        raise ValueError("index.html needs one marked place for the first screen.")
    return pattern.sub(lambda _: markup(), text)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    text = INDEX.read_text(encoding="utf-8")
    built = page(text)
    if check and built != text:
        sys.exit("The first screen is outdated. Run python scripts/build_front_page.py")
    if not check:
        INDEX.write_text(built, encoding="utf-8")
    print("First screen matches its sources." if check else f"Wrote {INDEX.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
