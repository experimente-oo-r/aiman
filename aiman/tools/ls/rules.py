"""ls rules: lexicons, normalisers and assemble() -- the rule half of slot filling."""
import re

from aiman.tools.find.rules import EXT_LEX as _FIND_EXT

from .slots import FLAGS, empty

EXT_LEX = {**_FIND_EXT, "pyc": "pyc", "o": "o", "swp": "swp", "jsx": "jsx", "tsx": "tsx", "deb": "deb",
           "images": "jpg", "photos": "jpg", "videos": "mp4", "spreadsheets": "csv"}

PATH_LEX = [
    (r"\bdownloads?( folder| directory| dir)?\b", "~/Downloads"),
    (r"\bdocuments( folder| directory| dir)?\b", "~/Documents"),
    (r"\bdesktop( folder| directory)?\b", "~/Desktop"),
    (r"\bpictures( folder| directory)?\b", "~/Pictures"),
    (r"\b(temp|tmp|temporary) (folder|directory|dir)\b", "/tmp"),
    (r"\b(system logs?|log (folder|directory|dir))\b", "/var/log"),
    (r"\b(config|configuration|etc) (folder|directory|dir)\b", "/etc"),
    (r"\bweb root\b", "/srv/www"),
    (r"\b(src|source) (folder|directory|dir)\b", "src"),
    (r"\bhome (folder|directory|dir)s?\b|\bin home\b", "~"),
    (r"\broot (folder|directory|dir)\b|\bfilesystem root\b", "/"),
]

IGNORE_CUE = r"(?:ignoring|excluding|except|hiding|without|skip|skipping)"


def norm_ext(word):
    w = word.lower().strip(".?,'\"*")
    return EXT_LEX.get(w, EXT_LEX.get(w[:-1] if w.endswith("s") else w, w))


def ext_from_text(text, skip_after_cue=True):
    """fallback when the tagger found no EXT: first lexicon word before files/scripts/images..."""
    toks = [t.lower().strip("?,") for t in text.split()]
    for i, t in enumerate(toks):
        if skip_after_cue and i and re.fullmatch(IGNORE_CUE, toks[i - 1]):
            continue
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        if t.startswith("*.") and len(t) > 2:
            return t[2:]
        if t.startswith(".") and t[1:] in EXT_LEX:
            return EXT_LEX[t[1:]]
        if t in EXT_LEX and nxt in ("files", "file", "scripts", "images", "photos", "videos",
                                    "documents", "sources", "source", "archives", "pages", "logs"):
            return EXT_LEX[t]
    return None


def _no(v):
    return None if v == "none" else v


def assemble(text, sp, c):
    """Predicted spans `sp` + classifier labels `c` -> (slots, error)."""
    t = text.lower()
    s = empty()
    for f in FLAGS:
        s[f] = c[f] == "True"
    s["format"], s["all"], s["sort"] = _no(c["format"]), _no(c["all"]), _no(c["sort"])
    s["time"], s["indicator"], s["time_style"] = _no(c["time_field"]), _no(c["indicator"]), _no(c["time_style"])

    # path
    paths = [p.rstrip("/") or "/" for p in sp.get("PATH", [])]
    if not paths and c["path_default"] in ("lex", "tagged"):
        paths = [next((v for pat, v in PATH_LEX if re.search(pat, t)), ".")]
    s["path"] = paths or [c["path_default"] if c["path_default"] in (".", "~", "/") else "."]

    # glob
    kind = c["glob_kind"]
    if kind == "ext":
        e = norm_ext(sp["EXT"][0]) if sp.get("EXT") else ext_from_text(text)
        s["glob"] = f"*.{e}" if e else None
    elif kind in ("prefix", "contains") and sp.get("NAME"):
        w = sp["NAME"][0].strip("'*")
        s["glob"] = f"{w}*" if kind == "prefix" else f"*{w}*"
    elif kind == "dirs":
        s["glob"], s["directory"] = "*/", True
    elif kind == "hidden":
        s["glob"], s["directory"] = ".*", True
    if s["glob"] and len(s["path"]) > 1:
        s["path"] = s["path"][:1]
    if s["glob"] and s["recursive"] and kind not in ("dirs", "hidden"):
        return s, "ls can't filter by name recursively; try: aiman find"

    # ignore
    if c["ignore_kind"] != "none":
        ig = sp.get("IGNORE", [None])[0]
        if c["ignore_kind"] == "ext":
            if ig is None:
                m = re.search(IGNORE_CUE + r"\s+(?:the\s+|all\s+)?(\S+)", t)
                ig = m.group(1) if m else None
            s["ignore"] = f"*.{norm_ext(ig)}" if ig else None
        else:
            s["ignore"] = ig.strip("'\"") if ig else None

    # -h needs a size column
    if s["human"] and s["format"] in (None, "1") and not s["blocks"]:
        s["format"] = "l"

    # action
    s["action"] = c["action"]
    if "{N}" in s["action"]:
        n = (sp.get("N") or [None])[0]
        if n is None:
            m = re.search(r"\b(\d+)\b", text)
            n = m.group(1) if m else "10"
        s["args"] = {"N": re.sub(r"\D", "", n) or "10"}
    return s, None
