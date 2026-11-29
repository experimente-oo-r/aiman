"""find rules: lexicons, value normalisers and assemble() -- the rule half of slot filling."""
import os
import re

from .slots import FLAGS

# ---------------------------------------------------------------- lexicons
EXT_LEX = {"python": "py", "py": "py", "javascript": "js", "js": "js", "markdown": "md", "md": "md",
           "log": "log", "logs": "log", "text": "txt", "txt": "txt", "config": "conf", "conf": "conf",
           "jpg": "jpg", "jpeg": "jpg", "png": "png", "c": "c", "shell": "sh", "sh": "sh", "json": "json",
           "yaml": "yaml", "yml": "yaml", "temp": "tmp", "tmp": "tmp", "backup": "bak", "bak": "bak",
           "mp4": "mp4", "pdf": "pdf", "pdfs": "pdf", "csv": "csv", "gzip": "gz", "gz": "gz",
           "iso": "iso", "html": "html", "go": "go", "rust": "rs", "java": "java", "ruby": "rb",
           "typescript": "ts", "sql": "sql", "xml": "xml", "mp3": "mp3", "zip": "zip", "docx": "docx"}

SIZE_UNIT = [(r"(gb|g|gig|gigs|gigabytes?)$", "G"), (r"(mb|m|meg|megs|megabytes?)$", "M"),
             (r"(kb|k|kilobytes?)$", "k"), (r"(bytes?|b)$", "c")]

DAY_UNITS = {"minute": 1 / 1440, "min": 1 / 1440, "hour": 1 / 24, "day": 1, "week": 7, "month": 30, "year": 365}
MIN_UNITS = {"minute": 1, "min": 1, "hour": 60, "day": 1440}
WORDNUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "half": 0.5}


def norm_ext(word):
    w = word.lower().strip(".?,'\"")
    w = re.sub(r"^\*?\.", "", w)
    return EXT_LEX.get(w, EXT_LEX.get(w.rstrip("s"), w))


def exts_from_text(text):
    """fallback when tagger found no EXT: scan for lexicon words before 'files/scripts/images...'"""
    toks = [t.lower().strip("?,") for t in text.split()]
    out = []
    for i, t in enumerate(toks):
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        if t.startswith("*.") and len(t) > 2:
            out.append(t[2:])
        elif t.startswith(".") and len(t) > 1 and t[1:] in EXT_LEX:
            out.append(EXT_LEX[t[1:]])
        elif t in EXT_LEX and nxt in ("files", "file", "scripts", "images", "photos", "videos", "documents",
                                      "source", "archives", "pages", "logs", "and"):
            out.append(EXT_LEX[t])
        elif t in ("pdfs", "logs") and t not in out:
            out.append(EXT_LEX[t])
    return list(dict.fromkeys(out))


def norm_size(span, text):
    """'100MB' -> '100M'; handles '100 MB' via following token; 'a megabyte' -> '1M'"""
    s = span.lower()
    m = re.match(r"^(\d+)\s*([a-z]*)$", s)
    if not m:
        return None
    n, u = m.groups()
    if not u:  # unit in next token
        after = re.search(re.escape(span) + r"\s+(\w+)", text, re.I)
        u = after.group(1).lower() if after else "m"
    for pat, unit in SIZE_UNIT:
        if re.search(pat, u):
            return n + unit
    return n + "M"


def size_without_number(text):
    t = text.lower()
    for word, unit in [("gigabyte", "G"), ("megabyte", "M"), ("kilobyte", "k")]:
        if re.search(rf"\ba {word}\b", t):
            return "1" + unit
    if re.search(r"\b(large|big|huge)\b", t):
        return "100M"
    return None


def norm_time(text, flag, span=None):
    """number of units for `flag` (-mtime/-atime/-ctime: days, -mmin/...: minutes)"""
    t = text.lower()
    units = MIN_UNITS if flag.endswith("min") else DAY_UNITS
    if span is not None:
        m = re.search(re.escape(span) + r"\s*-?\s*(\w+)", t)
        n = float(re.sub(r"\D", "", span) or 1)
        unit = m.group(1) if m else ("minute" if flag.endswith("min") else "day")
    elif re.search(r"\b(\d+)\s*(minute|min|hour|day|week|month|year)", t):  # untagged number
        m = re.search(r"\b(\d+)\s*(minute|min|hour|day|week|month|year)", t)
        n, unit = float(m.group(1)), m.group(2)
    else:  # 'a week', 'a month', 'half hour', 'yesterday', 'today'
        if "yesterday" in t or re.search(r"\b(last|past) day\b", t):
            return "1"
        if "today" in t or "midnight" in t:
            return "0"
        m = re.search(r"\b(a|an|one|two|three|half)\s+(?:a\s+)?(minute|min|hour|day|week|month|year)", t)
        if not m:
            m2 = re.search(r"\b(last|past|this|the)\s+(minute|hour|day|week|month|year)", t)
            if not m2:
                return None
            n, unit = 1, m2.group(2)
        else:
            n, unit = WORDNUM[m.group(1)], m.group(2)
    unit = unit.rstrip("s")
    for k, f in units.items():
        if unit.startswith(k):
            v = n * f
            return str(max(int(round(v)), 0)) if v >= 1 or flag.endswith("min") else "1"
    return str(int(n))



