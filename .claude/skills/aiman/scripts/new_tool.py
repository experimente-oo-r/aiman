#!/usr/bin/env python3
"""Scaffold aiman/tools/<cmd>/ with stub modules following the find layout.

  new_tool.py <cmd>      creates the package, tests/test_<cmd>.py, and the pyproject package-data line
Refuses to overwrite an existing tool.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]

FILES = {
    "__init__.py": '''"""aiman plugin for {cmd}."""
import re

from aiman.core.tool import Tool

from . import fixture, rules, slots, templates


class {cls}Tool(Tool):
    name = "{cmd}"
    destructive_pattern = None   # re.compile(r"...") for commands that change or remove things

    def generate(self, seed=42):
        return templates.generate(seed)

    def validate(self, cmd):
        return fixture.validate(cmd)

    def parse(self, cmd):
        return slots.parse(cmd)

    def build(self, s):
        return slots.build(s)

    def tag(self, intent, s):
        return slots.tag(intent, s)

    def targets(self, s, intent):
        return slots.targets(s, intent)

    def assemble(self, intent, spans, classes):
        return rules.assemble(intent, spans, classes)

    # Override when a destructive command is possible:
    # def preview(self, cmd): ...   read-only command listing what would be affected
    # def refuse(self, cmd): ...    reason string to refuse outright, or None


TOOL = {cls}Tool()
''',
    "schema.json": '''{{
  "tool": "{cmd}",
  "description": "{cmd}: intent -> command via slot filling",
  "span_slots": {{}},
  "class_slots": {{}},
  "out_of_schema": []
}}
''',
    "templates.py": '''"""Generate intent -> `{cmd}` command pairs. Must be deterministic for a seed."""
import random
import re

rng = random.Random(42)
pairs = []


def add(intent, command):
    pairs.append((intent, command))


def join_intent(*parts):
    s = re.sub(r"\\s+", " ", " ".join(p for p in parts if p)).strip()
    r = rng.random()
    return s.capitalize() if r < 0.15 else s + "?" if r < 0.2 else s


# ---------------------------------------------------------------- generators
# def g_example():
#     add(join_intent("...", "..."), "{cmd} ...")

GENS = []      # [(g_example, weight), ...]


def generate(seed=42):
    rng.seed(seed)
    pairs.clear()
    for g, n in GENS:
        for _ in range(n):
            g()
    seen, out = set(), []
    for i, c in pairs:
        i = i.strip()
        if i and i.lower() not in seen:
            seen.add(i.lower())
            out.append((i, c))
    return out
''',
    "slots.py": '''"""{cmd} slots: command <-> slots, BIO tags, classifier targets."""
import shlex


def parse(cmd):
    """Command -> slots dict, or None when outside the schema."""
    t = shlex.split(cmd, posix=False)
    if not t or t[0] != "{cmd}":
        return None
    raise NotImplementedError


def build(s):
    """Rule engine: slots -> canonical command. build(parse(c)) == c for canonical c."""
    raise NotImplementedError


def tag(intent, s):
    """-> (tokens, BIO tags) marking each span slot's value in the intent."""
    toks = intent.split()
    tags = ["O"] * len(toks)
    return toks, tags


def targets(s, intent):
    """-> {{classifier: label}}; every key needs >= 2 labels across the dataset."""
    return {{}}
''',
    "rules.py": '''"""{cmd} rules: lexicons, normalisers, assemble()."""


def assemble(text, sp, c):
    """Predicted spans `sp` + classifier labels `c` -> (slots, error). Same shape as slots.parse()."""
    raise NotImplementedError
''',
    "fixture.py": '''"""Sandbox for {cmd}: validate syntax without touching the real system."""
import subprocess


def validate(cmd):
    """(ok, error). Must never run anything destructive for real."""
    return True, ""


def run(cmd):
    """Output lines used by equivalent(); keep it side-effect free."""
    return []
''',
}

TEST = '''import pytest

from aiman.core import pipeline
from aiman.tools.{cmd} import TOOL


def test_generate_is_deterministic():
    assert TOOL.generate(1) == TOOL.generate(1)


@pytest.mark.parametrize("cmd", [
    # canonical commands that must round-trip
])
def test_parse_build_roundtrip(cmd):
    assert TOOL.build(TOOL.parse(cmd)) == cmd


@pytest.fixture(scope="module")
def predictor():
    pipeline.build_dataset(TOOL)
    pipeline.train(TOOL)
    return pipeline.Predictor(TOOL)


@pytest.mark.parametrize("intent,cmd", [
    # ("plain english", "{cmd} ..."),
])
def test_end_to_end(predictor, intent, cmd):
    assert predictor.command(intent)[0] == cmd


def test_val_accuracy(predictor):
    assert pipeline.evaluate(TOOL)["acc_in_schema"] >= 0.95
'''


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r"[a-z][a-z0-9_]*", sys.argv[1]):
        sys.exit("usage: new_tool.py <cmd>   (lowercase python identifier)")
    cmd = sys.argv[1]
    cls = "".join(p.capitalize() for p in cmd.split("_"))
    pkg = ROOT / "aiman" / "tools" / cmd
    if pkg.exists():
        sys.exit(f"{pkg} already exists")
    pkg.mkdir(parents=True)
    for name, body in FILES.items():
        (pkg / name).write_text(body.format(cmd=cmd, cls=cls))
    test = ROOT / "tests" / f"test_{cmd}.py"
    if not test.exists():
        test.write_text(TEST.format(cmd=cmd))

    pp = ROOT / "pyproject.toml"
    text = pp.read_text()
    line = f'"aiman.tools.{cmd}" = ["schema.json"]'
    if line not in text:
        pp.write_text(text.rstrip("\n") + "\n" + line + "\n")
    print(f"created {pkg.relative_to(ROOT)}/ and {test.relative_to(ROOT)}; updated pyproject.toml")
    print("next: design schema.json, then slots.parse/build + round-trip tests (see SKILL.md)")


if __name__ == "__main__":
    main()
