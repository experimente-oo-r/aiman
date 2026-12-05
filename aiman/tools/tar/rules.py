"""tar rules: lexicons, normalisers and assemble() -- the rule half of slot filling."""
import os
import re

from aiman.tools.ls.rules import EXT_LEX, PATH_LEX, ext_from_text, norm_ext

from .slots import ARCH_RE, BOOLS, derive, empty, ext_split

__all__ = ["EXT_LEX", "assemble"]


def _clean(w):
    w = w.strip("?,'\"")
    return w if w == "/" else w.rstrip("/") or "/"


def _archive_in(text):
    for w in text.split():
        w = _clean(w)
        if ARCH_RE.match(w):
            return w
    return None


HERE = r"\b(the current (directory|folder|dir)|this (folder|directory)|everything here)\b"


def _sources(text, tagged):
    """Tagged FILE spans plus phrase-only sources ("my home directory"), in intent order."""
    low = text.lower()
    found = []
    for f in tagged:
        i = low.find(f.lower())
        found.append((i if i >= 0 else len(low), f))
    for pat, v in PATH_LEX + [(HERE, ".")]:
        for m in re.finditer(pat, low):
            if m.start() and low[m.start() - 1] in "/~.":      # part of a literal path like ~/Downloads
                continue
            if v not in [f for _, f in found]:
                found.append((m.start(), v))
            break
    return [f for _, f in sorted(found)]


def _is_ext_exclude(word, text):
    if word.startswith("*."):
        return True
    return bool(re.search(r"(?<!\S)['\"]?" + re.escape(word) + r"['\"]?\s+files?\b", text, re.I)) \
        and norm_ext(word) in EXT_LEX.values()


def assemble(text, sp, c):
    """Predicted spans `sp` + classifier labels `c` -> (slots, error)."""
    s = empty()
    m = s["mode"] = c["mode"]
    s["compress"] = c["compress"]
    for b in BOOLS:
        s[b] = c[b] == "True"

    tagged = [_clean(a) for a in sp.get("ARCHIVE", []) if not a.startswith(".")]   # not "as a .tar.gz"
    archive = tagged[0] if tagged else _archive_in(text)
    files = [_clean(f) for f in sp.get("FILE", []) if _clean(f) != archive]
    dests = [_clean(d) for d in sp.get("DEST", [])]

    if m == "c":
        s["files"] = files = _sources(text, files) or ["."]
        if archive:
            comp = ext_split(archive)[2]
            s["compress"] = comp or s["compress"]
            if dests and "/" not in archive:
                archive = os.path.join(dests[0], archive)
        else:
            archive = derive(files, s["compress"])
            if dests:
                archive = os.path.join(dests[0], archive)
        s["archive"] = archive
    else:
        if not archive:
            return s, "no archive named (e.g. backup.tar.gz)"
        s["archive"] = archive
        s["compress"] = ext_split(archive)[2] or s["compress"]
        s["files"] = files
        s["remove_files"] = s["dated"] = False
        if c["glob"] == "ext":
            e = norm_ext(sp["EXT"][0]) if sp.get("EXT") else ext_from_text(text)
            s["glob"] = f"*.{e}" if e else None
            if s["glob"]:
                s["files"] = []

    if m == "x":
        s["dest"] = dests[0] if dests else None
        if c["strip"] == "1":
            s["strip"] = "1"
        elif c["strip"] == "num":
            n = (sp.get("N") or [None])[0]
            if n is None:
                mm = re.search(r"\b(\d+)\b", text)
                n = mm.group(1) if mm else "1"
            s["strip"] = re.sub(r"\D", "", n) or "1"
    else:
        s["keep_old"] = s["preserve"] = False

    s["exclude"] = []
    for e in sp.get("EXCLUDE", []):
        e = e.strip("'\"")
        s["exclude"].append(f"*.{norm_ext(e)}" if _is_ext_exclude(e, text) else _clean(e))

    s["action"] = c["action"] if m == "t" else "none"
    return s, None
