"""grep slots: command <-> slots, BIO tags for the tagger, targets for the classifiers.

parse(cmd)   -> slots dict, or None when the command is outside the schema
build(slots) -> canonical grep command (the rule engine)
tag(intent, slots) -> (tokens, BIO tags)
targets(slots, intent) -> {classifier: label}

Canonical form: one short-flag bundle in a fixed order, then valued options, then the pattern
(single-quoted), then paths. A directory is always searched with -r; a path is always given
(grep with no file would wait on stdin):
  grep -<r><i><n><v><w><x><l|L|c|o|q><H|h><s><I><E|F|P> [-m N] [-A|-B|-C N]
       [--include='*.ext'] [--exclude-dir=name] 'pattern' path... | dir/*.ext
Several plain patterns are written as one -E alternation: grep -E 'error|warning' app.log
"""
import re
import shlex

BOOLS = {"recursive": "r", "ignore_case": "i", "line_number": "n", "invert": "v", "word": "w",
         "no_messages": "s", "binary": "I"}
OUTPUTS, FILENAMES, MODES, CONTEXTS = "lLcoq", "Hh", "EFP", "ABC"

LONG = {
    "--recursive": "r", "--ignore-case": "i", "--line-number": "n", "--invert-match": "v",
    "--word-regexp": "w", "--line-regexp": "x", "--files-with-matches": "l", "--files-without-match": "L",
    "--count": "c", "--only-matching": "o", "--quiet": "q", "--silent": "q", "--with-filename": "H",
    "--no-filename": "h", "--no-messages": "s", "--extended-regexp": "E", "--fixed-strings": "F",
    "--perl-regexp": "P", "--binary-files=without-match": "I",
}
VALUED_LONG = {"--max-count": "m", "--after-context": "A", "--before-context": "B", "--context": "C",
               "--regexp": "e", "--include": "include", "--exclude-dir": "exclude_dir"}

# named patterns: key -> (regex, mode it needs)
NAMED = {
    "ip": (r"[0-9]{1,3}(\.[0-9]{1,3}){3}", "E"),
    "email": (r"[[:alnum:]._%+-]+@[[:alnum:].-]+\.[[:alpha:]]+", "E"),
    "url": (r"https?://[^[:space:]]+", "E"),
    "blank": (r"^$", None),
    "digit": (r"[0-9]", None),
    "comment": (r"^#", None),
}
_NAMED_BY_RE = {v[0]: k for k, v in NAMED.items()}
_META = set("^$*+?()[]{}|\\")


def plain(p):
    """A pattern with no regex syntax (dots allowed: users mean them literally)."""
    return bool(p) and not (set(p) & _META)


def empty():
    s = {"patterns": [], "named": None, "anchor": None, "mode": None, "path": ["."], "ext": None,
         "exclude_dir": None, "output": None, "filename": None, "context": None, "ctx_n": None,
         "max": None}
    for k in BOOLS:
        s[k] = False
    return s


def split_pattern(raw, mode):
    """Raw pattern strings (one per -e) -> (patterns, anchor, named, mode) or None."""
    if len(raw) > 1:
        if mode == "F" or not all(plain(p) for p in raw):
            return None
        return list(raw), None, None, mode or "E"
    p = raw[0]
    if p in _NAMED_BY_RE:
        return [], None, _NAMED_BY_RE[p], mode
    if mode == "F" or plain(p):
        return [p], None, None, mode
    if mode in ("E", "P") and "|" in p and all(plain(x) for x in p.split("|")):
        return p.split("|"), None, None, mode
    if mode is None and "\\|" in p and all(plain(x) for x in p.split("\\|")):
        return p.split("\\|"), None, None, "E"
    if p.startswith("^") and p.endswith("$") and plain(p[1:-1]):
        return [p[1:-1]], "line", None, mode
    if p.startswith("^") and plain(p[1:]):
        return [p[1:]], "start", None, mode
    if p.endswith("$") and plain(p[:-1]):
        return [p[:-1]], "end", None, mode
    return [p], None, None, mode            # a raw regex, kept verbatim


