"""Sandbox for tar commands: a throwaway tree with a source dir and one prebuilt archive per
compression, plus a rewriter that points every path at it.

validate(cmd) -> (ok, err)   usage errors only (bad option, missing mode, conflicting compression)
Nothing outside the fixture is read or written: the archive, -C dir and sources are rewritten,
--remove-files is dropped, and members that aren't in the sample archive only give a
"Not found in archive" error, which is not a usage error.
"""
import os
import re
import shlex
import subprocess
import tempfile

from .slots import DATE, ext_split

_FX = None
_ERR = re.compile(r"(invalid option|unrecognized option|requires an argument|You must specify one of|"
                  r"Conflicting compression|cannot be used with|Try 'tar --help'|ambiguous|syntax error|"
                  r"unexpected EOF|Invalid number|Option .* is not supported)", re.I)
_ENV = {**os.environ, "LC_ALL": "C"}
_SAMPLE = {"z": "sample.tar.gz", "j": "sample.tar.bz2", "J": "sample.tar.xz", "zstd": "sample.tar.zst",
           "none": "sample.tar", None: "sample.tar"}
_ARG_OPTS = {"-C", "-f", "--file", "--directory", "--exclude", "--strip-components", "--strip"}


def fixture():
    global _FX
    if _FX is None:
        fx = tempfile.mkdtemp(prefix="aiman_tar_fx_")
        src = os.path.join(fx, "src")
        for rel, body in [("a.txt", "a"), ("conf/app.conf", "x=1"), ("logs/x.log", "log"),
                          ("node_modules/m.js", "js"), (".git/HEAD", "ref")]:
            p = os.path.join(src, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as h:
                h.write(body)
        os.makedirs(os.path.join(fx, "out"))
        os.makedirs(os.path.join(fx, "dest"))
        for opt, name in [("-z", "sample.tar.gz"), ("-j", "sample.tar.bz2"), ("-J", "sample.tar.xz"),
                          ("--zstd", "sample.tar.zst"), (None, "sample.tar")]:
            subprocess.run(["tar", "-c"] + ([opt] if opt else []) + ["-f", os.path.join(fx, name), "src"],
                           cwd=fx, check=True, capture_output=True)
        _FX = fx
    return _FX


def sandbox(cmd):
    """Rewrite archive, -C dir and source paths into the fixture; drop --remove-files."""
    fx = fixture()
    head, sep, pipe = cmd.replace(DATE, "D").partition(" | ")
    try:
        toks = shlex.split(head, posix=False)
    except ValueError:
        return cmd
    if len(toks) > 1 and not toks[1].startswith("-"):
        toks[1] = "-" + toks[1]
    mode = next((ch for t in toks[1:] if t.startswith("-") and not t.startswith("--")
                 for ch in t[1:] if ch in "cxt"), None)
    mode = mode or ("c" if "--create" in toks else "t" if "--list" in toks else "x")
    out, want = [toks[0]], None

    def archive(a):
        a = a.strip("'\"")
        if mode == "c":
            return os.path.join(fx, "out", os.path.basename(a) or "a.tar")
        return os.path.join(fx, _SAMPLE[ext_split(a)[2]])

    for x in toks[1:]:
        if want:
            out.append(archive(x) if want == "f" else os.path.join(fx, "dest") if want == "C" else x)
            want = None
            continue
        name, eq, val = x.partition("=")
        if x == "--remove-files":
            continue
        if x.startswith("--"):
            if name == "--file" and eq:
                out.append("--file=" + archive(val))
            elif name == "--directory" and eq:
                out.append("--directory=" + os.path.join(fx, "dest"))
            else:
                out.append(x)
                if x in _ARG_OPTS:
                    want = {"--file": "f", "--directory": "C"}.get(x, "arg")
            continue
        if x.startswith("-C") and len(x) > 2:            # -C/opt: never extract outside the fixture
            out.append("-C" + os.path.join(fx, "dest"))
            continue
        if x.startswith("-") and len(x) > 1:
            out.append(x)
            if x == "-C":
                want = "C"
            elif x.endswith("f") and not x.startswith("--"):
                want = "f"
            continue
        out.append(os.path.join(fx, "src") if mode == "c" else x)
    return " ".join(out) + (sep + pipe if sep else "")


def validate(cmd):
    r = subprocess.run(["bash", "-c", sandbox(cmd)], capture_output=True, text=True, timeout=20,
                       cwd=fixture(), env=_ENV)
    m = _ERR.search(r.stderr)
    return (False, r.stderr.strip().splitlines()[0]) if m else (True, "")
