"""The Pattern Primer playbook's shape, and its index built from the plays (a helper for the tests).

The playbook is `src/aididit/pack/shared/disciplines/pattern-primer/`: one file per play under `plays/` and an
`INDEX.md` that is built from the plays' front matter. Nothing at run time reads this module; the tests use it
to check every play and to check that `INDEX.md` is exactly what the plays say. To rewrite the index after
editing a play, run `python -m tests.pack.primer_index` from the repository root.
"""

from __future__ import annotations

import re
from pathlib import Path

from aididit._pack import PACK_DIR

PLAYBOOK = PACK_DIR / "shared" / "disciplines" / "pattern-primer"
SECTIONS = ["The idea", "Risk", "Guard", "Signals", "Proof", "Fallback", "Skip it when", "In practice"]
FAMILIES = (
    "shape-the-work",
    "run-the-work",
    "prove-the-work",
    "keep-context-clean",
    "get-unstuck",
    "agent-systems",
)
SIGNALS = {
    "unknowns": "Key facts, causes or requirements are not known yet",
    "irreversible": "A step cannot easily be undone: data, merges, money, public posts",
    "many-items": "Many similar pieces of work share one pattern",
    "many-steps": "A long sequence where later steps depend on earlier ones",
    "outside-facts": "The answer depends on facts from outside sources",
    "delegating": "Work is handed to an agent, subagent or person",
    "options": "Several viable paths with conflicting criteria",
    "quality-bar": '"Done" needs evidence, not a feeling',
    "long-running": "The work spans sessions, hand-offs or days",
    "broken": "Something fails or behaves oddly and the cause is unclear",
    "mixed-inputs": "Inputs vary enough that one path will not fit all",
    "cost": "Tokens, time or money are a real constraint",
    "agent-design": "The task is designing an agent system itself (gates the agent plays)",
}
STATIONS = ["ideate", "draft", "iterate", "deliver", "investigate", "tidy"]


def read(path: Path) -> str:
    """UTF-8 with LF line ends, so a Windows checkout reads the same as Linux."""
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


def plays_dir(root: Path = PLAYBOOK) -> Path:
    return root / "plays"


def play_files(root: Path = PLAYBOOK) -> list[Path]:
    return sorted(plays_dir(root).glob("*.md"))


def front_matter(path: Path) -> dict:
    match = re.match(r"^---\n(.*?)\n---\n", read(path), re.S)
    meta: dict = {}
    for line in match.group(1).splitlines() if match else []:
        key, _, value = line.partition(": ")
        meta[key] = (
            [x.strip() for x in value.strip("[]").split(",") if x.strip()] if value.startswith("[") else value
        )
    return meta


def sections(path: Path) -> list[str]:
    return re.findall(r"^## (.+)$", read(path), re.M)


def section_bullets(path: Path, title: str) -> list[str]:
    body = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", read(path), re.M | re.S).group(1)
    return [line[2:].strip() for line in body.splitlines() if line.startswith("- ")]


def build_index(root: Path = PLAYBOOK) -> str:
    plays = {path.stem: front_matter(path) for path in play_files(root)}
    lines = [
        "# Dispatch map",
        "",
        "Built from the plays' front matter and checked by a test. Do not edit by hand: after editing a",
        "play, run `python -m tests.pack.primer_index` from the repository root.",
        "",
        "## Signals",
        "",
        "| Signal | Fires when |",
        "| --- | --- |",
    ]
    lines += [f"| `{name}` | {fires} |" for name, fires in SIGNALS.items()]
    lines += ["", "## Signal to plays", ""]
    for name in SIGNALS:
        hits = [play for play, meta in plays.items() if name in meta["signals"]]
        lines.append(f"- **{name}:** {', '.join(hits) if hits else '(none)'}")
    lines += ["", "## Station to plays (+1 when the station is given)", ""]
    for station in STATIONS:
        hits = [play for play, meta in plays.items() if station in meta["stations"]]
        lines.append(f"- **{station}:** {', '.join(hits) if hits else '(none)'}")
    lines += ["", "## Plays", "", "| Play | Family | Signals | Stations |", "| --- | --- | --- | --- |"]
    for play, meta in plays.items():
        stations = ", ".join(meta["stations"]) or "-"
        lines.append(f"| {play} | {meta['family']} | {', '.join(meta['signals'])} | {stations} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    (PLAYBOOK / "INDEX.md").write_text(build_index(), encoding="utf-8", newline="\n")
