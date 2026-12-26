"""The four kinds of help page: each one's template and the sections it must have."""

from importlib.resources import files

MAINTAINERS = "For maintainers"

# The sections a page of each kind must have. A page may add sections of its own.
# The last section of every page is MAINTAINERS, which the help site leaves out.
REQUIRED_SECTIONS: dict[str, tuple[str, ...]] = {
    "insight-guide": (
        "Questions it answers",
        "Where you see it",
        "How to read it",
        "How it is worked out",
        "A worked example",
        "What can throw it off",
        "What to do with it",
        "Related",
        MAINTAINERS,
    ),
    "key-idea": ("Related", MAINTAINERS),
    "how-to": ("Steps", "Related", MAINTAINERS),
    "reference": (MAINTAINERS,),
}

KINDS = tuple(REQUIRED_SECTIONS)


def template(kind: str) -> str:
    """The text a new page of this kind starts from."""
    if kind not in REQUIRED_SECTIONS:
        raise KeyError(kind)
    return files("shared_help_kit").joinpath("templates", f"{kind}.md").read_text(encoding="utf-8")
