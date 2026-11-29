"""Sandbox for ls commands: a throwaway tree whose name, size and time orders all differ,
plus a rewriter that points every path argument at it.

validate(cmd) -> (ok, err)  option errors in stderr
run(cmd)      -> output lines in ls's order (order is what -t/-S/-r change, so no sorting)
"""
import os
import re
import shlex
import subprocess
import tempfile

_FX = None
_ERR = re.compile(r"(invalid option|unrecognized option|invalid argument|ambiguous argument|"
                  r"option requires|invalid line width|invalid tab size|unexpected EOF|syntax error)", re.I)
_ENV = {**os.environ, "LC_ALL": "C", "TZ": "UTC"}
_ENV.pop("LS_COLORS", None)

# name, size, mtime offset (minutes); sizes and times deliberately not in name order
_FILES = [("a.py", 120, 50), ("b.txt", 3000, 5), ("c.log", 900, 30), ("file1", 10, 70), ("file2", 40, 10),
          ("file10", 20, 60), ("notes.md", 500, 20), ("notes.md~", 480, 80), (".env", 60, 40),
          (".bashrc", 30, 90), ("report-2024.pdf", 8000, 15), ("report-old.pdf", 700, 100),
          ("image.jpg", 20000, 25), ("run.sh", 80, 35), ("empty.txt", 0, 45), ("data.csv", 1500, 55),
          ("src/main.c", 200, 12), ("src/util.py", 90, 22), ("logs/x.log", 70, 33),
          ("node_modules/m.js", 15, 44), ("docs/guide.md", 300, 66)]
_DIRS = [("src", 8), ("logs", 95), ("docs", 18), ("node_modules", 3), ("emptydir", 75)]


def fixture():
    global _FX
    if _FX is None:
        fx = tempfile.mkdtemp(prefix="aiman_ls_fx_")
        base = 1_700_000_000
        for d, _ in _DIRS:
            os.makedirs(os.path.join(fx, d), exist_ok=True)
        for name, size, off in _FILES:
            p = os.path.join(fx, name)
            with open(p, "w") as h:
                h.write("x" * size)
            # atime order differs from mtime order
            os.utime(p, (base + 7200 - off * 37 % 97 * 60, base - off * 60))
        os.chmod(os.path.join(fx, "run.sh"), 0o755)
        os.symlink("a.py", os.path.join(fx, "link"))
        for d, off in _DIRS:
            os.utime(os.path.join(fx, d), (base + 9000, base - off * 60))
        _FX = fx
    return _FX


def sandbox(cmd):
    """Rewrite every path argument of the ls part to the fixture, keeping any glob."""
    fx = fixture()
    head, sep, pipe = cmd.partition(" | ")
    try:
        toks = shlex.split(head, posix=False)
    except ValueError:
        return cmd
    out, skip = [], False
    for k, x in enumerate(toks):
        if k == 0 or skip or x.startswith("-"):
            skip = x == "-I" or (x.startswith("-") and not x.startswith("--") and x.endswith("I"))
            out.append(x)
            continue
        if any(ch in x for ch in "*?["):
            if x.endswith("*/"):
                g = "*/"
            else:
                g = x.rpartition("/")[2]
            out.append(f"{fx}/{g}")
        else:
            out.append(fx)
    return " ".join(out) + (sep + pipe if sep else "")


def _exec(cmd):
    return subprocess.run(["bash", "-c", sandbox(cmd)], capture_output=True, text=True,
                          timeout=10, cwd=fixture(), env=_ENV)


def validate(cmd):
    r = _exec(cmd)
    m = _ERR.search(r.stderr)
    return (False, r.stderr.strip().splitlines()[0]) if m else (True, "")


def run(cmd):
    fx = fixture()
    return [l.replace(fx, "FX") for l in _exec(cmd).stdout.splitlines()]
