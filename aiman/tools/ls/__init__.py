"""aiman plugin for GNU ls. Read-only: no destructive pattern, no preview, nothing to refuse."""
from aiman.core.tool import Tool

from . import fixture, rules, slots, templates


class LsTool(Tool):
    name = "ls"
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
        """Same slots. Spelling differences (flag order, long options, trailing /) parse the same.
        Output equality on the fixture is deliberately not used: `ls` and `ls -L` print the
        same there but mean different things."""
        if a == b:
            return True
        pa = slots.parse(a)
        return pa is not None and pa == slots.parse(b)


TOOL = LsTool()
