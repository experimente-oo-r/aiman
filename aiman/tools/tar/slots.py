"""tar slots: command <-> slots, BIO tags for the tagger, targets for the classifiers.

parse(cmd)   -> slots dict, or None when the command is outside the schema
build(slots) -> canonical tar command (the rule engine)
tag(intent, slots) -> (tokens, BIO tags)
targets(slots, intent) -> {classifier: label}

Canonical form: one dashed bundle (mode, compression, v, k, p, f), the archive, then long options:
  tar -<c|x|t><z|j|J><v><k><p>f ARCHIVE [--zstd] [--remove-files] [--exclude=P]... [-C DIR]
      [--strip-components=N] [--wildcards '*.ext'] [FILE...] [| wc -l]
Compression always matches the archive's extension when it has one. On read (x/t) GNU tar
detects it anyway, so `tar -xf a.tar.gz` parses to the same slots as `tar -xzf a.tar.gz`.
A dated archive is written NAME-$(date +%F).EXT.
"""
import os
import re
import shlex

MODES = "cxt"
SHORT_COMP = {"z": "z", "j": "j", "J": "J"}
COMPRESSIONS = ["none", "z", "j", "J", "zstd"]
BOOLS = ["verbose", "keep_old", "preserve", "remove_files", "dated"]
DATE = "$(date +%F)"
_DATE_TOK = "@DATE@"

# extension -> compression ("none" = plain .tar)
ARCH_EXT = [(".tar.gz", "z"), (".tgz", "z"), (".tar.bz2", "j"), (".tbz2", "j"), (".tbz", "j"),
            (".tar.xz", "J"), (".txz", "J"), (".tar.zst", "zstd"), (".tzst", "zstd"), (".tar", "none")]
DEFAULT_EXT = {"z": ".tar.gz", "j": ".tar.bz2", "J": ".tar.xz", "zstd": ".tar.zst", "none": ".tar"}
ARCH_RE = re.compile(r"\S+(" + "|".join(re.escape(e) for e, _ in ARCH_EXT) + r")$", re.I)

LONG_FLAG = {
    "--create": ("mode", "c"), "--extract": ("mode", "x"), "--get": ("mode", "x"), "--list": ("mode", "t"),
    "--gzip": ("compress", "z"), "--gunzip": ("compress", "z"), "--ungzip": ("compress", "z"),
    "--bzip2": ("compress", "j"), "--xz": ("compress", "J"), "--zstd": ("compress", "zstd"),
    "--auto-compress": ("compress", "auto"),
    "--verbose": ("verbose", True), "--keep-old-files": ("keep_old", True),
    "--preserve-permissions": ("preserve", True), "--same-permissions": ("preserve", True),
    "--remove-files": ("remove_files", True), "--wildcards": ("wildcards", True),
}
LONG_ARG = {"--file": "archive", "--directory": "dest", "--exclude": "exclude",
            "--strip-components": "strip", "--strip": "strip"}
SHORT = set("cxtzjJvkpfa")


def empty():
    s = {"mode": None, "compress": None, "archive": None, "files": [], "glob": None, "dest": None,
         "strip": None, "exclude": [], "action": "none"}
    for b in BOOLS:
        s[b] = False
    return s


def ext_split(name):
    """'a/b.tar.gz' -> ('a/b', '.tar.gz', 'z'); unknown extension -> (name, '', None)."""
    low = name.lower()
    for e, c in ARCH_EXT:
        if low.endswith(e) and len(name) > len(e):
            return name[:-len(e)], name[-len(e):], c
    return name, "", None


def derive(files, compress):
    """Archive name used when the intent names none: basename of the single source + extension."""
    base = "archive"
    if len(files) == 1:
        f = files[0].rstrip("/")
        b = {".": "archive", "~": "home", "/": "root", "": "root"}.get(f) or os.path.basename(f).lstrip(".")
        base = b or "archive"
    return base + DEFAULT_EXT[compress or "none"]


