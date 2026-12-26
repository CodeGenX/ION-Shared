# The help kit

The help kit keeps every product's help in one format. A product's help is a folder of pages written in markdown; the kit says how a page is laid out, gives the page a starting point, and checks the pages before they are published.

Each product keeps its help content in a repo of its own. The kit holds no help content, only the format, and every example in it is made up.

| | |
| --- | --- |
| Package | `shared-help-kit` (import name `shared_help_kit`) |
| Version | 0.1.0, tagged `help-kit-v0.1.0`. Changes are in the [change log](CHANGELOG.md) |
| Needs | Python 3.14 and PyYAML 6 (6.0.3 or later), to read front matter the way a site generator does. The kit's own tests run on the exact version in `uv.lock` |
| Owner | CodeGenX |

## What is in the kit

| Part | Where | What it does |
| --- | --- | --- |
| The page format | This page | The four kinds of page, their front matter and their sections |
| The templates | [src/shared_help_kit/templates/](src/shared_help_kit/templates/insight-guide.md) | One per kind of page. A new page starts from one |
| The front matter schema | [front-matter.schema.json](src/shared_help_kit/front-matter.schema.json) | The fields at the top of a page, as a JSON Schema |
| The page checks | `shared-help-kit check` | Reads every page and lists what to fix |
| The site theme and build | [site/](site/README.md) | Not here yet |

## The four kinds of page

Explaining something, doing a task and looking something up are kept apart, so a reader who wants one is not made to read the others.

| Kind | `kind` value | What a page does | Sections it must have |
| --- | --- | --- | --- |
| **Insight Guide** | `insight-guide` | Explains one measure a product reports: what it tells you, how to read it, how it is worked out, what can throw it off and what to do about it | Questions it answers, Where you see it, How to read it, How it is worked out, A worked example, What can throw it off, What to do with it, Related, For maintainers |
| **Key Idea** | `key-idea` | Explains one idea several guides rely on, so it is written once | Related, For maintainers |
| **How-to** | `how-to` | One task, in numbered steps, each ending with how you know it worked | Steps, Related, For maintainers |
| **Reference** | `reference` | A list to look things up in, such as the meaning of every column | For maintainers |

A page may add sections of its own. Each template suggests the full set for its kind.

**For maintainers** is the last section of every page. It says where the page's facts come from and what decided them. The help site leaves out everything from that heading to the end of the page; the repo keeps it.

## The front matter

Every page starts with these fields, between two `---` lines:

| Field | Needed | What it holds | Example |
| --- | --- | --- | --- |
| `title` | Always | The page's name on the site, in plain words | Time to first reply |
| `summary` | Always | One sentence, shown in search results and section lists | How long a customer waits before someone answers |
| `kind` | Always | `insight-guide`, `key-idea`, `how-to` or `reference` | insight-guide |
| `audience` | Always | Who the page is written for | managers, team leads |
| `status` | Always | `draft` until what the page describes has shipped and someone who uses it has read the page, then `active` | draft |
| `updated` | Always | The day the page last changed, in double quotes | "2030-01-31" |
| `appears_in` | Insight Guides | The reports and pages that show the measure | weekly summary |
| `since` | Insight Guides | The first release that has it | release 4 |
| `related` | No | Other help pages, as paths from this page. Each must be a help page that exists | ../ideas/working-hours.md |

A product may add fields of its own. The kit leaves them alone: it says nothing about how they are written, as long as the front matter as a whole can be read.

### How a value is written

The front matter is YAML, the format site generators read. YAML changes some plain words into something else without saying so, so the rule is: **put a value in double quotes unless it is one plain word or phrase.**

| Typed | What YAML reads | Write |
| --- | --- | --- |
| `updated: 2030-01-31` | a date, not text | `updated: "2030-01-31"` |
| `since: 36` | a number | `since: "36"` |
| `title: yes` (also `no`, `on`, `off`, `true`, `false`) | yes or no | `title: "yes"` |
| `title: null` (also `~`, or nothing) | no value | `title: "null"` |
| `summary: Order #1 waits` | `Order`, the rest is a comment | `summary: "Order #1 waits"` |
| `summary: Orders by state: waiting` | nothing: the second colon stops it | `summary: "Orders by state: waiting"` |

The check names each of these, with its line. More rules:

- One `key: value` per line. Indent with spaces, never tabs.
- Inside double quotes, write `\"` for a double quote and `\\` for a backslash.
- A field with several values (`audience`, `appears_in`, `related`) is written `"a, b"`, or `[a, b]`, or as `- item` lines, each indented by the same two spaces. A list has at least one item and no empty item.
- Every field in the table above is text, so `title`, `summary`, `since` and the others never hold a bare number, date or yes/no word.

## The page checks

```sh
shared-help-kit check <pages folder> [--measures file] [--exclude glob]...
```

**Give the check a folder that holds only help pages.** Keep the pages in a folder of their own in the help repo, such as `pages/`, and check that folder:

```text
help-repo/
├── README.md          not a help page
├── CHANGELOG.md       not a help page
├── measures.txt
└── pages/             shared-help-kit check pages --measures measures.txt
    ├── insights/
    │   └── open-orders.md
    └── ideas/
        └── working-hours.md
```

