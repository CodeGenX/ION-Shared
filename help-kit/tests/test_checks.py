"""The page checks other than the front matter, passing and failing, on made-up pages."""

import os
import re
import time

import pytest

from conftest import front_of, page_text
from shared_help_kit import checks, kinds

# Things that would read as real are built here, never typed, so this file holds none itself.
FIVE = "4" * 5
SEVEN = "4" * 7
REAL_LOOKING = "bakery-site" + ".com"


def run(folder, measures=None, exclude=()):
    return checks.check_folder(folder, measures, exclude)[0]


def only(problems, check):
    return [str(problem) for problem in problems if problem.check == check]


def with_line(kind, line):
    return page_text(kind).replace("## Related\n", f"## Related\n\n{line}\n", 1)


def test_a_good_folder_has_no_problems(good_folder):
    problems, pages = checks.check_folder(good_folder)
    assert problems == []
    assert pages == 4  # the README is not a help page


@pytest.mark.parametrize("kind", kinds.KINDS)
def test_a_page_started_from_each_template_passes_once_filled_in(tmp_path, write, kind):
    write(f"{kind}-page.md", kind)
    assert run(tmp_path) == []


@pytest.mark.parametrize("kind", kinds.KINDS)
def test_a_template_left_as_it_is_fails(tmp_path, write, kind):
    write("new-page.md", text=kinds.template(kind))
    problems = run(tmp_path)
    assert any("`title` still holds the template's placeholder text" in line for line in only(problems, "front-matter"))
    assert any("`updated`" in line and "2030-01-31" in line for line in only(problems, "front-matter"))
    assert any("the title still holds" in line for line in only(problems, "sections"))
    assert sum("write the section or remove the line" in line for line in only(problems, "sections")) >= 3
    assert {problem.check for problem in problems} == {"front-matter", "sections"}


@pytest.mark.parametrize("kind", kinds.KINDS)
def test_each_templates_front_matter_has_every_field_its_kind_needs(kind):
    import yaml

    fields = yaml.safe_load(front_of(kinds.template(kind)))
    schema = checks.schema()
    needed = set(schema["required"])
    if kind == "insight-guide":
        needed |= set(schema["allOf"][0]["then"]["required"])
    assert needed <= set(fields)
    assert fields["kind"] == kind and fields["status"] == "draft"
    assert all(isinstance(value, str) for value in fields.values())  # every value is quoted where it must be


@pytest.mark.parametrize("kind", kinds.KINDS)
def test_every_placeholder_in_a_template_has_the_shape_the_checks_look_for(tmp_path, write, kind):
    template = kinds.template(kind)
    in_braces = [line for line in template.splitlines() if "{" in line]
    assert len(in_braces) >= 8
    for line in in_braces:
        text = re.search(r"\{.*\}", line).group(0)
        assert checks._PLACEHOLDER.match(text), line
    # and a page that keeps any one of them fails
    for line in template.split("---\n", 2)[2].splitlines():
        if line.startswith("{"):
            write("a-page.md", text=page_text(kind).replace("## Related\n", f"## Related\n\n{line}\n", 1))
            assert len(only(run(tmp_path), "sections")) == 1


@pytest.mark.parametrize("line", ["{{< note >}}", "{: .note }", "{% include hours.md %}", "{#working-hours}", "{x}", "{}"])
def test_braces_other_tools_use_are_not_placeholders(tmp_path, write, line):
    write("working-hours.md", text=with_line("key-idea", line))
    assert run(tmp_path) == []