def _clean(p):
    p = p.strip("'\"")
    return p if p == "/" else p.rstrip("/") or "/"


def parse(cmd):
    """Return slots dict, or None if the command uses features outside the schema."""
    s = empty()
    cmd = cmd.replace(DATE, _DATE_TOK)
    if " | " in cmd:
        cmd, pipe = cmd.split(" | ", 1)
        if pipe.strip() != "wc -l":
            return None
        s["action"] = "| wc -l"
    try:
        t = shlex.split(cmd, posix=False)
    except ValueError:
        return None
    if len(t) < 2 or t[0] != "tar":
        return None
    modes, comps, wildcards, pos = [], [], False, []
    want = []                    # pending option arguments, in order: "archive", "dest", ...
    i = 1
    if not t[1].startswith("-") and set(t[1]) <= SHORT:     # old style: tar czf a.tgz dir
        t[1] = "-" + t[1]
    while i < len(t):
        x = t[i]
        if want:
            key = want.pop(0)
            if key == "exclude":
                s["exclude"].append(x.strip("'\""))
            else:
                s[key] = x
        elif x.startswith("--"):
            name, eq, val = x.partition("=")
            if name in LONG_FLAG and not eq:
                k, v = LONG_FLAG[name]
                if k == "mode":
                    modes.append(v)
                elif k == "compress":
                    comps.append(v)
                elif k == "wildcards":
                    wildcards = True
                else:
                    s[k] = v
            elif name in LONG_ARG:
                k = LONG_ARG[name]
                if eq:
                    if k == "exclude":
                        s["exclude"].append(val.strip("'\""))
                    else:
                        s[k] = val
                else:
                    want.append(k)
            else:
                return None
        elif x.startswith("-") and len(x) > 1:
            body = x[1:]
            if body == "C":
                want.append("dest")
            elif set(body) <= SHORT:
                if "f" in body[:-1]:
                    return None
                for ch in body:
                    if ch in MODES:
                        modes.append(ch)
                    elif ch in SHORT_COMP:
                        comps.append(ch)
                    elif ch == "a":
                        comps.append("auto")
                    elif ch == "v":
                        s["verbose"] = True
                    elif ch == "k":
                        s["keep_old"] = True
                    elif ch == "p":
                        s["preserve"] = True
                    elif ch == "f":
                        want.append("archive")
            else:
                return None
        else:
            pos.append(x)
        i += 1
    if want or len(set(modes)) != 1 or len(set(comps)) > 1 or s["archive"] in (None, "-"):
        return None
    s["mode"] = modes[0]

    # archive, date stamp, compression
    a = s["archive"].strip("'\"")
    if _DATE_TOK in a:
        stem, ext, _ = ext_split(a.replace(_DATE_TOK, ""))
        if not stem.endswith("-") or a != stem + _DATE_TOK + ext:
            return None
        a, s["dated"] = stem[:-1] + ext, True
    if _DATE_TOK in "".join(pos):
        return None
    s["archive"] = a
    implied = ext_split(a)[2]
    comp = comps[0] if comps else None
    if comp == "auto":
        if s["mode"] != "c":
            return None
        comp = implied or "none"
    elif comp is None:
        comp = implied if s["mode"] != "c" and implied else "none"
    s["compress"] = comp

    # positionals: files, or one --wildcards '*.ext'
    globs = [p for p in pos if any(ch in p for ch in "*?[")]
    if globs:
        if len(globs) > 1 or not wildcards or s["mode"] == "c" or not re.fullmatch(r"'?\*\.\w+'?", globs[0]):
            return None
        s["glob"] = globs[0].strip("'\"")
        pos.remove(globs[0])
    elif wildcards:
        return None
    s["files"] = [_clean(p) for p in pos]
    if s["dest"] is not None:
        s["dest"] = _clean(s["dest"])
    if s["strip"] is not None and not s["strip"].isdigit():
        return None

    # combinations outside the schema
    m = s["mode"]
    if m == "c" and (not s["files"] or s["dest"] or s["strip"] or s["keep_old"] or s["preserve"]
                     or s["action"] != "none"):
        return None
    if m != "c" and (s["remove_files"] or s["dated"]):
        return None
    if m == "t" and (s["dest"] or s["strip"] or s["keep_old"] or s["preserve"]):
        return None
    if m != "t" and s["action"] != "none":
        return None
    return s


