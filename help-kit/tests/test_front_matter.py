"""The front matter: what is typed against what YAML reads, and the kit against its schema."""

import jsonschema
import pytest
import yaml

from conftest import FRONT, Raw, front_of, page_text
from shared_help_kit import checks, frontmatter, kinds

T = "\t"

# What is typed in a Key Idea's front matter, and what the kit must say about it
# (None: nothing, the page passes). The page is otherwise a good one.
TRICKY = {
    # a `#` that starts a comment
    "hash first": ({"summary": Raw("summary: #1 in the queue this morning")}, "dropped as a comment"),
    "space then hash": ({"summary": Raw("summary: Orders that are late #today")}, "dropped as a comment"),
    "tab then hash": ({"summary": Raw(f"summary: Orders{T}#late")}, "cannot be read here"),
    "hash in quotes": ({"summary": Raw('summary: "Order #1 in the queue"')}, None),
    "hash with no space": ({"summary": Raw("summary: Order#1 in the queue")}, None),
    # indentation
    "tab indentation": ({"audience": Raw(f"audience:\n{T}- shop managers")}, "cannot be read here"),
    "mixed list indentation": ({"audience": Raw("audience:\n  - shop managers\n   - bakers")}, "spread over more than one line"),
    "value on two lines": ({"summary": Raw("summary: Orders that wait\n  for the oven")}, "spread over more than one line"),
    "a folded value": ({"summary": Raw("summary: >\n  Orders that wait\n  for the oven")}, None),
    # lists
    "a list": ({"audience": Raw("audience:\n  - shop managers\n  - bakers")}, None),
    "a list in brackets": ({"audience": Raw("audience: [shop managers, bakers]")}, None),
    "an empty item": ({"audience": Raw("audience:\n  - shop managers\n  -\n  - bakers")}, "an item that is empty"),
    "an empty item in brackets": ({"audience": Raw("audience: [shop managers, , bakers]")}, "cannot be read here"),
    "a number as an item": ({"audience": Raw("audience: [shop managers, 12]")}, "is not read as text"),
    "an empty list": ({"audience": Raw("audience: []")}, "`audience` is an empty list"),
    "no value": ({"audience": Raw("audience:")}, "`audience` has no value"),
    "a list where one value goes": ({"title": Raw("title: [Open, orders]")}, "`title` is a list"),
    # quotes
    "double quotes": ({"summary": Raw('summary: "Orders by state: waiting, baking, ready"')}, None),
    "single quotes": ({"title": Raw("title: 'The shop''s hours'")}, None),
    "a colon with no quotes": ({"summary": Raw("summary: Orders by state: waiting, baking, ready")}, "cannot be read here"),
    "quotes ended by a backslash": ({"summary": Raw('summary: "Orders that end with a backslash\\"')}, "cannot be read here"),
    "a quote never closed": ({"summary": Raw('summary: "Orders never closed')}, "cannot be read here"),
    "a star first": ({"summary": Raw("summary: *starred orders")}, "cannot be read here"),
    # plain words YAML turns into something else
    "null": ({"title": Raw("title: null")}, "`title` has no value, or one that is read as nothing"),
    "tilde": ({"title": Raw("title: ~")}, "`title` has no value, or one that is read as nothing"),
    "yes": ({"title": Raw("title: yes")}, "`title` is read as yes or no, not as text; put it in double quotes"),
    "on": ({"title": Raw("title: on")}, "`title` is read as yes or no"),
    "a number": ({"since": Raw("since: 36")}, "`since` is read as a number, not as text; put it in double quotes"),
    "a number in quotes": ({"since": Raw('since: "36"')}, None),
    "a date with no quotes": ({"updated": Raw("updated: 2030-01-31")}, "`updated` is read as a date, not as text; put it in double quotes"),
    "a date in quotes": ({"updated": Raw('updated: "2030-01-31"')}, None),
    "no such day, no quotes": ({"updated": Raw("updated: 2030-02-30")}, "`updated` cannot be read as it is typed"),
    "no such day, in quotes": ({"updated": Raw('updated: "2030-02-30"')}, "not a day on the calendar"),
    "a date in words": ({"updated": Raw('updated: "31 January 2030"')}, "not how it is written"),
    # the rest
    "empty text": ({"title": Raw('title: ""')}, "`title` is empty"),
    "only spaces": ({"title": Raw('title: "   "')}, "`title` is empty"),
    "too long": ({"summary": "word " * 50}, "keep it to 200 or fewer"),
    "a kind that is not one": ({"kind": "metric-definition"}, "must be one of: insight-guide, key-idea, how-to, reference"),
    "a status that is not one": ({"status": "final"}, "must be one of: draft, active"),
    "a field twice": ({"status": Raw('status: "active"\nstatus: "draft"')}, "`status` is given twice"),
    "a line that is not a field": ({"status": Raw('status: "active"\njust some words')}, "cannot be read here"),
    "braces with no quotes": ({"title": Raw("title: {The idea's name}")}, "`title` is read as a group of fields, not as text; put it in double quotes"),
    "placeholder left in quotes": ({"title": "{The idea's name}"}, "`title` still holds the template's placeholder text"),
    "placeholder left in a list": ({"audience": ["{who reads it}"]}, "`audience` still holds the template's placeholder text"),
    "placeholder left among values": ({"audience": "bakers, {who reads it}"}, "`audience` still holds the template's placeholder text"),
    "braces another tool uses": ({"summary": "{{< note >}}", "title": "{: .note }", "audience": ["{% include hours %}", "{#id}", "{x}"]}, None),
    "only a comma": ({"audience": ","}, "`audience` is empty"),
    "a day with a line break after it": ({"updated": Raw("updated: |\n  2030-01-31")}, "not how it is written"),
    "binary data": ({"title": Raw("title: !!binary aGVsbG8=")}, "`title` is read as binary data, not as text; put it in double quotes"),
    "a set": ({"title": Raw("title: !!set {a, b}")}, "`title` is not read as text; put it in double quotes"),
    "a comment line": ({"status": Raw('# a note for writers\nstatus: "active"')}, None),
    "a comment after quotes": ({"status": Raw('status: "active" # until the next release')}, None),
    "a field the kit does not know": ({"owner": "Ada Baker", "type": "reference", "reviewed": Raw("reviewed: yes # by Ada\nreviewed: no\nnotes: two\n  lines\nlinks: {a: b}")}, None),
}


