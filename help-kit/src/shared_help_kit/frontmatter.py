"""Reads the front matter at the top of a help page.

The front matter is YAML, read with PyYAML's safe loader, the way a site generator reads
it. YAML quietly turns some plain words into something else (`yes` into true, `36` into a
number, an unquoted day into a date, everything after ` #` into a comment), so the reader
also reports the places where what was typed is not what will be read.
"""

import re
from dataclasses import dataclass, field

import yaml

_HINT = "write one `key: value` per line, indent with spaces, and put a value that holds punctuation in double quotes"


@dataclass
class FrontMatter:
    fields: dict[str, object] = field(default_factory=dict)
    lines: dict[str, int] = field(default_factory=dict)
    # (line number, message, field) for each thing that could not be read as it was typed;
    # the field is None when the problem is not about one field
    problems: list[tuple[int, str, str | None]] = field(default_factory=list)
    # fields with a problem above: the later checks say nothing more about them
    reported: set[str] = field(default_factory=set)
    found: bool = False  # the page has a front matter block
    readable: bool = False  # and the block could be read
    body_line: int = 1  # the line number where the page's text starts


def _plain_scalars(node):
    """The values typed without quotes: the value itself, or the items of its list."""
    if isinstance(node, yaml.ScalarNode):
        if node.style is None:
            yield node
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            if isinstance(item, yaml.ScalarNode) and item.style is None:
                yield item


def _typed_problem(node, block_lines: list[str]) -> str | None:
    """Where an unquoted value is read differently from how it was typed."""
    for scalar in _plain_scalars(node):
        if scalar.start_mark.line != scalar.end_mark.line:
            return "is spread over more than one line and is read as one value; check the indentation, or write it on one line"
        if scalar.end_mark.line < len(block_lines):
            rest = block_lines[scalar.end_mark.line][scalar.end_mark.column :]
            if rest.strip().startswith("#"):
                return "holds a `#` after a space, and everything from there on is dropped as a comment; put the whole value in double quotes"
    return None


def read(text: str) -> FrontMatter:
    """The front matter of a page. `found` is False when the page has none."""
    fm = FrontMatter()
    lines = text.splitlines()
    if not lines or lines[0].rstrip() != "---":
        return fm
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        fm.problems.append((1, "the front matter is opened with --- and never closed with ---", None))
        return fm
    fm.found = True
    fm.body_line = end + 2
    block_lines = lines[1:end]
    loader = yaml.SafeLoader("\n".join(block_lines) + "\n")
    try:
        try:
            node = loader.get_single_node()
        except yaml.YAMLError as error:
            mark = getattr(error, "problem_mark", None)
            what = getattr(error, "problem", None) or "it is not valid"
            fm.problems.append((mark.line + 2 if mark else 1, f"the front matter cannot be read here ({what}); {_HINT}", None))
            return fm
        except RecursionError:
            fm.problems.append((1, "the front matter holds brackets or braces nested too deep to read; write one `key: value` per line", None))
            return fm
        if not isinstance(node, yaml.MappingNode):
            fm.problems.append((1, f"the front matter holds no `key: value` lines; {_HINT}", None))
            return fm
        fm.readable = True
        for key_node, value_node in node.value:
            line = key_node.start_mark.line + 2
            if not isinstance(key_node, yaml.ScalarNode) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_-]*", key_node.value):
                fm.problems.append((line, "this line does not start with a field name the kit can read", None))
                continue
            name = key_node.value
            if name in fm.lines:
                fm.problems.append((line, f"`{name}` is given twice (first on line {fm.lines[name]})", name))
                fm.reported.add(name)
                continue
            fm.lines[name] = line
            why = _typed_problem(value_node, block_lines)
            if why is None:
                try:
                    fm.fields[name] = loader.construct_object(value_node, deep=True)
                    continue
                except (yaml.YAMLError, ValueError, TypeError, OverflowError, RecursionError):
                    why = "cannot be read as it is typed; put the value in double quotes"
            fm.problems.append((line, f"`{name}` {why}", name))
            fm.reported.add(name)
    finally:
        loader.dispose()
    return fm


def as_list(value) -> list[str]:
    """A field that may be written `a, b` or as a list, as its items."""
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list):
        return []
    return [part.strip() for part in value if isinstance(part, str) and part.strip()]
