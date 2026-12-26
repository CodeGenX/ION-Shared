"""Made-up help pages for the tests. Everything here is invented: a small bakery's order desk."""

import json
from pathlib import Path

import pytest

from shared_help_kit import kinds

FRONT = {
    "insight-guide": {
        "title": "Open orders",
        "summary": "How many orders are waiting to be baked right now",
        "kind": "insight-guide",
        "audience": "shop managers, bakers",
        "status": "draft",
        "updated": "2030-01-31",
        "appears_in": "morning summary",
        "since": "release 4",
    },
    "key-idea": {
        "title": "Working hours",
        "summary": "The hours the shop counts when it measures a wait",
        "kind": "key-idea",
        "audience": "shop managers",
        "status": "active",
        "updated": "2030-01-31",
    },
    "how-to": {
        "title": "Print the morning summary",
        "summary": "A printed morning summary for the shop wall",
        "kind": "how-to",
        "audience": "shop managers",
        "status": "draft",
        "updated": "2030-01-31",
    },
    "reference": {
        "title": "Summary columns",
        "summary": "What each column of the morning summary holds",
        "kind": "reference",
        "audience": "shop managers",
        "status": "draft",
        "updated": "2030-01-31",
    },
}


class Raw(str):
    """Front matter text written into the page exactly as given, with no quoting."""


def front_block(fields: dict) -> str:
    lines = []
    for name, value in fields.items():
        if isinstance(value, Raw):
            lines.append(str(value))
        else:
            # JSON text and lists are also YAML: text in double quotes, a list in brackets
            lines.append(f"{name}: {json.dumps(value)}")
    return "\n".join(lines)


def page_text(kind: str, front: dict | None = None, body: str | None = None, drop: tuple = ()) -> str:
    """A page of this kind that passes every check, with any fields changed or dropped.

    A field given as Raw("title: yes") replaces that field's whole line. The body is the
    kit's own template with each placeholder line filled in, so the tests also prove that
    a page started from a template passes."""
    fields = {**FRONT[kind], **(front or {})}
    for name in drop:
        fields.pop(name, None)
    if body is None:
        template = kinds.template(kind).split("---\n", 2)[2]
        lines = []
        for line in template.splitlines():
            if line.startswith("# {"):
                line = f"# {FRONT[kind]['title']}"
            elif line.startswith("{"):
                line = "Order 12 for Ada Baker waits two hours on a made-up Monday."
            lines.append(line)
        body = "\n".join(lines) + "\n"
    return f"---\n{front_block(fields)}\n---\n{body}"


def front_of(text: str) -> str:
    """The front matter block of a page's text."""
    return text.split("---\n", 2)[1]


@pytest.fixture
def write(tmp_path):
    """write("insights/open-orders.md", "insight-guide", ...) puts a page in the help folder."""

    def _write(name: str, kind: str | None = None, text: str | None = None, **changes) -> Path:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if text is not None else page_text(kind, **changes), encoding="utf-8")
        return path

    return _write


@pytest.fixture
def good_folder(tmp_path, write):
    """A help folder with one page of each kind, linked to each other, with no problems."""
    write("insights/open-orders.md", "insight-guide", front={"related": "../ideas/working-hours.md"})
    write("ideas/working-hours.md", "key-idea", front={"related": ["../insights/open-orders.md"]})
    write("how-to/print-the-morning-summary.md", "how-to")
    write("reference/summary-columns.md", "reference")
    (tmp_path / "README.md").write_text("# For the people who write the help\n\nNot a help page.\n", encoding="utf-8")
    return tmp_path