@pytest.mark.parametrize("case", TRICKY)
def test_what_is_typed_gets_the_expected_verdict(tmp_path, write, case):
    front, said = TRICKY[case]
    write("working-hours.md", "key-idea", front=front)
    problems, _ = checks.check_folder(tmp_path)
    lines = [str(problem) for problem in problems]
    if said is None:
        assert lines == []
    else:
        assert len(lines) == 1 and said in lines[0], lines
        assert lines[0].startswith("working-hours.md:") and "[front-matter]" in lines[0]


def test_what_is_read_is_what_was_meant(tmp_path, write):
    write("working-hours.md", "key-idea", front=TRICKY["single quotes"][0] | TRICKY["double quotes"][0] | TRICKY["a list"][0])
    page = checks.load(tmp_path, tmp_path / "working-hours.md")
    assert page.front.fields["summary"] == "Orders by state: waiting, baking, ready"
    assert page.front.fields["title"] == "The shop's hours"
    assert page.front.fields["audience"] == ["shop managers", "bakers"]
    assert frontmatter.as_list("a.md, b.md ,") == frontmatter.as_list(["a.md", " b.md"]) == ["a.md", "b.md"]


def test_a_problem_names_the_line_it_is_on(tmp_path, write):
    write("working-hours.md", "key-idea", front={"status": "final"})
    problems, _ = checks.check_folder(tmp_path)
    assert [problem.line for problem in problems] == [6]  # --- is line 1, status the fifth field


def test_no_front_matter(tmp_path, write):
    write("open-orders.md", text="# Open orders\n\n## For maintainers\n")
    problems, _ = checks.check_folder(tmp_path)
    assert [str(p) for p in problems] == ["open-orders.md:1: [front-matter] the page has no front matter; start it from the kit's template for its kind"]


def test_front_matter_never_closed_or_holding_no_fields(tmp_path, write):
    write("never-closed.md", text="---\ntitle: Open orders\n\n# Open orders\n\n## For maintainers\n")
    write("no-fields.md", text="---\njust some words\n---\n# Open orders\n\n## For maintainers\n")
    lines = [str(p) for p in checks.check_folder(tmp_path)[0] if p.check == "front-matter"]
    assert any(line.startswith("never-closed.md:") and "never closed" in line for line in lines)
    assert any(line.startswith("no-fields.md:") and "holds no `key: value` lines" in line for line in lines)


def test_a_page_that_starts_with_a_byte_order_mark_is_read(tmp_path):
    (tmp_path / "working-hours.md").write_bytes(b"\xef\xbb\xbf" + page_text("key-idea").encode())
    assert checks.check_folder(tmp_path) == ([], 1)


@pytest.mark.parametrize("field", ["title", "summary", "kind", "audience", "status", "updated"])
def test_a_missing_field_every_page_needs(tmp_path, write, field):
    write("working-hours.md", "key-idea", drop=(field,))
    lines = [str(p) for p in checks.check_folder(tmp_path)[0] if p.check == "front-matter"]
    assert len(lines) == 1 and f"`{field}` is missing" in lines[0]