def archive_name(s):
    if not s["dated"]:
        return s["archive"]
    stem, ext, _ = ext_split(s["archive"])
    return f"{stem}-{DATE}{ext}"


def _q(p):
    return f"'{p}'" if any(ch in p for ch in "*?[ ") else p


def build(s):
    """Rule engine: slots -> canonical tar command."""
    comp = s["compress"] or "none"
    f = s["mode"] + (comp if comp in SHORT_COMP else "") + ("v" if s["verbose"] else "")
    if s["mode"] == "x":
        f += ("k" if s["keep_old"] else "") + ("p" if s["preserve"] else "")
    out = ["tar", f"-{f}f", archive_name(s)]
    if comp == "zstd":
        out.append("--zstd")
    if s["mode"] == "c" and s["remove_files"]:
        out.append("--remove-files")
    out += [f"--exclude={_q(e)}" for e in s["exclude"]]
    if s["dest"]:
        out += ["-C", s["dest"]]
    if s["strip"]:
        out.append(f"--strip-components={s['strip']}")
    if s["glob"]:
        out += ["--wildcards", f"'{s['glob']}'"]
    out += s["files"]
    c = " ".join(out)
    if s["action"] != "none":
        c += " " + s["action"]
    return c


# ---------------------------------------------------------------- BIO tagging
def _norm(w):
    return w if w == "/" else w.lower().strip("?,'\"").rstrip("/")


def _ext_of(word):
    from .rules import EXT_LEX
    w = word.lower().strip("?,'\"*")
    w = w[1:] if w.startswith(".") else w
    return EXT_LEX.get(w, EXT_LEX.get(w[:-1] if w.endswith("s") else w))


def tag(intent, s):
    toks = intent.split()
    tags = ["O"] * len(toks)
    low = [_norm(w) for w in toks]

    def mark(label, value=None, ok=None):
        v = None if value is None else _norm(value)
        for k in range(len(toks)):
            if tags[k] == "O" and (ok(toks[k]) if ok else low[k] == v):
                tags[k] = "B-" + label
                return True
        return False

    a = s["archive"]
    if not mark("ARCHIVE", a) and s["mode"] == "c":
        d, b = os.path.split(a)
        if not mark("ARCHIVE", b) and b == derive(s["files"], s["compress"]) and d:
            mark("DEST", d)
        elif d:
            mark("DEST", d)
    for f in s["files"]:
        if f not in (".",):
            mark("FILE", f)
    if s["dest"]:
        mark("DEST", s["dest"])
    for e in s["exclude"]:
        if e.startswith("*."):
            mark("EXCLUDE", ok=lambda w, e=e: _ext_of(w) == e[2:])
        else:
            mark("EXCLUDE", e)
    if s["glob"]:
        mark("EXT", ok=lambda w: _ext_of(w) == s["glob"][2:] and not ARCH_RE.match(w))
    if s["strip"] and s["strip"] != "1":
        mark("N", s["strip"])
    return toks, tags


def targets(s, intent):
    words = {_norm(w) for w in intent.split()}
    st = s["strip"]
    t = {
        "mode": s["mode"], "compress": s["compress"] or "none",
        "glob": "ext" if s["glob"] else "none",
        "strip": "none" if not st else "num" if st != "1" and st in words else "1",
        "action": s["action"],
    }
    for b in BOOLS:
        t[b] = str(bool(s[b]))
    return t
