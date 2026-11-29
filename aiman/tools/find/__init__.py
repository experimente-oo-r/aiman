"""aiman plugin for GNU find."""
import re

from aiman.core.tool import Tool

from . import fixture, rules, slots, templates


class FindTool(Tool):
    name = "find"
    destructive_pattern = re.compile(
        r"(-delete\b|-exec(dir)? (rm|mv|chmod|chown|gzip)\b|xargs -0 (/bin/)?rm\b|-ok rm\b)")
    _FILTERS = re.compile(r" -(name|iname|size|mtime|mmin|atime|amin|ctime|cmin|empty|perm|user|"
                          r"group|newer|path|regex)\b")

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
        """Same slots, or same tokens in another order with the same output on the fixture."""
        if a == b:
            return True
        pa, pb = slots.parse(a), slots.parse(b)
        if pa is not None and pa == pb:
            return True
        bag = lambda c: sorted(c.replace("'", "").split())  # noqa: E731
        return bag(a) == bag(b) and fixture.run(a) == fixture.run(b)

    def preview(self, cmd):
        base = cmd.split(" | ")[0]
        base = re.sub(r" -delete\b", " -print", base)
        base = re.sub(r" -(exec|execdir|ok) .*$", " -print", base)
        return re.sub(r" -print0$", " -print", base)

    def refuse(self, cmd):
        parts = cmd.split()
        start = parts[2] if parts[1] == "-L" else parts[1]
        if start == "/":
            return "destructive command starting at '/'"
        if not self._FILTERS.search(cmd):
            return "destructive command with no filters"
        return None


TOOL = FindTool()
