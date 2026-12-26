"""The kit's command line.

    shared-help-kit check <folder> [--measures file] [--exclude glob]...
    shared-help-kit template <kind>

Exit codes: 0 no problems, 1 problems found (one line each), 2 the command could not run,
141 the reader of the output closed it early.
"""

import argparse
import os
import sys
from pathlib import Path

from shared_help_kit import __version__, checks, kinds


def _check(args) -> int:
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"shared-help-kit: {folder} is not a folder", file=sys.stderr)
        return 2
    measures = None
    if args.measures is not None:
        if not args.measures.strip():
            print("shared-help-kit: --measures needs the name of a file", file=sys.stderr)
            return 2
        try:
            measures = checks.read_measures(Path(args.measures))
        except (OSError, UnicodeDecodeError) as error:
            print(f'shared-help-kit: the measures file "{args.measures}" could not be read ({type(error).__name__})', file=sys.stderr)
            return 2
        except checks.MeasuresFileError as error:
            print(f"shared-help-kit: {error}", file=sys.stderr)
            return 2
    problems, pages = checks.check_folder(folder, measures, tuple(args.exclude))
    for problem in problems:
        print(problem)
    if pages == 0:
        print(f"shared-help-kit: no help pages found under {folder}", file=sys.stderr)
        return 2
    count = f"{pages} page{'' if pages == 1 else 's'} checked"
    if problems:
        print(f"{len(problems)} problem{'' if len(problems) == 1 else 's'} found, {count}.")
        return 1
    print(f"No problems found, {count}.")
    return 0


def _template(args) -> int:
    sys.stdout.write(kinds.template(args.kind))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shared-help-kit", description="The help kit: page templates and page checks.")
    parser.add_argument("--version", action="version", version=f"shared-help-kit {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="check every help page under a folder")
    check.add_argument("folder", help="the folder that holds the help pages")
    check.add_argument("--measures", metavar="file", help="a list of measures, one per line: each must have one Insight Guide")
    check.add_argument("--exclude", metavar="glob", action="append", default=[], help="leave out the .md files whose path from the folder matches, such as CHANGELOG.md or 'drafts/*'; may be given more than once")
    check.set_defaults(run=_check)
    template = commands.add_parser("template", help="print the template a new page starts from")
    template.add_argument("kind", choices=kinds.KINDS)
    template.set_defaults(run=_template)
    args = parser.parse_args(argv)
    try:
        code = args.run(args)
        sys.stdout.flush()
        return code
    except BrokenPipeError:
        # Whoever was reading the output stopped (`... | head`). That is not a fault and not a
        # result either: leave quietly with the code a shell gives a closed pipe.
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
        return 141
    except Exception as error:  # a fault in the kit is never reported as a problem in the pages
        print(f"shared-help-kit: stopped by a fault in the kit itself ({type(error).__name__}); no result", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
