# Change log: the help kit

The kit's versions, newest first. A change that breaks a help repo using the kit raises the first number. Each version is tagged `help-kit-v<version>`.

## 0.1.0 (2026-12-26)

The first version.

- **Page format:** four kinds of page (Insight Guide, Key Idea, How-to, Reference), each ending with a For maintainers section the help site leaves out.
- **Templates:** one per kind of page, printed by `shared-help-kit template <kind>`.
- **Front matter schema:** `front-matter.schema.json`, a JSON Schema for the fields at the top of a page. The front matter is read as YAML with PyYAML 6, and every field is held to text: a value YAML would read as a date, a number, yes or no, or nothing is reported with the fix.
- **Page checks:** `shared-help-kit check <pages folder> [--measures file] [--exclude glob]...` with six checks: `front-matter`, `file-name`, `sections`, `links`, `examples` and `measures`.
- **Not in this version:** the site theme and build. The `site/` folder holds a note until the site generator is picked.
