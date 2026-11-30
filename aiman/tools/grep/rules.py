"""grep rules: lexicons, normalisers and assemble() -- the rule half of slot filling."""
import re

from aiman.tools.ls.rules import EXT_LEX as _LS_EXT
from aiman.tools.ls.rules import PATH_LEX

from .slots import BOOLS, NAMED, empty, norm, quoted, split_pattern

PATH_LEX = [(r"\b(this|the|my|whole) (project|repo|repository|codebase|tree)\b", ".")] + PATH_LEX
DIRS = {".", "~", "/"} | {v for _, v in PATH_LEX}
HERE = r"\b(here|this (folder|directory|dir)|current (folder|directory|dir)|cwd)\b"


EXT_LEX = {**_LS_EXT, "css": "css", "stylesheets": "css", "stylesheet": "css", "php": "php", "ini": "ini",
           "toml": "toml", "cpp": "cpp", "c++": "cpp", "h": "h", "header": "h", "headers": "h", "rs": "rs",
           "ts": "ts", "rb": "rb", "golang": "go", "js": "js", "sources": None}
EXT_NOUNS = ("files", "file", "scripts", "sources", "source", "pages", "logs")


def ext_from_text(text):
    """fallback when the tagger found no EXT: '*.py', '.py' or a lexicon word before files/scripts..."""
    toks = [t.lower().strip("?,'\"") for t in text.split()]
    for i, t in enumerate(toks):
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        if t.startswith("*.") and len(t) > 2:
            return t[2:]
        if t.startswith(".") and EXT_LEX.get(t[1:]) and nxt in EXT_NOUNS:
            return EXT_LEX[t[1:]]
        if EXT_LEX.get(t) and (nxt in EXT_NOUNS or t in ("stylesheets", "logs")):
            return EXT_LEX[t]
    return None


def norm_ext(word):
    w = word.lower().strip(".?,'\"*")
    return EXT_LEX.get(w, EXT_LEX.get(w[:-1] if w.endswith("s") else w, w))


def _no(v):
    return None if v == "none" else v


def _groups(text, words):
    """Tagged words -> pattern strings: a quoted group the tagger touched is taken whole from the
    raw text (keeps spaces and regex punctuation); other contiguous tagged tokens are joined."""
    toks = text.split()
    hit, j = set(), 0
    for k, w in enumerate(toks):
        if j < len(words) and w.strip('?,"') == words[j]:
            hit.add(k)
            j += 1
    out, used = [], set()
    for a, b, inner in quoted(text):
        if hit & set(range(a, b)) and inner:
            out.append((a, inner))
            used |= set(range(a, b))
    run = []
    for k in sorted(hit - used) + [None]:
        if run and (k is None or k != run[-1] + 1 or toks[run[-1]].endswith(",")):
            out.append((run[0], norm(" ".join(toks[i] for i in run))))
            run = []
        if k is not None:
            run.append(k)
    return [p for _, p in sorted(out) if p]


def _num(sp, key, text, pats):
    v = (sp.get(key) or [None])[0]
    if v and re.sub(r"\D", "", v):
        return re.sub(r"\D", "", v)
    for m in re.finditer(pats, text):
        return m.group(1)
    return None


def assemble(text, sp, c):
    """Predicted spans `sp` + classifier labels `c` -> (slots, error)."""
    t = text.lower()
    s = empty()
    for k in BOOLS:
        s[k] = c[k] == "True"
    s["mode"], s["anchor"], s["named"] = _no(c["mode"]), _no(c["anchor"]), _no(c["named"])
    s["output"], s["filename"], s["context"] = _no(c["output"]), _no(c["filename"]), _no(c["context"])

    # pattern
    if s["named"]:
        s["anchor"] = None
        s["mode"] = s["mode"] or NAMED[s["named"]][1]
        if s["mode"] == "F":
            s["mode"] = NAMED[s["named"]][1]
    else:
        pats = _groups(text, sp.get("PATTERN", []))
        if not pats:
            q = quoted(text)
            pats = [q[0][2]] if q else []
        if not pats:
            return s, "no search pattern found; put it in quotes"
        sp1 = split_pattern(pats, s["mode"]) if len(pats) == 1 else None
        if sp1:                     # a typed regex: its own anchors / alternation / named form win
            s["patterns"], anchor, s["named"], s["mode"] = sp1
            s["anchor"] = anchor or (None if s["named"] else s["anchor"])
        elif len(pats) == 1:
            s["patterns"] = pats
        else:
            s["patterns"] = pats
            if s["mode"] not in ("E", "P", "F"):
                s["mode"] = "E"
        if s["mode"] == "F" and s["anchor"] in ("start", "end"):
            s["anchor"] = None

    # path
    paths = [norm(p).rstrip("/") or "/" for p in sp.get("PATH", [])]
    pd = c["path_default"]
    if not paths and pd in ("lex", "tagged"):
        paths = [next((v for pat, v in PATH_LEX if re.search(pat, t)), ".")]
    s["path"] = paths or [pd if pd in (".", "~", "/") else "."]

    # file filters
    if c["has_ext"] == "True" or sp.get("EXT"):
        e = norm_ext(sp["EXT"][0]) if sp.get("EXT") else ext_from_text(text)
        s["ext"] = e if e and re.fullmatch(r"\w+", e) else None
    if sp.get("EXCLUDE"):
        s["exclude_dir"] = norm(sp["EXCLUDE"][0]).rstrip("/") or None
        s["recursive"] = True
    if not s["recursive"] and not s["ext"] and any(p in DIRS for p in s["path"]):
        s["recursive"] = True                         # grep on a directory needs -r
    if s["ext"] and not s["recursive"] and s["path"] == ["."] and not re.search(HERE, t):
        s["recursive"] = True                         # "in go files" with no place: the whole tree
    if s["ext"] and not s["recursive"] and len(s["path"]) > 1:
        s["path"] = s["path"][:1]

    # numbers
    if s["context"]:
        s["ctx_n"] = _num(sp, "CTX", t, r"\b(\d+) (?:lines?|more)\b") or "2"
    if c["has_max"] == "True":
        s["max"] = _num(sp, "MAX", t, r"\b(?:first|max(?:imum)?|most|after|top|only) (\d+)\b")

    # combinations grep ignores or rejects
    if s["invert"] and s["output"] in ("l", "L"):
        s["invert"], s["output"] = False, "L" if s["output"] == "l" else "l"   # -vl is never meant
    if s["output"] in ("l", "L", "c", "q"):
        s["line_number"], s["context"], s["ctx_n"] = False, None, None
        if s["output"] in ("l", "L", "q"):
            s["filename"] = None
    if s["output"] == "q":
        s["max"] = None
    return s, None
