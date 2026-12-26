"""The command line: what it prints and how it exits."""

import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from shared_help_kit import __version__, checks, cli, kinds
from shared_help_kit.cli import main

COMMAND = Path(sys.executable).parent / "shared-help-kit"  # the command the package installs


def test_check_passes_on_a_good_folder(good_folder, capsys):
    assert main(["check", str(good_folder)]) == 0
    assert capsys.readouterr().out == "No problems found, 4 pages checked.\n"


def test_check_passes_with_a_measures_file(good_folder, tmp_path, capsys):
    measures = tmp_path / "measures.txt"
    measures.write_text("open-orders\n", encoding="utf-8")
    assert main(["check", str(good_folder), "--measures", str(measures)]) == 0


def test_check_fails_with_one_plain_line_per_problem(good_folder, write, tmp_path, capsys):
    write("ideas/working-hours.md", "key-idea", front={"status": "final"})
    measures = tmp_path / "measures.txt"
    measures.write_text("open-orders\nlate-orders\n", encoding="utf-8")
    assert main(["check", str(good_folder), "--measures", str(measures)]) == 1
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out.splitlines() == [
        'ideas/working-hours.md:6: [front-matter] `status` is "final"; it must be one of: draft, active',
        '[measures] the measure "late-orders" has no Insight Guide; add a page named late-orders.md with `kind: insight-guide`',
        "2 problems found, 4 pages checked.",
    ]


def test_exclude_may_be_given_more_than_once(good_folder, capsys):
    (good_folder / "CHANGELOG.md").write_text("# Change log\n", encoding="utf-8")
    (good_folder / "LICENSE.md").write_text("Words.\n", encoding="utf-8")
    assert main(["check", str(good_folder)]) == 1
    capsys.readouterr()
    assert main(["check", str(good_folder), "--exclude", "CHANGELOG.md", "--exclude", "LICENSE.md"]) == 0
    assert capsys.readouterr().out == "No problems found, 4 pages checked.\n"


@pytest.mark.parametrize("problem", ["no folder", "no pages", "no pages but a measures file", "all pages left out", "no measures file", "empty measures name", "bad measures file", "measures file with nothing in it"])
def test_check_exits_2_when_it_cannot_run(good_folder, tmp_path, capsys, problem):
    empty = tmp_path / "empty"
    empty.mkdir()
    good = tmp_path / "good.txt"
    good.write_text("open-orders\n", encoding="utf-8")
    bad = tmp_path / "bad.txt"
    bad.write_text("Late Orders\n", encoding="utf-8")
    nothing = tmp_path / "nothing.txt"
    nothing.write_text("# no measures yet\n", encoding="utf-8")
    args = {
        "no folder": ["check", str(tmp_path / "nowhere")],
        "no pages": ["check", str(empty)],
        "no pages but a measures file": ["check", str(empty), "--measures", str(good)],
        "all pages left out": ["check", str(good_folder), "--exclude", "*"],
        "no measures file": ["check", str(good_folder), "--measures", str(tmp_path / "nowhere.txt")],
        "empty measures name": ["check", str(good_folder), "--measures", ""],
        "bad measures file": ["check", str(good_folder), "--measures", str(bad)],
        "measures file with nothing in it": ["check", str(good_folder), "--measures", str(nothing)],
    }[problem]
    assert main(args) == 2
    captured = capsys.readouterr()
    assert captured.err.startswith("shared-help-kit: ") and "No problems found" not in captured.out
    assert "  " not in captured.err and captured.err.count("\n") == 1
    if problem == "empty measures name":
        assert captured.err == "shared-help-kit: --measures needs the name of a file\n"


def test_a_fault_in_the_kit_exits_2_never_1(good_folder, capsys, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("something the kit did not expect")

    monkeypatch.setattr(checks, "check_folder", broken)
    assert main(["check", str(good_folder)]) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == "shared-help-kit: stopped by a fault in the kit itself (RuntimeError); no result\n"


def test_a_reader_that_stops_early_ends_the_command_quietly(good_folder, write):
    for number in range(200):
        write(f"ideas/idea-{number}.md", "key-idea", front={"status": "final"})
    running = subprocess.Popen([COMMAND, "check", str(good_folder)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    running.stdout.close()  # the reader leaves before the first line, as `| head -0` would
    errors = running.stderr.read()
    assert running.wait() == 141 and errors == ""


@pytest.mark.parametrize("kind", kinds.KINDS)
def test_template_prints_the_kit_template(kind, capsys):
    assert main(["template", kind]) == 0
    out = capsys.readouterr().out
    assert out == kinds.template(kind)
    assert f"kind: {kind}\n" in out and out.rstrip().endswith("The help site leaves this section out.}")


def test_an_unknown_kind_or_no_command_is_a_usage_error(capsys):
    for args in (["template", "poster"], []):
        with pytest.raises(SystemExit) as stopped:
            main(args)
        assert stopped.value.code == 2


def test_the_version_is_the_one_in_pyproject():
    project = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert __version__ == project["version"]
    assert project["scripts"]["shared-help-kit"] == f"{cli.__name__}:main"


def test_the_installed_command_runs(good_folder, write):
    assert COMMAND.is_file(), "the package is not installed in this environment"
    done = subprocess.run([COMMAND, "check", str(good_folder)], capture_output=True, text=True)
    assert (done.returncode, done.stdout, done.stderr) == (0, "No problems found, 4 pages checked.\n", "")
    done = subprocess.run([COMMAND, "--version"], capture_output=True, text=True)
    assert done.stdout.strip() == f"shared-help-kit {__version__}"
    write("ideas/working-hours.md", "key-idea", front={"status": "final"})
    done = subprocess.run([COMMAND, "check", str(good_folder)], capture_output=True, text=True)
    assert done.returncode == 1 and done.stdout.endswith("1 problem found, 4 pages checked.\n")
    done = subprocess.run([sys.executable, "-m", "shared_help_kit", "template", "how-to"], capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout == kinds.template("how-to")