The check reads every file ending in `.md` under the folder. These are never pages: a `README.md` (it is for the people who write the help), anything in a folder whose name starts with a dot, and a file that is a link on disk to somewhere outside the folder (it is reported, never read).

`--exclude` leaves out more files, for a help folder that also holds files which are not pages. It takes a pattern matched against the path from the checked folder, capitals included, where `*` stands for any run of characters. It may be given more than once:

```sh
shared-help-kit check . --exclude CHANGELOG.md --exclude LICENSE.md --exclude 'drafts/*'
```

The check prints one line per problem, page by page, and a count:

```text
ideas/working-hours.md:6: [front-matter] `status` is "final"; it must be one of: draft, active
insights/open-orders.md:31: [links] "late-orders.md" does not exist
2 problems found, 4 pages checked.
```

| Check | What it holds a page to |
| --- | --- |
| `front-matter` | The fields above: all the needed ones, each read as text, values the schema allows, a real day, nothing left from the template (a phrase in braces, such as `{who reads it}`) |
| `file-name` | The file is named in lowercase words joined by hyphens and ends in `.md` in small letters. Each folder above it, up to the checked folder, is named the same way |
| `sections` | One title, the sections its kind needs, no section twice, `## For maintainers` written exactly so and last, no template text left |
| `links` | Every link is a relative path to a file that exists inside the checked folder, spelled as it is on disk, capitals included. A link to a `.md` file must lead to a help page: not a README, a left-out file or a file in a dot folder. No wikilinks, no links to headings, no web addresses, no absolute paths. The `related` field is held to the same rule |
| `examples` | Made-up examples only: no number of five or more digits in a row (it reads as a real record's number; `1,250` and `0.33333` are fine), and no mail or web address outside the names set aside for examples |
| `measures` | Only with `--measures`: every measure in the file has one Insight Guide, and every Insight Guide explains a measure in the file |

**What counts as a link:** a markdown link or picture, a link defined on a line of its own (`[name]: path`), an `<a href>` or `<img src>` written in HTML, and an address in angle brackets. Code, in a block or between backticks, and HTML comments are not read for links or headings.

**The names set aside for examples:** `example.com`, `example.org`, `example.net` and `localhost`, anything under them (`shop.example.com`), and any name ending in `.example`, `.test`, `.invalid` or `.localhost`. The two addresses that mean "this computer", `127.0.0.1` and `::1`, are fine too. The `examples` check reads the whole file, code blocks, comments and front matter included.

**What counts as a mail address:** a name, `@`, and a host that ends in letters. `logo@2x.png` (a file) and `baker@1.2.3` (a version) are not mail.

**The measures file** is the list of measures a product reports, one per line, each written like a file name without its ending. Blank lines and lines starting with `#` are skipped, and the file must list at least one measure. A guide explains the measure its file is named after: `time-to-first-reply.md` is the guide for `time-to-first-reply`.

```text
# the measures the weekly summary shows
time-to-first-reply
open-orders
```

| Exit code | Meaning |
| --- | --- |
| 0 | No problems |
| 1 | Problems found, one line each |
| 2 | The command could not run, and there is no result: no such folder, no pages in it, a measures file it cannot use, or a fault in the kit itself |
| 141 | Whatever was reading the output stopped early (`... \| head`). No result, and nothing is printed about it |

### What the checks do not see

- Whether a name in an example belongs to a real person or customer. Each product runs its own scan for the names it must never publish.
- A link whose text and target are on different lines, and a link whose text holds brackets more than one level deep.
- Code written as an indented block (four spaces) with no fence: it is read as page text. So is a fenced block inside a quote (`> `) or indented four or more spaces inside a list item.
- A link written in HTML with no quotes around its target (`<a href=page.md>`).
- A web address written with neither `http://`, `https://` nor `www.` in front (`bakery-site.com`).
- A link written `[name][]` or `[name]` whose definition is missing: only the definitions that exist are checked.

## Start a new page

```sh
shared-help-kit template insight-guide > insights/time-to-first-reply.md
```

This prints the template for one kind of page (`insight-guide`, `key-idea`, `how-to` or `reference`) from the kit version the product has pinned. Replace every value and every line in braces, and keep the double quotes around the values. The checks refuse a page that still holds template text.

## Use the kit in a help repo

A help repo names the one kit version it uses, by tag. With uv, run this in the help repo's folder:

```sh
uv add --dev "shared-help-kit @ git+https://github.com/CodeGenX/ION-Shared@help-kit-v0.1.0#subdirectory=help-kit"
uv run shared-help-kit check pages
```

Taking a newer kit is a change to that one tag, checked like any other change. The kit is never copied into a help repo or edited there: a fix lands here first.

## Work on the kit

In this folder (`help-kit/`):

```sh
uv sync            # makes .venv and installs the kit with its test tools
uv run pytest      # runs the tests
```

The tests build made-up help pages and run every check on a page that passes and on one that fails. They also read the same pages with a full JSON Schema reader, so the kit and its schema cannot disagree. The same tests run on GitHub for every push and pull request that touches this folder.

The schema file is the one place a field's rule is written: the checks read it, so a new rule goes there first.

A release: raise `version` in `pyproject.toml`, add the version to the [change log](CHANGELOG.md), run `uv lock`, and tag the commit `help-kit-v<version>`.