def parse(cmd):
    """Return slots dict, or None if the command uses features outside the schema."""
    if re.search(r"[|;&<>`]|\$\(", re.sub(r"'[^']*'|\"[^\"]*\"", "", cmd)):
        return None                          # pipes, redirects, substitutions
    try:
        t = shlex.split(cmd)
    except ValueError:
        return None
    if not t or t[0] != "grep":
        return None
    s = empty()
    chars, raw, pos, vals, i = [], [], [], {}, 1
    while i < len(t):
        x = t[i]
        if x == "--":
            pos += t[i + 1:]
            break
        if x.startswith("--"):
            k, eq, v = x.partition("=")
            if x in LONG:
                chars.append(LONG[x])
            elif k in VALUED_LONG:
                if not eq:
                    i += 1
                    if i >= len(t):
                        return None
                    v = t[i]
                key = VALUED_LONG[k]
                if key == "e":
                    raw.append(v)
                elif key in vals:
                    return None
                else:
                    vals[key] = v
            else:
                return None
        elif re.fullmatch(r"-\d+", x):
            if "C" in vals:
                return None
            vals["C"] = x[1:]
        elif x.startswith("-") and len(x) > 1:
            j = 1
            while j < len(x):
                ch = x[j]
                if ch in "mABCe":
                    v = x[j + 1:]
                    if not v:
                        i += 1
                        if i >= len(t):
                            return None
                        v = t[i]
                    if ch == "e":
                        raw.append(v)
                    elif ch in vals:
                        return None
                    else:
                        vals[ch] = v
                    break
                chars.append(ch)
                j += 1
        else:
            pos.append(x)
        i += 1

    known = set("".join(BOOLS.values()) + "x" + OUTPUTS + FILENAMES + MODES)
    cs = set(chars)
    if cs - known:
        return None
    for key, group in (("output", OUTPUTS), ("filename", FILENAMES), ("mode", MODES)):
        hit = cs & set(group)
        if len(hit) > 1:
            return None
        s[key] = hit.pop() if hit else None
    for k, c in BOOLS.items():
        s[k] = c in cs

    if not raw:
        if not pos:
            return None
        raw, pos = [pos[0]], pos[1:]
    sp = split_pattern(raw, s["mode"])
    if sp is None:
        return None
    s["patterns"], s["anchor"], s["named"], s["mode"] = sp
    if "x" in cs:
        if s["anchor"] or s["named"]:
            return None
        s["anchor"] = "line"

    ctx = [k for k in CONTEXTS if k in vals]
    if len(ctx) > 1:
        return None
    for k, v in vals.items():
        if k in "mABC" and not v.isdigit():
            return None
    if ctx:
        s["context"], s["ctx_n"] = ctx[0], vals[ctx[0]]
    s["max"] = vals.get("m")

    if "include" in vals:
        m = re.fullmatch(r"\*\.(\w+)", vals["include"])
        if not m or not s["recursive"]:
            return None
        s["ext"] = m.group(1)
    if "exclude_dir" in vals:
        if not s["recursive"] or not re.fullmatch(r"[\w.-]+", vals["exclude_dir"]):
            return None
        s["exclude_dir"] = vals["exclude_dir"]

    globs = [a for a in pos if any(c in a for c in "*?[")]
    if globs:
        if s["recursive"] or len(pos) != 1:
            return None
        m = re.fullmatch(r"(?:(.*)/)?\*\.(\w+)", pos[0])
        if not m:
            return None
        s["path"], s["ext"] = [m.group(1) or "."], m.group(2)
        if s["path"] == [""]:
            s["path"] = ["/"]
    elif pos:
        s["path"] = [p.rstrip("/") or "/" for p in pos]
    elif not s["recursive"]:
        return None                           # would read stdin
    return s


def _q(p):
    if "'" not in p:
        return f"'{p}'"
    return '"' + p.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$").replace("`", "\\`") + '"'


def pattern_text(s):
    """The pattern exactly as it goes between the quotes."""
    if s["named"]:
        return NAMED[s["named"]][0]
    p = "|".join(s["patterns"])
    if s["anchor"] == "start":
        p = "^" + p
    elif s["anchor"] == "end":
        p += "$"
    return p