# A long, odd line must not make a check slow: each of these once took seconds or could.
LONG = 20000
SLOW_LINES = {
    "a heading, spaces, a letter": "## Notes" + " " * LONG + "x",
    "a heading and closing marks": "## Notes " + "# " * (LONG // 2) + "x",
    "a link, spaces, no end": "[a](" + " " * LONG + "x",
    "a link, a target, spaces": "[a](b" + " " * LONG + '"',
    "open brackets": "[" * LONG,
    "open double brackets": "[[a" * (LONG // 3),
    "nested link text": "[a[b]" * (LONG // 5),
    "letters with no at sign": "a" * LONG,
    "at signs": "@" * LONG,
    "names and at signs": "a@" * (LONG // 2),
    "a long mail host": "a@" + "b." * (LONG // 2),
    "backticks": "` `` " * (LONG // 5),
    "backtick runs of every length": " ".join("`" * n for n in range(1, 200)),
    "html tags": "<a " * (LONG // 3),
    "html attributes": "<a " + "href " * (LONG // 5),
    "comments": "<!---->" * (LONG // 7),
    "comment starts": "<!--" * (LONG // 4) + "-->",
    "code and comments": "`a` <!---->" * (LONG // 11),
    "comments and one backtick": "`" + "<!---->" * (LONG // 7),
    "digits and points": "1." * (LONG // 2),
    "underline marks": "=" * LONG + " x",
    "web address starts": "http://" * (LONG // 7),
}


@pytest.mark.parametrize("case", SLOW_LINES)
def test_a_long_odd_line_is_read_in_well_under_a_second(tmp_path, write, case):
    write("working-hours.md", text=with_line("key-idea", SLOW_LINES[case]))
    started = time.perf_counter()
    checks.check_folder(tmp_path)
    assert time.perf_counter() - started < 1.0


# --- one page that fails each check, and only that check --------------------------------

BAD = {
    "front-matter": lambda write: write("working-hours.md", "key-idea", front={"status": "final"}),
    "file-name": lambda write: write("Working_Hours.md", "key-idea"),
    "sections": lambda write: write("working-hours.md", text=page_text("key-idea").replace("## Related\n", "")),
    "links": lambda write: write("working-hours.md", text=with_line("key-idea", "See [the oven](missing-page.md).")),
    "examples": lambda write: write("working-hours.md", text=with_line("key-idea", f"Order {FIVE} waited longest.")),
    "measures": lambda write: write("late-orders.md", "insight-guide"),
}


def test_every_check_has_a_page_that_fails_it():
    assert set(BAD) == set(checks.CHECKS)


@pytest.mark.parametrize("check", checks.CHECKS)
def test_a_bad_page_fails_its_check_and_no_other(tmp_path, write, check):
    write("open-orders.md", "insight-guide")
    assert run(tmp_path, ["open-orders"]) == []
    BAD[check](write)
    problems = run(tmp_path, ["open-orders"])
    assert problems and {problem.check for problem in problems} == {check}


# --- file-name ------------------------------------------------------------------------


@pytest.mark.parametrize("name", ["Open Orders.md", "open_orders.md", "OpenOrders.md", "open-orders.MD", "open-orders.Md"])
def test_a_file_name_that_is_not_lowercase_words_and_hyphens(tmp_path, write, name):
    write(name, "key-idea")
    problems, pages = checks.check_folder(tmp_path)
    assert pages == 1 and len(only(problems, "file-name")) == 1


def test_a_folder_name_is_held_to_the_same_rule_once_per_folder(tmp_path, write):
    write("How To/open-orders.md", "how-to")
    write("How To/late-orders.md", "how-to")
    write("how-to/Old_Pages/print-it.md", "how-to")
    assert only(run(tmp_path), "file-name") == [
        "How To/: [file-name] the folder name must be lowercase words joined by hyphens, such as how-to",
        "how-to/Old_Pages/: [file-name] the folder name must be lowercase words joined by hyphens, such as how-to",
    ]


# --- sections -------------------------------------------------------------------------


@pytest.mark.parametrize("kind", kinds.KINDS)
def test_each_template_holds_the_sections_its_kind_needs(kind):
    template = kinds.template(kind)
    for section in kinds.REQUIRED_SECTIONS[kind]:
        assert f"\n## {section}\n" in template
    assert template.rstrip().rsplit("\n## ", 1)[1].startswith(kinds.MAINTAINERS)


@pytest.mark.parametrize("kind", kinds.KINDS)
def test_each_missing_section_is_named(tmp_path, write, kind):
    for section in kinds.REQUIRED_SECTIONS[kind]:
        write("a-page.md", text=page_text(kind).replace(f"## {section}\n", ""))
        assert f'a-page.md: [sections] the section "## {section}" is missing' in only(run(tmp_path), "sections")


def test_a_page_may_add_sections_of_its_own(tmp_path, write):
    text = page_text("key-idea").replace("## Related", "## Short visits\n\nA few minutes.\n\n## Related")
    write("working-hours.md", text=text)
    assert run(tmp_path) == []


def test_for_maintainers_must_come_last(tmp_path, write):
    write("working-hours.md", text=page_text("key-idea") + "\n## One more thing\n\nWords.\n")
    lines = only(run(tmp_path), "sections")
    assert len(lines) == 1 and "must be the last section" in lines[0]


def test_for_maintainers_must_be_written_exactly(tmp_path, write):
    write("working-hours.md", text=page_text("key-idea").replace("## For maintainers", "## For Maintainers"))
    lines = only(run(tmp_path), "sections")
    assert len(lines) == 1 and 'the heading "## For Maintainers" must be written exactly "## For maintainers"' in lines[0]


def test_no_title_two_titles_and_a_section_twice(tmp_path, write):
    write("no-title.md", text=page_text("key-idea").replace("# Working hours\n", ""))
    write("two-titles.md", text=page_text("key-idea").replace("## What it is", "# Another title"))
    write("twice.md", text=page_text("key-idea").replace("## What it is", "## Examples"))
    lines = only(run(tmp_path), "sections")
    assert any(line.startswith("no-title.md: ") and "has no title" in line for line in lines)
    assert any(line.startswith("two-titles.md:") and "a second title" in line for line in lines)
    assert any(line.startswith("twice.md:") and "appears twice" in line for line in lines)
    assert len(lines) == 3


def test_closing_marks_after_a_heading_are_not_part_of_its_name(tmp_path, write):
    text = page_text("key-idea").replace("## Related\n", "## Related ##   \n").replace("## For maintainers\n", "## For maintainers #\n")
    write("working-hours.md", text=text)
    assert run(tmp_path) == []
    # a # that is part of the last word stays
    write("working-hours.md", text=page_text("key-idea").replace("## Related\n", "## Related#\n"))
    assert only(run(tmp_path), "sections") == ['working-hours.md: [sections] the section "## Related" is missing']


def test_underlined_titles_and_sections_count(tmp_path, write):
    text = page_text("key-idea").replace("# Working hours\n", "Working hours\n=============\n").replace("## Related\n", "Related\n-------\n")
    write("working-hours.md", text=text)
    assert run(tmp_path) == []
    write("working-hours.md", text=text.replace("## What it is\n", "Another title\n===\n"))
    lines = only(run(tmp_path), "sections")
    assert len(lines) == 1 and 'a second title, "Another title"' in lines[0]


@pytest.mark.parametrize(
    "block",
    [
        "```text\n# not a title\n## For maintainers\n{not a placeholder}\n[x](missing.md)\n```",
        "~~~\n# not a title\n```\n## For maintainers\n~~~",
        "````markdown\n```\n# not a title\n```\n## For maintainers\n````",
        "```\n# not a title\n``` not the end, it has words after it\n## For maintainers\n```",
        "<!-- # not a title [x](missing.md) -->",
        "<!--\n# not a title\n## For maintainers\n[x](missing.md)\n-->",
        "Write `<!--` to start a comment and `-->` to end one.\n\nStill page text, [a link](working-hours.md).",
        "<!-- a `backtick in a comment --> and `code` after it.",
    ],
)
def test_code_blocks_and_comments_are_not_read_as_page_text(tmp_path, write, block):
    write("working-hours.md", text=page_text("key-idea").replace("## Related", f"{block}\n\n## Related"))
    assert run(tmp_path) == []


def test_a_comment_mark_inside_code_does_not_hide_the_rest_of_the_page(tmp_path, write):
    block = "Write `<!--` to start a comment.\n\nSee [the oven](missing-page.md)."
    write("working-hours.md", text=page_text("key-idea").replace("## Related", f"{block}\n\n## Related"))
    assert len(only(run(tmp_path), "links")) == 1


def test_a_code_block_ends_where_it_ends(tmp_path, write):
    block = "```text\nsome code\n```\n\n# A second title\n"
    write("working-hours.md", text=page_text("key-idea").replace("## Related", f"{block}\n## Related"))
    assert len(only(run(tmp_path), "sections")) == 1


# --- links ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "See [working hours](other-page.md).",
        "See [working hours](./other-page.md) and [again](<other-page.md>).",
        'See [working hours](other-page.md "The hours") and ![a picture](pictures/oven.png).',
        "See [working hours][hours].\n\n[hours]: other-page.md",
        "See [the [late] orders](other-page.md) and [the picture](pictures/oven(1).png).",
        "See [![the oven](pictures/oven.png)](other-page.md).",
        'See <a href="other-page.md">the page</a> and <img src="pictures/oven.png" alt="the oven">.',
        "A link in code is not a link: `[x](missing.md)` and ``[[x]] and `[y](missing.md)` `` too.",
    ],
)
def test_links_that_are_allowed(tmp_path, write, line):
    write("other-page.md", "how-to")
    (tmp_path / "pictures").mkdir()
    (tmp_path / "pictures" / "oven.png").write_bytes(b"made up")
    (tmp_path / "pictures" / "oven(1).png").write_bytes(b"made up")
    write("working-hours.md", text=with_line("key-idea", line))
    assert run(tmp_path) == []


@pytest.mark.parametrize(
    "line, said",
    [
        ("See [[working hours]].", "is a wikilink"),
        ("See [the site](https://example.com/help).", "a help page links only to other help pages"),
        ("See <https://example.com/help>.", "a help page links only to other help pages"),
        ("Write to [the desk](mailto:desk@example.com).", "a help page links only to other help pages"),
        ("See [above](#what-it-is).", "links to a heading"),
        ("See [hours](other-page.md#steps).", "links to a place inside a file"),
        ("See [hours](/ideas/other-page.md).", "is not a relative path"),
        ("See [hours](missing-page.md).", '"missing-page.md" does not exist'),
        ("See [the [late] orders](missing-page.md).", '"missing-page.md" does not exist'),
        ("See [the picture](pictures/oven(2).png).", '"pictures/oven(2).png" does not exist'),
        ("See [![the oven](pictures/missing.png)](other-page.md).", '"pictures/missing.png" does not exist'),
        ('See <a href="missing-page.md">the page</a>.', '"missing-page.md" does not exist'),
        ("See <img src='pictures/missing.png'>.", '"pictures/missing.png" does not exist'),
        ("See [the pictures](pictures).", "is a folder"),
        ("See [the notes](../outside.md).", "leaves the help folder"),
        ("See [hours][h].\n\n[h]: missing-page.md", '"missing-page.md" does not exist'),
        ("See [nothing]().", "a link with no target"),
        ("See [hours](Other-Page.md).", 'does not match the name on disk, "other-page.md"'),
        ("See [the oven](Pictures/oven.png).", 'does not match the name on disk, "pictures"'),
        ("See [the notes](README.md).", "is not a help page"),
        ("See [a draft](.drafts/rough-notes.md).", "is not a help page"),
        ("See [hours](other-page.md%00).", "is an unusable link"),
        ("See [hours](" + "a" * 300 + "/" + "b" * 300 + ".md).", "does not exist"),
    ],
)
def test_links_that_are_not_allowed(tmp_path, write, line, said):
    help_folder = tmp_path / "help"
    (help_folder / "pictures").mkdir(parents=True)
    (help_folder / "pictures" / "oven.png").write_bytes(b"made up")
    (tmp_path / "outside.md").write_text("Outside the help folder.\n", encoding="utf-8")
    (help_folder / "README.md").write_text("For writers.\n", encoding="utf-8")
    write("help/.drafts/rough-notes.md", "how-to")
    write("help/other-page.md", "how-to")
    write("help/working-hours.md", text=with_line("key-idea", line))
    lines = only(run(help_folder), "links")
    assert len(lines) == 1 and said in lines[0], lines
    assert lines[0].startswith("working-hours.md:")
    assert run(help_folder) == [p for p in run(help_folder) if p.check == "links"]


def test_related_paths_are_checked_like_links(tmp_path, write):
    write("other-page.md", "how-to")
    write("working-hours.md", "key-idea", front={"related": "other-page.md, missing-page.md, other-page.md#steps"})
    lines = only(run(tmp_path), "links")
    assert len(lines) == 2
    assert all("`related`:" in line for line in lines)
    write("working-hours.md", "key-idea", front={"related": ["other-page.md", "Other-page.md"]})
    lines = only(run(tmp_path), "links")
    assert len(lines) == 1 and "does not match the name on disk" in lines[0]


def test_a_page_that_is_a_link_to_a_file_outside_the_folder_is_never_read(tmp_path, write):
    help_folder = tmp_path / "help"
    write("help/working-hours.md", "key-idea")
    secret = tmp_path / "outside.md"
    secret.write_text(f"not a page: order {FIVE}, [[wikilink]]\n", encoding="utf-8")
    os.symlink(secret, help_folder / "sneaky.md")
    problems, pages = checks.check_folder(help_folder)
    assert [str(p) for p in problems] == ["sneaky.md: [links] this file is a link on disk that leads outside the help folder; it was not read"]
    assert pages == 1


def test_a_page_that_is_a_link_to_nowhere_is_reported(tmp_path, write):
    write("working-hours.md", "key-idea")
    os.symlink(tmp_path / "gone.md", tmp_path / "left-behind.md")
    problems, pages = checks.check_folder(tmp_path)
    assert [str(p) for p in problems] == ["left-behind.md: [links] this file is a link on disk to a file that does not exist; it was not read"]
    assert pages == 1


@pytest.mark.skipif(os.geteuid() == 0, reason="an administrator can open every folder")
def test_a_folder_that_cannot_be_opened_is_reported(tmp_path, write):
    write("working-hours.md", "key-idea")
    write("locked/late-orders.md", "how-to")
    os.chmod(tmp_path / "locked", 0)
    try:
        problems, pages = checks.check_folder(tmp_path)
    finally:
        os.chmod(tmp_path / "locked", 0o755)
    assert [str(p) for p in problems] == ["locked/: [front-matter] this folder could not be opened, so the pages in it were not checked"]
    assert pages == 1


@pytest.mark.skipif(os.geteuid() == 0, reason="an administrator can read every file")
def test_a_page_that_cannot_be_read_is_reported(tmp_path, write):
    write("working-hours.md", "key-idea")
    locked = write("late-orders.md", "how-to")
    os.chmod(locked, 0)
    try:
        problems, pages = checks.check_folder(tmp_path)
    finally:
        os.chmod(locked, 0o644)
    assert [str(p) for p in problems] == ["late-orders.md: [front-matter] the file could not be read"] and pages == 2


def test_a_link_through_a_folder_that_leads_outside_is_refused(tmp_path, write):
    help_folder = tmp_path / "help"
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "oven.png").write_bytes(b"made up")
    write("help/working-hours.md", text=with_line("key-idea", "See ![the oven](shared/oven.png)."))
    os.symlink(tmp_path / "elsewhere", help_folder / "shared")
    lines = only(run(help_folder), "links")
    assert len(lines) == 1 and "leaves the help folder" in lines[0]


# --- examples -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "Order 12 was placed on 2030-01-31 and took 1,250 seconds, or 1,250,000 crumbs.",
        "Write to ada@example.com or desk@bakery.example or oven@localhost.",
        "The made-up shop is at https://shop.example.org/orders in every example.",
        "Or at www.example.com, http://localhost:8000, https://bakery.test and https://oven.invalid/x.",
        f"The total was {FIVE}.75 and the share 0.{FIVE}, or 12.{FIVE} in all.",
        "The picture is logo@2x.png, the package is baker@1.2.3 and the file is notes@home.md.",
        "The page runs at http://127.0.0.1:8000/ and at http://[::1]:8000/ on your own computer.",
        "A word with an at sign, such as @ada or ada@ or a@b, is not mail.",
    ],
)
def test_made_up_examples_pass(tmp_path, write, line):
    write("working-hours.md", text=with_line("key-idea", line))
    assert only(run(tmp_path), "examples") == []


@pytest.mark.parametrize(
    "line, said",
    [
        (f"Order {FIVE} waited longest.", f"{FIVE} is a number of five or more digits"),
        (f"```text\norder {SEVEN}\n```", f"{SEVEN} is a number of five or more digits"),
        (f"| 12,{FIVE},waiting |", f"{FIVE} is a number of five or more digits"),
        (f"Order No.{FIVE} waited longest.", f"{FIVE} is a number of five or more digits"),
        (f"Build v1.{FIVE} baked it.", f"{FIVE} is a number of five or more digits"),
        (f"Build 1.2.{FIVE} baked it.", f"{FIVE} is a number of five or more digits"),
        (f"Read more at (https://{REAL_LOOKING}/orders).", f"https://{REAL_LOOKING}/orders reads as a real web address"),
        ("Read more at http://[2001:db8::1]:8000/orders today.", "http://[2001:db8::1]:8000/orders reads as a real web address"),
        (f"Write to ada.baker+orders@mail.{REAL_LOOKING}, please.", f"ada.baker+orders@mail.{REAL_LOOKING} reads as a real mail address"),
        (f"<!-- order {FIVE} -->", f"{FIVE} is a number of five or more digits"),
        (f"Write to ada@{REAL_LOOKING}.", "reads as a real mail address"),
        (f"Read more at https://{REAL_LOOKING}/orders today.", "reads as a real web address"),
        (f"Read more at www.{REAL_LOOKING}.", "reads as a real web address"),
        (f"Read more at http://example.com.{REAL_LOOKING}/orders.", "reads as a real web address"),
    ],
)
def test_examples_that_read_as_real(tmp_path, write, line, said):
    write("working-hours.md", text=with_line("key-idea", line))
    lines = only(run(tmp_path), "examples")
    assert len(lines) == 1 and said in lines[0], lines


def test_the_front_matter_is_read_for_real_looking_values_too(tmp_path, write):
    write("working-hours.md", "key-idea", front={"since": f"build {FIVE}"})
    assert len(only(run(tmp_path), "examples")) == 1


# --- measures -------------------------------------------------------------------------


def test_one_insight_guide_per_measure_passes(good_folder):
    assert run(good_folder, ["open-orders"]) == []


def test_no_measures_list_means_no_measures_check(good_folder, write):
    write("insights/late-orders.md", "insight-guide")
    assert run(good_folder) == []


def test_a_measure_with_no_guide(good_folder):
    lines = only(run(good_folder, ["open-orders", "late-orders"]), "measures")
    assert lines == ['[measures] the measure "late-orders" has no Insight Guide; add a page named late-orders.md with `kind: insight-guide`']


def test_a_page_of_another_kind_does_not_count_as_the_guide(good_folder):
    lines = only(run(good_folder, ["open-orders", "working-hours"]), "measures")
    assert len(lines) == 1 and '"working-hours" has no Insight Guide' in lines[0]


def test_a_measure_with_two_guides(good_folder, write):
    write("archive/open-orders.md", "insight-guide")
    lines = only(run(good_folder, ["open-orders"]), "measures")
    assert len(lines) == 1 and "already has an Insight Guide" in lines[0]


def test_a_guide_for_a_measure_that_is_not_listed(good_folder, write):
    write("insights/late-orders.md", "insight-guide")
    lines = only(run(good_folder, ["open-orders"]), "measures")
    assert len(lines) == 1 and lines[0].startswith("insights/late-orders.md: ") and "not in the list of measures" in lines[0]


def test_the_measures_file(tmp_path):
    path = tmp_path / "measures.txt"
    path.write_bytes(b"\xef\xbb\xbf# the bakery's measures\n\nopen-orders\nlate-orders\nopen-orders\n")
    assert checks.read_measures(path) == ["open-orders", "late-orders"]
    path.write_text("open-orders\nLate Orders\n", encoding="utf-8")
    with pytest.raises(checks.MeasuresFileError, match="measures.txt:2: this line is not a measure name"):
        checks.read_measures(path)
    path.write_text("# nothing yet\n\n", encoding="utf-8")
    with pytest.raises(checks.MeasuresFileError, match="lists no measures"):
        checks.read_measures(path)


# --- which files are pages ------------------------------------------------------------


def test_readme_files_and_dot_folders_are_not_pages(good_folder):
    (good_folder / ".drafts").mkdir()
    (good_folder / ".drafts" / "Rough Notes.md").write_text("no front matter, [[wikilink]]\n", encoding="utf-8")
    (good_folder / "insights" / "README.md").write_text("[[wikilink]]\n", encoding="utf-8")
    assert checks.check_folder(good_folder) == ([], 4)


def test_files_at_a_repo_root_are_left_out_with_exclude(good_folder):
    (good_folder / "CHANGELOG.md").write_text("# Change log\n\nNot a help page.\n", encoding="utf-8")
    (good_folder / "LICENSE.md").write_text("Not a help page.\n", encoding="utf-8")
    (good_folder / "drafts").mkdir()
    (good_folder / "drafts" / "rough-notes.md").write_text("[[wikilink]]\n", encoding="utf-8")
    problems, pages = checks.check_folder(good_folder)
    assert pages == 7 and {p.path for p in problems} == {"CHANGELOG.md", "LICENSE.md", "drafts/rough-notes.md"}
    assert checks.check_folder(good_folder, exclude=("CHANGELOG.md", "LICENSE.md", "drafts/*")) == ([], 4)
    # a pattern is matched against the path from the folder, capitals included
    assert checks.check_folder(good_folder, exclude=("changelog.md", "LICENSE.md", "drafts/*"))[1] == 5


def test_a_file_that_is_not_text_is_reported_not_raised(tmp_path, write):
    write("working-hours.md", "key-idea")
    (tmp_path / "not-text.md").write_bytes(b"\xff\xfe\x00\x00")
    problems, pages = checks.check_folder(tmp_path)
    assert [str(p) for p in problems] == ["not-text.md: [front-matter] the file is not UTF-8 text"] and pages == 2