PATH_LEX = [(r"\ball home directories\b", "/home"), (r"\btemp(orary)? directory\b", "/tmp"),
            (r"(\bin|under|inside)\s+~(\s|\?|$)", "~"), (r"\bmy home (directory|folder|dir)\b", "~"),
            (r"\bhome( folder| directory)?(\s|\?|$)", "~"),
            (r"\b(whole system|entire filesystem|everywhere|from root)\b", "/")]


def _exts(text, paths):
    """extensions from text, ignoring words used as a directory ('in logs')"""
    return [e for e in exts_from_text(" ".join(w for w in text.split() if w.strip("?,") not in paths))]



def assemble(text, sp, c):
    """Predicted spans `sp` + classifier labels `c` -> (slots, error)."""
    t = text.lower()
    s = {"path": [], "follow": False, "type": None, "name": [], "iname": False, "name_neg": False,
         "size": [], "time": [], "perm": [], "user": None, "user_neg": False, "group": None,
         "maxdepth": None, "mindepth": None, "exclude": [], "daystart": False, "xdev": False,
         "empty": False, "access": None, "action": c["action"], "args": {}}
    for f in FLAGS:
        s[f] = c[f] == "True"

    # path
    paths = [p.rstrip("/") if p not in ("/",) else p for p in sp.get("PATH", [])]
    if not paths:
        m = re.search(r"\b(?:in|under|inside|from)\s+(\w[\w.-]*/)", text)   # 'src/'
        paths = [m.group(1).rstrip("/")] if m else []
    if not paths:   # bare dir name that exists on this machine: "in logs"
        for m in re.finditer(r"\b(?:in|under|inside|from)\s+([\w.-]+)", text):
            if m.group(1) not in (".", "..", "the", "my", "all", "this") and os.path.isdir(m.group(1)):
                paths = [m.group(1)]; break
    if not paths:
        for pat, val in PATH_LEX:
            if re.search(pat, t):
                paths = [val]; break
    s["path"] = paths or [c["path_default"] if c["path_default"] != "tagged" else "."]

    s["type"] = None if c["type"] == "none" else c["type"]

    # name
    kind = c["name_kind"]
    if kind == "none" and (sp.get("EXT") or _exts(text, paths)):
        kind = "ext"
    if kind == "ext":
        exts = [norm_ext(e) for e in sp.get("EXT", []) if e not in paths] or _exts(text, paths)
        s["name"] = [f"*.{e}" for e in dict.fromkeys(exts)]
    elif kind in ("contains", "prefix", "exact") and sp.get("NAME"):
        w = sp["NAME"][0].strip("'*")
        s["name"] = [{"contains": f"*{w}*", "prefix": f"{w}*", "exact": w}[kind]]

    # size
    sizes = [norm_size(x, text) for x in sp.get("SIZE", [])]
    sizes = [x for x in sizes if x]
    if c["size_dir"] == "range" and len(sizes) >= 2:
        s["size"] = ["+" + sizes[0], "-" + sizes[1]]
    elif c["size_dir"] != "none":
        v = sizes[0] if sizes else size_without_number(text)
        if v:
            s["size"] = [("" if c["size_dir"] == "=" else c["size_dir"]) + v]

    # time
    if c["time_flag"] != "none":
        v = norm_time(text, c["time_flag"], sp["TIME"][0] if "TIME" in sp else None)
        if v is not None:
            s["time"] = [[c["time_flag"], ("" if c["time_dir"] == "=" else c["time_dir"]) + v]]

    s["perm"] = [] if c["perm"] == "none" else c["perm"].split(" && ")
    s["access"] = None if c["access"] == "none" else c["access"]
    s["user"] = next((u for u in [x[:-2] if x.endswith("'s") else x for x in sp.get("USER", [])]
                      if re.search(rf"(owned by|belonging to|user|not owned by)\s+{re.escape(u)}\b|\b{re.escape(u)}'s\b",
                                   text, re.I)), None)
    s["group"] = (sp.get("GROUP") or [None])[0]
    s["exclude"] = sp.get("EXCLUDE", [])
    m = re.search(r"\b(?:excluding|skip|ignoring the|ignoring)\s+([\w./-]+)(?:\s+and\s+([\w./-]+))?", text)
    if m:
        found = [x for x in m.groups() if x and x not in ("directory", "the", "case")]
        if found:
            s["exclude"] = found

    # depth
    if sp.get("DEPTH"):
        s["maxdepth"] = re.sub(r"\D", "", sp["DEPTH"][0]) or None
    elif re.search(r"non-recursive|without recursing|top level|not in subdirectories|immediate", t):
        s["maxdepth"] = "1"
    if re.search(r"immediate subdirectories|except the starting directory", t):
        s["mindepth"] = "1"

    # action args
    need = re.findall(r"\{([A-Z]+)\}", s["action"])
    for k in need:
        v = (sp.get(k) or (sp.get("USER") if k == "OWNER" else None) or [None])[0]
        if v is None:
            if k in ("DEST", "FILE"):
                m = re.search(r"\bto\s+(\S+)\s*$", text); v = m.group(1) if m else None
            if v is None and k == "N":
                m = re.search(r"\b(\d+)\b", text); v = m.group(1) if m else "10"
            if v is None:
                return s, f"missing value for {k}"
        if k == "OWNER" and s["user"] == v:
            s["user"] = None
        s["args"][k] = v.strip("'\"")
    return s, None
