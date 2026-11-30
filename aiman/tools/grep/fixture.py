"""Sandbox for grep commands: a small throwaway tree, plus a rewriter that points every path
argument at it. grep only reads, but the real paths may not exist or be huge, so nothing runs
against them.

validate(cmd) -> (ok, err)  option / regex errors (exit status 2 with a usage-type message)
run(cmd)      -> output lines with the fixture path replaced by FX
"""
import os
import re
import shlex
import shutil
import subprocess
import tempfile

_FX = None
# GNU grep, not whatever `grep` resolves to in an interactive shell (ugrep aliases are common)
GREP = shutil.which("grep", path="/usr/bin:/bin") or "grep"
_ERR = re.compile(r"(invalid|unrecognized option|requires an argument|Unmatched|unmatched|"
                  r"conflicting matchers|unknown|Trailing backslash|not supported|Usage:|"
                  r"premature end|Invalid|ambiguous)", re.I)
_ENV = {**os.environ, "LC_ALL": "C"}
_ENV.pop("GREP_OPTIONS", None)

_FILES = {
    "app.log": "INFO start\nERROR connection refused\nWARNING slow\n\nerror: timeout at 10.0.0.1\n",
    "main.py": "import os\n# TODO: fix\ndef main():\n    print('hello')\n",
    "notes.txt": "contact bob@example.com\nsee https://example.com/x\n",
    "src/app.js": "console.log('x')\n// FIXME later\n",
    "src/util.py": "def helper():\n    return 42\n",
    "node_modules/m.js": "TODO vendored\n",
    "config.yaml": "port: 8080\nhost: localhost\n",
}


def fixture():
    global _FX
    if _FX is None:
        fx = tempfile.mkdtemp(prefix="aiman_grep_fx_")
        for name, body in _FILES.items():
            p = os.path.join(fx, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as h:
                h.write(body)
        _FX = fx
    return _FX


def sandbox(cmd):
    """Rewrite path arguments (everything after the pattern) to the fixture, keeping globs."""
    fx = fixture()
    try:
        toks = shlex.split(cmd)
    except ValueError:
        return None
    if not toks or toks[0] != "grep":
        return None
    out, i, seen_pat, has_e = [GREP], 1, False, any(t == "-e" or t.startswith("--regexp") for t in toks)
    rec = any(re.fullmatch(r"-[a-zA-Z]*r[a-zA-Z]*", t) or t == "--recursive" for t in toks)
    while i < len(toks):
        x = toks[i]
        if x.startswith("-") and len(x) > 1:
            out.append(x)
            if re.fullmatch(r"-[a-zA-Z]*[mABCe]", x) and i + 1 < len(toks):
                i += 1
                out.append(toks[i])
        elif not seen_pat and not has_e:
            out.append(x)
            seen_pat = True
        elif any(ch in x for ch in "*?["):
            out.append(f"{fx}/{x.rpartition('/')[2]}")
        else:
            out.append(fx if rec else f"{fx}/app.log")
        i += 1
    return " ".join(t if t.startswith(fx) and "*" in t else shlex.quote(t) for t in out)


def _exec(cmd):
    sb = sandbox(cmd)
    if sb is None:
        return None
    return subprocess.run(["bash", "-c", sb], capture_output=True, text=True, timeout=10,
                          cwd=fixture(), env=_ENV)


def validate(cmd):
    r = _exec(cmd)
    if r is None:
        return False, "unparseable"
    if r.returncode == 2 and _ERR.search(r.stderr):
        return False, r.stderr.strip().splitlines()[0]
    return True, ""


def run(cmd):
    fx = fixture()
    r = _exec(cmd)
    return [] if r is None else [l.replace(fx, "FX") for l in r.stdout.splitlines()]
