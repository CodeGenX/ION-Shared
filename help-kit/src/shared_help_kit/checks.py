"""The page checks: what every help page must get right before it is published.

    front-matter   the fields at the top of the page, against front-matter.schema.json
    file-name      lowercase words joined by hyphens, for the file and its folders
    sections       one title, the sections its kind needs, For maintainers last
    links          relative links to help pages and files inside the help folder
    examples       made-up examples only: no long record numbers, real mail or web addresses
    measures       one Insight Guide per measure, when a list of measures is given

Each check returns Problems. A Problem names the page, the line when there is one, the
check, and what to change, in plain words.
"""

import bisect
import datetime
import fnmatch
import functools
import json
import os
import re
import unicodedata
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from urllib.parse import unquote

from shared_help_kit import frontmatter
from shared_help_kit.kinds import MAINTAINERS, REQUIRED_SECTIONS

CHECKS = ("front-matter", "file-name", "sections", "links", "examples", "measures")

# The JSON Schema words the kit's own reader understands. The schema file uses no others
# (a test holds it to that, and another test runs a full JSON Schema reader over the same
# pages), so the file and the checks cannot say two different things.
SCHEMA_WORDS = {
    "top": {"$schema", "$id", "title", "description", "type", "required", "properties", "allOf"},
    "property": {"description", "type", "enum", "const", "pattern", "minLength", "maxLength", "minItems", "items", "examples"},
    "rule": {"if", "then"},
    "if": {"properties", "required"},
    "then": {"required"},
}

_SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_FILE_NAME = re.compile(rf"^{_SLUG}\.md$")
_FOLDER_NAME = re.compile(rf"^{_SLUG}$")
_MEASURE = re.compile(rf"^{_SLUG}$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
# Every pattern here is written so that a long, odd line cannot make it slow: no part of a
# pattern can match the same text in two ways, and the `+` after a quantifier (`*+`, `++`,
# `?+`) tells the reader of the pattern never to go back over what it has taken.
_HEADING = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*))?$")
_BACKTICKS = re.compile(r"`+")
_WIKILINK = re.compile(r"\[\[[^\[\]\n]+\]\]")
_LINK_TEXT = r"\[(?:[^\[\]]|\[[^\[\]]*+\])*+\]"
# Found at every position (a lookahead), so a picture inside a link's text is read too.
_INLINE_LINK = re.compile(
    rf"""(?=!?{_LINK_TEXT}\(\s*+(?:<([^<>]*+)>|((?:[^()\s]|\([^()\s]*+\))*+))(?:\s++(?:"[^"]*+"|'[^']*+'))?+\s*+\))"""
)
_LINK_DEFINITION = re.compile(r"^ {0,3}\[[^\]]+\]:\s*(?:<([^>]*)>|(\S+))")
_HTML_LINK = re.compile(r"""<(?:a|img)\b[^<>]*?\b(?:href|src)\s*+=\s*+(?:"([^"<>]*+)"|'([^'<>]*+)')""", re.IGNORECASE)
_AUTOLINK = re.compile(r"<([A-Za-z][A-Za-z0-9+.-]*:[^\s<>]*)>")
_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
# The shape of the templates' own placeholders: a phrase in braces, such as {who reads it}.
# Not the braces other tools use: {{< note >}}, {: .note }, {% include %}, {#id}.
_PLACEHOLDER = re.compile(r"^\{[A-Za-z][^{}%<>]* [^{}%<>]*\}$")
_DIGITS = "0123456789"
_LONG_NUMBER = re.compile(r"(?<![0-9])[0-9]{5,}(?![0-9]|\.[0-9])")
_MAIL_NAME = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._%+-")
_MAIL_HOST = re.compile(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
# name@2x.png is a picture and name@1.2.3 a version, not mail: a mail host ends in letters
# that are not a file ending.
_FILE_ENDINGS = frozenset("png jpg jpeg gif svg webp ico pdf md txt csv json yaml yml toml xml html htm css js ts py sh zip gz tar".split())
_WEB = re.compile(r"""\b(?:https?://|www\.)[^\s<>"'`]+""", re.IGNORECASE)
# The names set aside for examples, which never belong to anyone, and this computer itself.
EXAMPLE_HOSTS = ("example.com", "example.org", "example.net", "localhost")
EXAMPLE_ENDINGS = (".example", ".test", ".invalid", ".localhost")
THIS_COMPUTER = ("127.0.0.1", "::1")


@dataclass(frozen=True, order=True)
class Problem:
    path: str  # the page, as a path from the checked folder; "" for the whole folder
    line: int  # 0 when the problem is about the whole page or the whole folder
    check: str
    message: str

    def __str__(self) -> str:
        if not self.path:
            return f"[{self.check}] {self.message}"
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{where}: [{self.check}] {self.message}"


@dataclass
class Page:
    path: Path
    name: str  # the path from the checked folder, with forward slashes
    text: str
    front: frontmatter.FrontMatter

    @property
    def kind(self) -> str | None:
        kind = self.front.fields.get("kind")
        return kind if isinstance(kind, str) else None


@functools.cache
def schema() -> dict:
    """The front matter schema that ships with the kit."""
    return json.loads(files("shared_help_kit").joinpath("front-matter.schema.json").read_text(encoding="utf-8"))


def find_pages(folder: Path, exclude: tuple[str, ...] = ()) -> tuple[list[Path], list[Problem]]:
    """Every help page under the folder, and what could not be taken as a page.

    A page is a file ending in .md, in any mix of capitals. Not a page: a README.md (it is
    for the people who write the help), anything whose name or folder starts with a dot,
    and any path that matches an exclude pattern. Reported and never read: a link on disk
    that leads outside the folder or nowhere, and a folder that cannot be opened."""
    pages, problems, unreadable = [], [], []
    root = folder.resolve()
    for current, folders, names in folder.walk(on_error=unreadable.append):
        folders[:] = [name for name in folders if not name.startswith(".")]
        for filename in names:
            path = current / filename
            name = path.relative_to(folder).as_posix()
            if path.suffix.lower() != ".md" or filename.lower() == "readme.md" or filename.startswith("."):
                continue
            if any(fnmatch.fnmatchcase(name, pattern) for pattern in exclude):
                continue
            try:
                if path.is_symlink() and not path.exists():
                    problems.append(Problem(name, 0, "links", "this file is a link on disk to a file that does not exist; it was not read"))
                    continue
                if not path.is_file():
                    continue
                inside = path.resolve().is_relative_to(root)
            except OSError:
                inside = False
            if not inside:
                problems.append(Problem(name, 0, "links", "this file is a link on disk that leads outside the help folder; it was not read"))
                continue
            pages.append(path)
    for error in unreadable:
        try:
            name = Path(error.filename).relative_to(folder).as_posix() + "/"
        except (TypeError, ValueError):
            name = "./"
        problems.append(Problem(name, 0, "front-matter", "this folder could not be opened, so the pages in it were not checked"))
    return sorted(pages), problems


def load(folder: Path, path: Path) -> Page:
    text = path.read_text(encoding="utf-8-sig")
    return Page(path, path.relative_to(folder).as_posix(), text, frontmatter.read(text))


def _backtick_runs(line: str) -> tuple[list[tuple[int, int]], dict[int, list[int]]]:
    """Each run of backticks on a line, and the runs grouped by their length."""
    runs = [(found.start(), found.end()) for found in _BACKTICKS.finditer(line)]
    by_length: dict[int, list[int]] = {}
    for index, (start, end) in enumerate(runs):
        by_length.setdefault(end - start, []).append(index)
    return runs, by_length


def _code_end(runs, by_length, index: int) -> int | None:
    """Where the code span opened by this run ends: after the next run of the same length.
    None when no run closes it, and the backticks are plain text."""
    start, end = runs[index]
    same = by_length[end - start]
    later = bisect.bisect_right(same, index)
    return runs[same[later]][1] if later < len(same) else None


def _without_code(line: str) -> str:
    """The line with the code between backticks taken out."""
    runs, by_length = _backtick_runs(line)
    parts, at, index = [], 0, 0
    while index < len(runs):
        if runs[index][0] >= at:
            end = _code_end(runs, by_length, index)
            if end is not None:
                parts.append(line[at : runs[index][0]])
                at = end
        index += 1
    return "".join(parts) + line[at:]


def _without_comments(line: str, in_comment: bool) -> tuple[str, bool]:
    """The line with its HTML comments cut out, and whether a comment is still open at its
    end. The line is read left to right: a comment mark inside code is code, and a
    backtick inside a comment is part of the comment."""
    at = 0
    if in_comment:
        close = line.find("-->")
        if close < 0:
            return "", True
        at = close + 3
    runs, by_length = _backtick_runs(line)
    kept, index = [], 0
    comment = line.find("<!--", at)
    while True:
        while index < len(runs) and runs[index][0] < at:
            index += 1
        if 0 <= comment < at:
            comment = line.find("<!--", at)
        if index < len(runs) and (comment < 0 or runs[index][0] < comment):
            end = _code_end(runs, by_length, index) or runs[index][1]
            kept.append(line[at:end])
            at = end
            continue
        if comment < 0:
            kept.append(line[at:])
            return "".join(kept), False
        kept.append(line[at:comment])
        close = line.find("-->", comment + 4)
        if close < 0:
            return "".join(kept), True
        at = close + 3


def _prose_lines(page: Page):
    """(line number, text) for each line of the page's text, without what a reader never
    sees as text: code blocks are skipped and HTML comments are cut out."""
    fence = None  # (the fence's character, its length) while inside a code block
    in_comment = False
    for number, line in enumerate(page.text.splitlines(), start=1):
        if number < page.front.body_line:
            continue
        mark = None if in_comment else _FENCE.match(line)
        if fence is not None:
            # a block closes on the same character, at least as long, with nothing after it
            if mark and mark.group(1)[0] == fence[0] and len(mark.group(1)) >= fence[1] and not mark.group(2).strip():
                fence = None
            continue
        if mark and not (mark.group(1)[0] == "`" and "`" in mark.group(2)):
            fence = (mark.group(1)[0], len(mark.group(1)))
            continue
        line, in_comment = _without_comments(line, in_comment)
        yield number, line


# --- front-matter ---------------------------------------------------------------------


def _example(name: str, rule: dict) -> str:
    examples = rule.get("examples")
    return f', such as {name}: "{examples[0]}"' if examples else ""


def _read_as(value) -> str | None:
    if isinstance(value, bool):
        return "yes or no"
    if isinstance(value, (int, float)):
        return "a number"
    if isinstance(value, (datetime.date, datetime.datetime)):
        return "a date"
    if isinstance(value, dict):
        return "a group of fields"
    if isinstance(value, bytes):
        return "binary data"
    return None


def _is_placeholder(value) -> bool:
    return isinstance(value, str) and bool(_PLACEHOLDER.match(value.strip()))


def _property_problems(name: str, value, rule: dict) -> list[str]:
    """What the schema's rule for one field says about its value."""
    types = rule.get("type", [])
    types = [types] if isinstance(types, str) else types
    like = _example(name, rule)
    parts = value if isinstance(value, list) else value.split(",") if isinstance(value, str) and "array" in types else [value]
    if _is_placeholder(value) or any(_is_placeholder(part) for part in parts):
        return [f"`{name}` still holds the template's placeholder text; write the real value"]
    if value is None:
        return [f"`{name}` has no value, or one that is read as nothing (`null` and `~` are); give it a value in double quotes{like}"]
    if isinstance(value, list):
        if "array" not in types:
            return [f"`{name}` is a list; it takes one value{like}"]
        if len(value) < rule.get("minItems", 0):
            return [f"`{name}` is an empty list; give it a value{like}"]
        if any(not isinstance(item, str) or not item.strip() for item in value):
            return [f"`{name}` has an item that is empty or is not read as text; put each item in double quotes"]
        return []
    if not isinstance(value, str):
        what = _read_as(value)
        return [f"`{name}` is {'read as ' + what + ', not as text' if what else 'not read as text'}; put it in double quotes{like}"]
    if len(value.strip()) < max(rule.get("minLength", 0), 1) or not any(part.strip() for part in parts):
        return [f"`{name}` is empty; give it a value{like}"]
    found = []
    if "enum" in rule and value not in rule["enum"]:
        found.append(f'`{name}` is "{value}"; it must be one of: {", ".join(rule["enum"])}')
    if "const" in rule and value != rule["const"]:
        found.append(f'`{name}` is "{value}"; it must be "{rule["const"]}"')
    if "pattern" in rule and not re.search(rule["pattern"], value):
        found.append(f'`{name}` is "{value}", which is not how it is written{like}')
    if "maxLength" in rule and len(value) > rule["maxLength"]:
        found.append(f"`{name}` is {len(value)} characters long; keep it to {rule['maxLength']} or fewer")
    return found


def _matches(fields: dict, condition: dict) -> bool:
    if any(name not in fields for name in condition.get("required", [])):
        return False
    return not any(name in fields and _property_problems(name, fields[name], rule) for name, rule in condition.get("properties", {}).items())


def check_front_matter(page: Page) -> list[Problem]:
    front = page.front
    rules = schema()
    # A field the kit does not know is the product's own, and the kit says nothing about it.
    problems = [Problem(page.name, line, "front-matter", message) for line, message, name in front.problems if name is None or name in rules["properties"]]
    if not front.found:
        if not problems:
            problems.append(Problem(page.name, 1, "front-matter", "the page has no front matter; start it from the kit's template for its kind"))
        return problems
    if not front.readable:
        return problems
    required = list(rules.get("required", []))
    for extra in rules.get("allOf", []):
        if _matches(front.fields, extra.get("if", {})):
            required += extra.get("then", {}).get("required", [])
    for name in required:
        if name not in front.lines:
            rule = rules["properties"].get(name, {})
            problems.append(Problem(page.name, 1, "front-matter", f"`{name}` is missing; add it{_example(name, rule)}"))
    for name, rule in rules["properties"].items():
        if name in front.fields and name not in front.reported:
            for message in _property_problems(name, front.fields[name], rule):
                problems.append(Problem(page.name, front.lines[name], "front-matter", message))
    updated = front.fields.get("updated")
    if isinstance(updated, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", updated):
        try:
            datetime.date.fromisoformat(updated)
        except ValueError:
            problems.append(Problem(page.name, front.lines["updated"], "front-matter", f'`updated` is "{updated}", which is not a day on the calendar'))
    return problems


# --- file-name ------------------------------------------------------------------------


def check_file_name(page: Page) -> list[Problem]:
    if _FILE_NAME.match(page.path.name):
        return []
    return [Problem(page.name, 0, "file-name", "the file name must be lowercase words joined by hyphens and end in .md in small letters, such as time-to-first-reply.md")]


def check_folder_names(pages: list[Page]) -> list[Problem]:
    """Each folder that holds a page is named like a page: one problem per folder."""
    problems = {}
    for page in pages:
        parts = page.name.split("/")[:-1]
        for depth, part in enumerate(parts, start=1):
            if not _FOLDER_NAME.match(part):
                name = "/".join(parts[:depth]) + "/"
                problems[name] = Problem(name, 0, "file-name", "the folder name must be lowercase words joined by hyphens, such as how-to")
    return list(problems.values())


# --- sections -------------------------------------------------------------------------


def _heading_text(text: str) -> str:
    """A heading's words, without the closing # marks some writers add (`## Related ##`)."""
    text = text.strip()
    opened = text.rstrip("#")
    if opened != text and (opened == "" or opened[-1] in " \t"):
        text = opened.rstrip()
    return text


def _headings(page: Page):
    """(line number, level, text) for the page's titles (level 1) and sections (level 2),
    written either with # marks or underlined with === or ---."""
    before = None  # the line above, when it is plain text an underline could belong to
    for number, line in _prose_lines(page):
        heading = _HEADING.match(line)
        if heading:
            if len(heading.group(1)) <= 2:
                yield number, len(heading.group(1)), _heading_text(heading.group(2) or "")
            before = None
            continue
        underline = re.fullmatch(r" {0,3}(=+|-+)[ \t]*", line)
        if underline and before is not None:
            yield before[0], 1 if underline.group(1)[0] == "=" else 2, before[1].strip()
            before = None
            continue
        plain = line.strip() and not line.lstrip().startswith(("|", ">", "-", "*", "+", "<")) and not line.startswith("    ")
        before = (number, line) if plain else None


def check_sections(page: Page) -> list[Problem]:
    problems = []
    for number, line in _prose_lines(page):
        if _PLACEHOLDER.match(line.strip()):
            problems.append(Problem(page.name, number, "sections", "still holds the template's placeholder text; write the section or remove the line"))
    titles = [(number, text) for number, level, text in _headings(page) if level == 1]
    sections = [(number, text) for number, level, text in _headings(page) if level == 2]
    if not titles:
        problems.append(Problem(page.name, 0, "sections", "the page has no title; add one line starting with `# ` after the front matter"))
    for number, title in titles[:1]:
        if _PLACEHOLDER.match(title):
            problems.append(Problem(page.name, number, "sections", "the title still holds the template's placeholder text; write the page's title"))
    for number, title in titles[1:]:
        problems.append(Problem(page.name, number, "sections", f'a second title, "{title}"; a page has one `# ` title, and its sections start with `## `'))
    names = [name for _, name in sections]
    for needed in REQUIRED_SECTIONS.get(page.kind, (MAINTAINERS,)):
        if needed in names:
            continue
        near = next(((number, name) for number, name in sections if name.casefold() == needed.casefold()), None)
        if near:
            problems.append(Problem(page.name, near[0], "sections", f'the heading "## {near[1]}" must be written exactly "## {needed}"'))
        else:
            problems.append(Problem(page.name, 0, "sections", f'the section "## {needed}" is missing'))
    seen = set()
    for number, name in sections:
        if name in seen:
            problems.append(Problem(page.name, number, "sections", f'the section "## {name}" appears twice'))
        seen.add(name)
    if MAINTAINERS in names and names[-1] != MAINTAINERS:
        number = next(n for n, name in sections if name == MAINTAINERS)
        problems.append(Problem(page.name, number, "sections", f'"## {MAINTAINERS}" must be the last section: the help site leaves out everything from it to the end of the page'))
    return problems


# --- links ----------------------------------------------------------------------------


def _same(a: str, b: str) -> bool:
    return unicodedata.normalize("NFC", a) == unicodedata.normalize("NFC", b)


def _target_problem(page: Page, folder: Path, pages: set[Path], target: str) -> str | None:
    """Why this link target is not allowed, or None when it is fine."""
    shown = f'"{target}"'
    if target == "":
        return "a link with no target"
    if _SCHEME.match(target) or target.startswith("//"):
        return f"{shown} is not a file in the help folder; a help page links only to other help pages"
    if target.startswith("#"):
        return f"{shown} links to a heading; link to a file (give a much-linked heading a page of its own)"
    if "#" in target or "?" in target:
        return f"{shown} links to a place inside a file; link to the file itself"
    if target.startswith(("/", "~")) or re.match(r"^[A-Za-z]:[\\/]", target) or "\\" in target:
        return f"{shown} is not a relative path; write the path from this page, such as ../ideas/working-hours.md"
    try:
        lexical = Path(os.path.normpath(page.path.parent / unquote(target)))
        if not lexical.is_relative_to(folder) or not lexical.resolve().is_relative_to(folder):
            return f"{shown} leaves the help folder; a help page links only to files inside it"
        # Each part of the path must be spelled as it is on disk, capitals included, so a
        # link that works on a Mac also works where the site is built.
        current = folder
        for part in lexical.relative_to(folder).parts:
            names = os.listdir(current)
            if not any(_same(part, name) for name in names):
                actual = next((name for name in names if _same(part.casefold(), name.casefold())), None)
                if actual:
                    return f'{shown} does not match the name on disk, "{actual}"; capital and small letters must match exactly'
                return f"{shown} does not exist"
            current = current / part
        if lexical.is_dir():
            return f"{shown} is a folder; link to a file"
        if not lexical.is_file():
            return f"{shown} does not exist"
    except (OSError, ValueError):
        return f"{shown} is an unusable link; write a relative path to a file in the help folder"
    if lexical.suffix.lower() == ".md" and lexical not in pages:
        return f"{shown} is not a help page (a README, a left-out file, or a file in a folder that starts with a dot); the help site will not have it"
    return None


def _line_targets(line: str) -> tuple[list[str], list[str]]:
    """The wikilinks and the link targets on one line of a page's text."""
    definition = _LINK_DEFINITION.match(line)
    line = _without_code(line)
    wikilinks = _WIKILINK.findall(line)
    line = _WIKILINK.sub("", line)
    targets = [a or b for a, b in _INLINE_LINK.findall(line)]
    if definition:
        targets.append(definition.group(1) or definition.group(2))
    targets += [a or b for a, b in _HTML_LINK.findall(line)]
    targets += _AUTOLINK.findall(line)
    return wikilinks, list(dict.fromkeys(targets))


def check_links(page: Page, folder: Path, pages: set[Path]) -> list[Problem]:
    problems = []
    for number, line in _prose_lines(page):
        wikilinks, targets = _line_targets(line)
        for wikilink in wikilinks:
            problems.append(Problem(page.name, number, "links", f"{wikilink} is a wikilink; write a markdown link with a relative path, such as [working hours](../ideas/working-hours.md)"))
        for target in targets:
            why = _target_problem(page, folder, pages, target)
            if why:
                problems.append(Problem(page.name, number, "links", why))
    related = frontmatter.as_list(page.front.fields.get("related"))
    if any(_is_placeholder(target) for target in related) or _is_placeholder(page.front.fields.get("related")):
        related = []  # template text, which the front-matter check reports
    for target in related:
        why = _target_problem(page, folder, pages, target)
        if why:
            problems.append(Problem(page.name, page.front.lines["related"], "links", f"`related`: {why}"))
    return problems


# --- examples -------------------------------------------------------------------------


def _is_example_host(host: str) -> bool:
    host = host.lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return host in EXAMPLE_HOSTS or host in THIS_COMPUTER or host.endswith(tuple("." + name for name in EXAMPLE_HOSTS)) or host.endswith(EXAMPLE_ENDINGS)


def _long_numbers(line: str):
    """The runs of five or more digits that are not the part of a number after its point."""
    for found in _LONG_NUMBER.finditer(line):
        start = found.start()
        if start >= 2 and line[start - 1] == "." and line[start - 2] in _DIGITS:
            before = start - 2
            while before >= 0 and line[before] in _DIGITS:
                before -= 1
            # 0.33333 is a share; v1.33333 and 1.2.33333 are names, and are read
            if before < 0 or not (line[before].isalpha() or line[before] in "._"):
                continue
        yield found.group(0)


def _mails(line: str):
    """(start, end, host) for each mail address on a line."""
    at = line.find("@")
    while at >= 0:
        host = _MAIL_HOST.match(line, at + 1)
        start = at
        while host and start > 0 and line[start - 1] in _MAIL_NAME:
            start -= 1
        if host and start < at:
            ending = host.group(0).rsplit(".", 1)[1].lower()
            if ending.isalpha() and len(ending) >= 2 and ending not in _FILE_ENDINGS:
                yield start, host.end(), host.group(0)
        at = line.find("@", at + 1)


def _web_host(address: str) -> str:
    rest = address.split("://", 1)[1] if "://" in address else address
    if rest.startswith("["):  # a numbered address in brackets, such as [::1]
        return rest[1:].split("]", 1)[0]
    return re.split(r"[/:?#]", rest, maxsplit=1)[0].rsplit("@", 1)[-1]


def check_examples(page: Page) -> list[Problem]:
    """Made-up examples only. The whole file is read, code blocks, comments and front
    matter too: examples live there."""
    problems = []
    for number, line in enumerate(page.text.splitlines(), start=1):
        for found in _long_numbers(line):
            problems.append(Problem(page.name, number, "examples", f"{found} is a number of five or more digits, which reads as a real record's number; use a short made-up one, such as 101"))
        no_mail, last = [], 0
        for start, end, host in _mails(line):
            if not _is_example_host(host):
                problems.append(Problem(page.name, number, "examples", f"{line[start:end]} reads as a real mail address; use a made-up one at example.com"))
            no_mail += [line[last:start], " "]
            last = max(last, end)
        for found in _WEB.finditer("".join(no_mail) + line[last:]):
            address = found.group(0).rstrip(".,;:!?")
            for opening, closing in ("()", "[]", "{}"):
                while address.endswith(closing) and opening not in address:
                    address = address[:-1].rstrip(".,;:!?")
            host = _web_host(address)
            if host and not _is_example_host(host):
                problems.append(Problem(page.name, number, "examples", f"{address} reads as a real web address; use a made-up one at example.com"))
    return problems


# --- measures -------------------------------------------------------------------------


class MeasuresFileError(ValueError):
    """The measures file cannot be used as it is."""


def read_measures(path: Path) -> list[str]:
    """The measures a product reports: one name per line, written like a file name without
    its ending (time-to-first-reply). Blank lines and lines starting with # are skipped."""
    measures = []
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        name = line.strip()
        if not name or name.startswith("#"):
            continue
        if not _MEASURE.match(name):
            raise MeasuresFileError(f"{path}:{number}: this line is not a measure name; write lowercase words joined by hyphens, such as time-to-first-reply")
        if name not in measures:
            measures.append(name)
    if not measures:
        raise MeasuresFileError(f"{path}: the file lists no measures; write one measure name per line")
    return measures


def check_measures(pages: list[Page], measures: list[str]) -> list[Problem]:
    """Every measure has one Insight Guide, and every Insight Guide explains a listed measure.
    A guide explains the measure its file is named after."""
    guides: dict[str, list[Page]] = {}
    for page in pages:
        if page.kind == "insight-guide":
            guides.setdefault(page.path.stem, []).append(page)
    problems = []
    for measure in measures:
        found = guides.get(measure, [])
        if not found:
            problems.append(Problem("", 0, "measures", f'the measure "{measure}" has no Insight Guide; add a page named {measure}.md with `kind: insight-guide`'))
        for extra in found[1:]:
            problems.append(Problem(extra.name, 0, "measures", f'the measure "{measure}" already has an Insight Guide, {found[0].name}; a measure has one'))
    for stem, found in guides.items():
        if stem not in measures:
            for page in found:
                problems.append(Problem(page.name, 0, "measures", f'this Insight Guide is named after "{stem}", which is not in the list of measures; rename the page to its measure, or add the measure to the list'))
    return problems


# --- the whole folder -----------------------------------------------------------------


def check_folder(folder: Path, measures: list[str] | None = None, exclude: tuple[str, ...] = ()) -> tuple[list[Problem], int]:
    """Runs every check over a help folder. Returns the problems, sorted, and how many
    pages were found."""
    folder = Path(folder).resolve()
    paths, problems = find_pages(folder, tuple(exclude))
    known = set(paths)
    pages = []
    for path in paths:
        name = path.relative_to(folder).as_posix()
        try:
            page = load(folder, path)
        except UnicodeDecodeError:
            problems.append(Problem(name, 0, "front-matter", "the file is not UTF-8 text"))
            continue
        except OSError:
            problems.append(Problem(name, 0, "front-matter", "the file could not be read"))
            continue
        pages.append(page)
        problems += check_front_matter(page)
        problems += check_file_name(page)
        problems += check_sections(page)
        problems += check_links(page, folder, known)
        problems += check_examples(page)
    problems += check_folder_names(pages)
    if measures is not None:
        problems += check_measures(pages, measures)
    # page by page, then the problems that belong to the whole folder
    return sorted(set(problems), key=lambda problem: (problem.path == "", problem)), len(paths)
