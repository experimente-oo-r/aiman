"""aiman plugin for GNU grep. Read-only: no destructive pattern, no preview.

refuse() catches the one way a grep can hang the CLI: no file and no -r, so it reads stdin.
build() never writes that, but a hand-edited or out-of-schema command could.
"""
from aiman.core.tool import Tool

from . import fixture, rules, slots, templates


class GrepTool(Tool):
    name = "grep"
    destructive_pattern = None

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

    def equivalent(self, a, b):
        """Same slots: flag order, long options, -e a -e b vs -E 'a|b', quoting all parse the same."""
        if a == b:
            return True
        pa = slots.parse(a)
        return pa is not None and pa == slots.parse(b)

    def refuse(self, cmd):
        s = slots.parse(cmd)
        if s is not None and not s["recursive"] and not s["path"]:
            return "no file to search (grep would wait for input)"
        return None


TOOL = GrepTool()