@pytest.mark.parametrize("field", ["appears_in", "since"])
def test_an_insight_guide_needs_two_more_fields(tmp_path, write, field):
    write("open-orders.md", "insight-guide", drop=(field,))
    lines = [str(p) for p in checks.check_folder(tmp_path)[0]]
    assert len(lines) == 1 and f"`{field}` is missing" in lines[0]
    write("open-orders.md", "key-idea", drop=(field,))
    assert checks.check_folder(tmp_path)[0] == []


def test_a_page_with_no_kind_is_not_asked_for_an_insight_guides_fields(tmp_path, write):
    write("open-orders.md", "key-idea", drop=("kind",))
    lines = [str(p) for p in checks.check_folder(tmp_path)[0] if p.check == "front-matter"]
    assert len(lines) == 1 and "`kind` is missing" in lines[0]


def test_a_field_the_kit_does_not_know_may_hold_what_yaml_cannot_read_as_a_value(tmp_path, write):
    write("working-hours.md", "key-idea", front={"reviewed": Raw("reviewed: 2030-02-30")})
    assert checks.check_folder(tmp_path)[0] == []


def test_front_matter_nested_too_deep_is_a_problem_not_a_crash(tmp_path, write):
    deep = "[" * 3000 + "]" * 3000
    write("working-hours.md", "key-idea", front={"title": Raw(f"title: {deep}")})
    lines = [str(p) for p in checks.check_folder(tmp_path)[0]]
    assert len(lines) == 1 and "[front-matter]" in lines[0] and ("nested too deep" in lines[0] or "`title`" in lines[0])


def test_the_schema_is_read_once():
    assert checks.schema() is checks.schema()


# --- the kit and its schema say the same thing ------------------------------------------


def test_the_schema_uses_only_the_words_the_kit_reads():
    schema = checks.schema()
    assert set(schema) <= checks.SCHEMA_WORDS["top"]
    for rule in schema["properties"].values():
        assert set(rule) <= checks.SCHEMA_WORDS["property"]
        if "items" in rule:
            assert rule["items"] == {"type": "string", "minLength": 1}
    for extra in schema["allOf"]:
        assert set(extra) == checks.SCHEMA_WORDS["rule"]
        assert set(extra["if"]) <= checks.SCHEMA_WORDS["if"] and set(extra["then"]) <= checks.SCHEMA_WORDS["then"]
        assert set(extra["if"]["properties"]) <= set(extra["if"]["required"])
    assert tuple(schema["properties"]["kind"]["enum"]) == kinds.KINDS
    assert schema["$id"].startswith("https://github.com/CodeGenX/ION-Shared/")


def test_the_schema_is_a_valid_json_schema():
    jsonschema.Draft202012Validator.check_schema(checks.schema())


def _schema_accepts(front_text: str) -> bool | None:
    """What a full JSON Schema reader says about a front matter block; None when YAML
    cannot read the block at all."""
    try:
        data = yaml.safe_load(front_text)
    except (yaml.YAMLError, ValueError):
        return None
    return jsonschema.Draft202012Validator(checks.schema()).is_valid(data)


@pytest.mark.parametrize("kind", kinds.KINDS)
def test_a_full_json_schema_reader_accepts_the_kits_good_pages(kind):
    assert _schema_accepts(front_of(page_text(kind))) is True
    full = {**FRONT[kind], "appears_in": ["morning summary", "weekly summary"], "since": "release 4", "related": "open-orders.md"}
    assert _schema_accepts(front_of(page_text(kind, front=full))) is True


# The cases where YAML reads the block but what was typed is lost on the way (a comment, a
# value run together): only the kit, which sees the typing, can catch these.
ONLY_THE_KIT_SEES = {
    "space then hash",
    "mixed list indentation",
    "value on two lines",
    "a field twice",
    "no such day, in quotes",
    "only spaces",
    "only a comma",
    "placeholder left in quotes",
    "placeholder left in a list",
    "placeholder left among values",
}


@pytest.mark.parametrize("case", TRICKY)
def test_the_kit_and_a_full_json_schema_reader_agree(case):
    front, said = TRICKY[case]
    accepted = _schema_accepts(front_of(page_text("key-idea", front=front)))
    if accepted is None:
        assert said is not None  # YAML cannot read it, and the kit says so
    elif case in ONLY_THE_KIT_SEES:
        assert said is not None
    else:
        assert accepted is (said is None)


@pytest.mark.parametrize("kind", kinds.KINDS)
@pytest.mark.parametrize("field", ["title", "summary", "kind", "audience", "status", "updated", "appears_in", "since"])
def test_the_kit_and_the_schema_agree_on_each_missing_field(tmp_path, write, kind, field):
    text = page_text("insight-guide", front={"kind": kind}, drop=(field,))
    write("open-orders.md", text=text)
    kit_accepts = not [p for p in checks.check_folder(tmp_path)[0] if p.check == "front-matter"]
    assert kit_accepts is _schema_accepts(front_of(text))