def build(s):
    """Rule engine: slots -> canonical grep command."""
    multi = len(s["patterns"]) > 1 and not s["named"]
    mode = s["mode"] or ("E" if multi else None)
    f = "".join(BOOLS[k] for k in ("recursive", "ignore_case", "line_number", "invert", "word") if s[k])
    f += "x" if s["anchor"] == "line" else ""
    f += (s["output"] or "") + (s["filename"] or "")
    f += ("s" if s["no_messages"] else "") + ("I" if s["binary"] else "") + (mode or "")
    out = ["grep"] + (["-" + f] if f else [])
    if s["max"]:
        out += ["-m", s["max"]]
    if s["context"]:
        out += ["-" + s["context"], s["ctx_n"]]
    if s["recursive"] and s["ext"]:
        out.append(f"--include='*.{s['ext']}'")
    if s["recursive"] and s["exclude_dir"]:
        out.append(f"--exclude-dir={s['exclude_dir']}")
    if multi and mode == "F":
        for p in s["patterns"]:
            out += ["-e", _q(p)]
    else:
        p = pattern_text(s)
        out += (["-e", _q(p)] if p.startswith("-") else [_q(p)])
    if s["ext"] and not s["recursive"]:
        base = s["path"][0]
        out.append(f"*.{s['ext']}" if base == "." else ("" if base == "/" else base) + f"/*.{s['ext']}")
    else:
        out += s["path"]
    return " ".join(out)


# ---------------------------------------------------------------- BIO tagging
def norm(w):
    """Token as compared against slot values: outer quotes and trailing punctuation removed."""
    return w.strip("\"'").rstrip("?,").strip("\"'")


def _ext_of(word):
    from .rules import norm_ext
    return norm_ext(word)


def quoted(text):
    """[(start_token, end_token_exclusive, inner_text)] for '...' / "..." groups in the intent."""
    toks, out, k = text.split(), [], 0
    while k < len(toks):
        w = toks[k]
        q = w[0] if w[:1] in ("'", '"') else None
        if q:
            for j in range(k, len(toks)):
                end = toks[j].rstrip("?,.")
                if (j > k or len(end) > 1) and end.endswith(q):
                    inner = " ".join(toks[k:j + 1])
                    inner = inner[1:inner.rstrip("?,.").rfind(q)]
                    out.append((k, j + 1, inner))
                    k = j
                    break
        k += 1
    return out


def tag(intent, s):
    toks = intent.split()
    tags = ["O"] * len(toks)
    low = [norm(w).lower() for w in toks]

    def mark_run(label, words):
        n = len(words)
        for k in range(len(toks) - n + 1):
            if all(tags[k + j] == "O" and low[k + j] == words[j].lower() for j in range(n)):
                for j in range(n):
                    tags[k + j] = "B-" + label
                return True
        return False

    def mark(label, ok, last=False):
        idx = range(len(toks) - 1, -1, -1) if last else range(len(toks))
        for k in idx:
            if tags[k] == "O" and ok(toks[k], low[k]):
                tags[k] = "B-" + label
                return

    # pattern: a quoted group equal to the whole pattern text, else each pattern's words
    if not s["named"]:
        whole = {pattern_text(s), "|".join(s["patterns"])} | ({s["patterns"][0]} if len(s["patterns"]) == 1 else set())
        q = next(((a, b) for a, b, inner in quoted(intent) if inner in whole), None)
        if q:
            for k in range(*q):
                tags[k] = "B-PATTERN"
        else:
            for p in s["patterns"]:
                mark_run("PATTERN", p.split())
    multi = len(s["path"]) > 1
    for p in s["path"]:
        if multi or p not in (".", "~", "/"):
            mark("PATH", lambda w, l, p=p: l.rstrip("/") == p.lower().rstrip("/"))
    if s["ext"]:
        mark("EXT", lambda w, l: _ext_of(w) == s["ext"])
    if s["exclude_dir"]:
        mark("EXCLUDE", lambda w, l: l.rstrip("/") == s["exclude_dir"].lower(), last=True)
    if s["ctx_n"]:
        mark("CTX", lambda w, l: l == s["ctx_n"])
    if s["max"]:
        mark("MAX", lambda w, l: l == s["max"])
    return toks, tags


def targets(s, intent):
    words = {norm(w).lower().rstrip("/") for w in intent.split()}
    p = s["path"]
    if p in (["."], ["~"], ["/"]):
        pd = p[0]
    else:
        pd = "tagged" if all(x.lower() in words for x in p) else "lex"
    t = {"mode": s["mode"] or "none", "anchor": s["anchor"] or "none", "named": s["named"] or "none",
         "output": s["output"] or "none", "filename": s["filename"] or "none",
         "context": s["context"] or "none", "has_max": str(bool(s["max"])), "has_ext": str(bool(s["ext"])),
         "path_default": pd}
    for k in BOOLS:
        t[k] = str(bool(s[k]))
    return t
