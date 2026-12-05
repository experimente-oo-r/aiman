"""aiman plugin for GNU tar: create / extract / list, with gzip, bzip2, xz and zstd.

Destructive: --remove-files (deletes the sources after archiving) and extracting into `/`.
Plain extraction is not treated as destructive: core's preview would refuse to run it
whenever nothing would be overwritten.
"""
import re
import shlex

from aiman.core.tool import Tool

from . import fixture, rules, slots, templates

PROTECTED = {"/", "~", "/home", "/etc", "/usr", "/var", "/bin", "/sbin", "/lib", "/boot", "/root", "/opt", "."}


class TarTool(Tool):
    name = "tar"
    destructive_pattern = re.compile(r"--remove-files|(?:\s-C\s*|--directory[=\s])/(?:\s|$)")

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
        """Same slots: dashless bundles, long options, -a, and a missing read-side compression
        letter all parse the same."""
        if a == b:
            return True
        pa = slots.parse(a)
        return pa is not None and pa == slots.parse(b)

    def refuse(self, cmd):
        s = slots.parse(cmd)
        if s is None:
            return "can't check what this tar command would delete or overwrite"
        if s["mode"] == "x" and s["dest"] == "/":
            return "extracting into / can overwrite system files"
        if s["remove_files"]:
            hit = [f for f in s["files"] if f.rstrip("/") in PROTECTED or f in PROTECTED]
            if hit:
                return f"--remove-files would delete {hit[0]}"
        return None

    def preview(self, cmd):
        s = slots.parse(cmd)
        if s and s["remove_files"]:
            return "find " + " ".join(shlex.quote(f) if not f.startswith("~") else f for f in s["files"]) \
                + " 2>/dev/null"
        return None


TOOL = TarTool()
