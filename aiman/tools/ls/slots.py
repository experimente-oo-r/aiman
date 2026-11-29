"""ls slots: command <-> slots, BIO tags for the tagger, targets for the classifiers.

parse(cmd)   -> slots dict, or None when the command is outside the schema
build(slots) -> canonical ls command (the rule engine)
tag(intent, slots) -> (tokens, BIO tags)
targets(slots, intent) -> {classifier: label}

Canonical form: one short-flag bundle in a fixed order, then long options, then -I, then paths:
  ls -<l|g|o|n|1><a|A><h><t|S|X|v|U><u|c><r><R><d><i><s><F|p><B><L> [long] [-I 'pat'] [path[/glob]]
"""
import re
import shlex

BOOLS = {"human": "h", "reverse": "r", "recursive": "R", "directory": "d", "inode": "i",
         "blocks": "s", "backups": "B", "deref": "L"}
FLAGS = list(BOOLS) + ["dirs_first"]
FORMATS, ALLS, SORTS, TIMES, INDICATORS = "lgon1", "aA", "tSXvU", "uc", "Fp"
ACTIONS = ["| head -n {N}", "| tail -n {N}", "| wc -l"]

LONG = {  # long option -> short flag char
    "--all": "a", "--almost-all": "A", "--human-readable": "h", "--reverse": "r", "--recursive": "R",
    "--directory": "d", "--inode": "i", "--size": "s", "--classify": "F", "--indicator-style=classify": "F",
    "--indicator-style=slash": "p", "--ignore-backups": "B", "--dereference": "L",
    "--numeric-uid-gid": "n", "--format=long": "l", "--format=verbose": "l", "--format=single-column": "1",
    "--sort=size": "S", "--sort=time": "t", "--sort=extension": "X", "--sort=version": "v",
    "--sort=none": "U", "--time=atime": "u", "--time=access": "u", "--time=use": "u",
    "--time=ctime": "c", "--time=status": "c",
}
SPECIAL = {"--time=birth": ("time", "birth"), "--time=creation": ("time", "birth"),
           "--full-time": ("time_style", "full-time"), "--time-style=long-iso": ("time_style", "long-iso"),
           "--group-directories-first": ("dirs_first", True),
           "--time=mtime": None, "--time=modification": None, "--sort=name": None}

GLOB_KINDS = [(r"^\*/$", "dirs"), (r"^\.\*$", "hidden"), (r"^\*\.[\w]+$", "ext"),
              (r"^\*[^*/]+\*$", "contains"), (r"^[^*/.][^*/]*\*$", "prefix")]


def empty():
    s = {"path": ["."], "glob": None, "format": None, "all": None, "sort": None, "time": None,
         "indicator": None, "time_style": None, "ignore": None, "action": "none", "args": {}}
    for f in FLAGS:
        s[f] = False
    return s


def glob_kind(g):
    if g is None:
        return "none"
    return next((k for pat, k in GLOB_KINDS if re.match(pat, g)), None)


def _split_glob(arg):
    if arg.endswith("*/"):
        base, g = arg[:-2], "*/"
    else:
        base, sep, g = arg.rpartition("/")
        if sep and not base:
            base = "/"
    base = base.rstrip("/") or ("/" if base.startswith("/") else ".")
    return base, g


def _pipe(p):
    m = re.fullmatch(r"(head|tail)(?: -n (\d+)| -(\d+))?", p)
    if m:
        return f"| {m.group(1)} -n {{N}}", {"N": m.group(2) or m.group(3) or "10"}
    if p == "wc -l":
        return "| wc -l", {}
    return None, None


def parse(cmd):
    """Return slots dict, or None if the command uses features outside the schema."""
    s = empty()
    if " | " in cmd:
        cmd, pipe = cmd.split(" | ", 1)
        s["action"], s["args"] = _pipe(pipe.strip())
        if s["action"] is None:
            return None
    try:
        t = shlex.split(cmd, posix=False)
    except ValueError:
        return None
    if not t or t[0] != "ls":
        return None
    chars, args, i = [], [], 1
    while i < len(t):
        x = t[i]
        if x.startswith("--"):
            if x in LONG:
                chars.append(LONG[x])
            elif x in SPECIAL:
                if SPECIAL[x]:
                    k, v = SPECIAL[x]
                    s[k] = v
            elif x.startswith("--ignore="):
                s["ignore"] = x.split("=", 1)[1].strip("'\"")
            else:
                return None
        elif x.startswith("-") and len(x) > 1:
            body = x[1:]
            if "I" in body:
                body, pat = body.split("I", 1)
                if not pat:
                    i += 1
                    if i >= len(t):
                        return None
                    pat = t[i]
                s["ignore"] = pat.strip("'\"")
            chars += list(body)
        else:
            args.append(x)
        i += 1

    known = set(FORMATS + ALLS + SORTS + TIMES + INDICATORS + "".join(BOOLS.values()))
    if any(c not in known for c in chars):
        return None
    cs = set(chars)
    fmt = cs & set(FORMATS)
    if "1" in fmt and len(fmt) > 1:
        return None
    if len(fmt - {"l"}) > 1:
        return None
    s["format"] = next(iter(fmt - {"l"}), "l" if fmt else None)
    for key, group in (("all", ALLS), ("sort", SORTS), ("time", TIMES), ("indicator", INDICATORS)):
        hit = cs & set(group)
        if len(hit) > 1 or (key == "time" and hit and s["time"]):
            return None
        if hit:
            s[key] = hit.pop()
    for k, c in BOOLS.items():
        s[k] = c in cs
    if s["time_style"] == "full-time" and s["format"] == "l":
        s["format"] = None          # --full-time already implies -l

    globs = [a for a in args if any(c in a for c in "*?[")]
    if globs:
        if len(args) != 1:
            return None
        base, g = _split_glob(args[0])
        if not glob_kind(g):
            return None
        s["path"], s["glob"] = [base], g
    elif args:
        s["path"] = [a.rstrip("/") or "/" for a in args]
    return s


