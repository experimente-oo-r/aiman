"""Sandbox for find commands: a throwaway directory tree + a rewriter that points
commands at it and neutralises anything destructive.

validate(cmd) -> (ok, err)  syntax check (find parse errors in stderr)
run(cmd)      -> sorted output lines, used to decide if two commands are equivalent
"""
import os
import re
import subprocess
import tempfile

_FX = None
_ERR = re.compile(r"find: (unknown predicate|invalid|paths must precede|missing argument|"
                  r"expected an expression|unexpected extra|arguments to option|you have too many)", re.I)
_REFS = ["main.c", "build.stamp", "last_backup", "config.yaml", "data.bin", "report.pdf"]


def fixture():
    global _FX
    if _FX is None:
        fx = tempfile.mkdtemp(prefix="aiman_find_fx_")
        for d in ["node_modules/x", ".git/o", "venv", "build", "tests", "logs", "a/b/c", "emptydir", "src"]:
            os.makedirs(os.path.join(fx, d), exist_ok=True)
        files = [("a.py", 10), ("big.log", 200000), ("node_modules/x/m.js", 5), ("a/b/c/d.txt", 3),
                 ("tests/t.py", 7), ("README.md", 40), ("empty.txt", 0), ("img.jpg", 12000),
                 ("logs/x.log", 4), ("main.c", 2), ("build.stamp", 1), ("last_backup", 1),
                 ("config.yaml", 9), ("data.bin", 3), ("report.pdf", 6)]
        for f, n in files:
            with open(os.path.join(fx, f), "w") as h:
                h.write("x" * n)
        _FX = fx
    return _FX


def sandbox(cmd):
    fx = fixture()
    c = re.sub(r"^find (-L )?(\S+(?: /usr/sbin)?)", lambda m: f"find {m.group(1) or ''}{fx}", cmd)
    c = c.replace("/etc/passwd", f"{fx}/main.c").replace("/etc/hosts", f"{fx}/main.c")
    for ref in _REFS:
        c = re.sub(rf"(-newer|-samefile) {ref}\b", rf"\1 {fx}/{ref}", c)
    c = c.replace(" -delete", " -print")
    c = re.sub(r"-fprintf \S+ ('[^']*')", r"-printf \1", c)
    c = re.sub(r"-fprint \S+", "-print", c)
    for tool in ["rm", "/bin/rm", "mv", "cp", "chmod", "chown", "gzip"]:
        c = re.sub(rf"(-exec|-ok|xargs -0|-execdir) {re.escape(tool)}\b", rf"\1 echo {tool}", c)
    c = c.replace("-ok echo", "-exec echo")
    c = c.replace("tar --null -czf archive.tar.gz -T -", "cat")
    return c


def _exec(cmd):
    return subprocess.run(["bash", "-c", sandbox(cmd)], capture_output=True, text=True,
                          timeout=10, cwd=fixture())


def validate(cmd):
    r = _exec(cmd)
    m = _ERR.search(r.stderr)
    return (False, r.stderr.strip().splitlines()[0]) if m else (True, "")


def run(cmd):
    return sorted(_exec(cmd).stdout.splitlines())