def build(s):
    """Rule engine: slots -> canonical ls command."""
    f = (s["format"] or "") + (s["all"] or "") + ("h" if s["human"] else "") + (s["sort"] or "")
    f += s["time"] if s["time"] in ("u", "c") else ""
    for k in ("reverse", "recursive", "directory", "inode", "blocks"):
        f += BOOLS[k] if s[k] else ""
    f += (s["indicator"] or "") + ("B" if s["backups"] else "") + ("L" if s["deref"] else "")
    out = ["ls"] + (["-" + f] if f else [])
    if s["dirs_first"]:
        out.append("--group-directories-first")
    if s["time_style"] == "full-time":
        out.append("--full-time")
    elif s["time_style"]:
        out.append(f"--time-style={s['time_style']}")
    if s["time"] == "birth":
        out.append("--time=birth")
    if s["ignore"]:
        out += ["-I", f"'{s['ignore']}'"]
    if s["glob"]:
        p = s["path"][0]
        out.append(s["glob"] if p == "." else ("/" if p == "/" else p + "/") + s["glob"])
    elif s["path"] != ["."]:
        out += s["path"]
    c = " ".join(out)
    if s["action"] != "none":
        a = s["action"]
        for k, v in s["args"].items():
            a = a.replace("{" + k + "}", v)
        c += " " + a
    return c


# ---------------------------------------------------------------- BIO tagging
def _norm(w):
    return w.lower().strip("?,.'\"").rstrip("/") if w not in ("/",) else w


def _ext_of(word):
    from .rules import EXT_LEX
    w = word.lower().strip("?,'\"*")
    w = w[1:] if w.startswith(".") else w
    return EXT_LEX.get(w, EXT_LEX.get(w[:-1] if w.endswith("s") else w))


def tag(intent, s):
    toks = intent.split()
    tags = ["O"] * len(toks)
    low = [_norm(w) for w in toks]

    def mark(label, ok, last=False):
        idx = range(len(toks) - 1, -1, -1) if last else range(len(toks))
        for k in idx:
            if tags[k] == "O" and ok(toks[k], low[k]):
                tags[k] = "B-" + label
                return

    multi = len(s["path"]) > 1
    for p in s["path"]:
        # a bare "/" is left to path_default: "marking folders with /" also contains that token
        if multi or p not in (".", "~", "/"):
            mark("PATH", lambda w, l, p=p: l == p.lower().rstrip("/"))
    kind = glob_kind(s["glob"])
    if kind == "ext":
        e = s["glob"][2:]
        mark("EXT", lambda w, l: _ext_of(w) == e)
    elif kind in ("prefix", "contains"):
        core = s["glob"].strip("*")
        mark("NAME", lambda w, l: l == core.lower())
    if s["ignore"]:
        ig = s["ignore"]
        if ig.startswith("*."):
            mark("IGNORE", lambda w, l: _ext_of(w) == ig[2:], last=True)
        else:
            mark("IGNORE", lambda w, l: l == ig.lower(), last=True)
    if "N" in s["args"]:
        mark("N", lambda w, l: l == s["args"]["N"])
    return toks, tags


def targets(s, intent):
    words = {_norm(w) for w in intent.split()}
    p = s["path"]
    if p in (["."], ["~"], ["/"]):
        pd = p[0]
    else:
        pd = "tagged" if all(x.lower() in words for x in p) else "lex"
    ig = s["ignore"]
    t = {
        "format": s["format"] or "none", "all": s["all"] or "none", "sort": s["sort"] or "none",
        "time_field": s["time"] or "none", "indicator": s["indicator"] or "none",
        "time_style": s["time_style"] or "none", "glob_kind": glob_kind(s["glob"]),
        "ignore_kind": "none" if not ig else "ext" if ig.startswith("*.") else "exact",
        "path_default": pd, "action": s["action"],
    }
    for f in FLAGS:
        t[f] = str(bool(s[f]))
    return t
