"""find slots: command <-> slots, BIO tags for the tagger, targets for the classifiers.

parse(cmd)   -> slots dict, or None when the command is outside the schema
build(slots) -> canonical find command (the rule engine)
tag(intent, slots) -> (tokens, BIO tags)
targets(slots, intent) -> {classifier: label}
"""
import re
import shlex

FLAGS = ["iname", "name_neg", "user_neg", "empty", "follow", "xdev", "daystart"]

TIME_FLAGS = {"-mtime", "-mmin", "-atime", "-amin", "-ctime", "-cmin"}

# action templates: placeholder args become slots ({WORD},{N},{MODE},{OWNER},{DEST},{FILE})
ACTION_PATTERNS = [
    (r"^-exec grep -l '(?P<WORD>[^']+)' \{\} \+$", "-exec grep -l '{WORD}' {} +"),
    (r"^-exec chmod (?P<MODE>\d+) \{\} \+$", "-exec chmod {MODE} {} +"),
    (r"^-exec chown (?P<OWNER>\S+) \{\} \+$", "-exec chown {OWNER} {} +"),
    (r"^-exec mv -t (?P<DEST>\S+) \{\} \+$", "-exec mv -t {DEST} {} +"),
    (r"^-exec cp \{\} (?P<DEST>\S+) \\;$", "-exec cp {} {DEST} \\;"),
    (r"^-fprint (?P<FILE>\S+)$", "-fprint {FILE}"),
    (r"^-printf '%s %p\\n' \| sort -rn \| head -n (?P<N>\d+)$", "-printf '%s %p\\n' | sort -rn | head -n {N}"),
    (r"^-printf '%T@ %p\\n' \| sort -rn \| head -n (?P<N>\d+)$", "-printf '%T@ %p\\n' | sort -rn | head -n {N}"),
]


def _tok(cmd):
    return shlex.split(cmd, posix=False)


def parse(cmd):
    """Return slots dict, or None if the command uses features outside the schema."""
    pipe = ""
    if " | " in cmd:
        cmd, pipe = cmd.split(" | ", 1)
    t = _tok(cmd)
    if t[0] != "find":
        return None
    i = 1
    s = {"path": [], "follow": False, "type": None, "name": [], "iname": False, "name_neg": False,
         "size": [], "time": [], "perm": [], "user": None, "user_neg": False, "group": None,
         "maxdepth": None, "mindepth": None, "exclude": [], "daystart": False, "xdev": False,
         "empty": False, "access": None, "action": "-print", "args": {}}
    if t[i] == "-L":
        s["follow"] = True; i += 1
    while i < len(t) and not (t[i].startswith("-") or t[i] in ("\\(", "!", "\\!")):
        s["path"].append(t[i]); i += 1
    rest = t[i:]

    # exclude: [\( -name a -o -name b \) | -name a] -prune -o ... -print
    if "-prune" in rest and "-o" in rest and rest[-1] == "-print":
        k = rest.index("-prune")
        head = rest[:k]
        if head[:1] == ["-name"] and len(head) == 2:
            s["exclude"] = [head[1]]
        elif head and head[0] == "\\(" and head[-1] == "\\)":
            inner = [x for x in head[1:-1] if x not in ("-name", "-o")]
            s["exclude"] = inner
        else:
            return None
        rest = rest[k + 2:-1]          # drop '-prune -o' and trailing '-print'

    # split filters from action
    act_start = len(rest)
    for j, x in enumerate(rest):
        if x in ("-delete", "-exec", "-execdir", "-ok", "-ls", "-printf", "-print", "-print0", "-fprint", "-quit"):
            act_start = j; break
    filt, act = rest[:act_start], rest[act_start:]
    action = " ".join(act) or "-print"
    if pipe:
        action = (action + " | " + pipe) if act else "| " + pipe
    s["action"] = action
    for pat, tmpl in ACTION_PATTERNS:
        m = re.match(pat, action)
        if m:
            s["action"], s["args"] = tmpl, m.groupdict(); break

    j, neg = 0, False
    while j < len(filt):
        x = filt[j]
        nxt = filt[j + 1] if j + 1 < len(filt) else None
        if x in ("!", "\\!", "-not"):
            neg = True; j += 1; continue
        if x == "-type":
            s["type"] = nxt; j += 2
        elif x in ("-name", "-iname"):
            s["name"].append(nxt.strip("'")); s["iname"] = x == "-iname"; s["name_neg"] = neg; j += 2
        elif x == "\\(":           # multi-name OR group
            if "\\)" not in filt[j:]:
                return None
            k = filt.index("\\)", j)
            grp = filt[j + 1:k]
            if any(g not in ("-name", "-o") and not g.startswith("'") for g in grp):
                return None
            s["name"] += [g.strip("'") for g in grp if g.startswith("'")]
            j = k + 1
        elif x == "-size":
            s["size"].append(nxt); j += 2
        elif x in TIME_FLAGS:
            s["time"].append([x, nxt]); j += 2
        elif x == "-perm":
            s["perm"].append(("! " if neg else "") + nxt); j += 2
        elif x == "-user":
            s["user"] = nxt; s["user_neg"] = neg; j += 2
        elif x == "-group":
            s["group"] = nxt; j += 2
        elif x == "-maxdepth":
            s["maxdepth"] = nxt; j += 2
        elif x == "-mindepth":
            s["mindepth"] = nxt; j += 2
        elif x == "-daystart":
            s["daystart"] = True; j += 1
        elif x == "-xdev":
            s["xdev"] = True; j += 1
        elif x == "-empty":
            s["empty"] = True; j += 1
        elif x in ("-executable", "-readable", "-writable"):
            s["access"] = ("! " if neg else "") + x; j += 1
        else:
            return None            # -newer, -regex, -path, -links ... -> fallback
        if x not in ("-perm", "-user", "-name", "-iname", "-executable", "-readable", "-writable"):
            if neg:
                return None
        neg = False
    if not s["path"]:
        return None
    return s


def build(s):
    """Rule engine: slots -> canonical find command."""
    out = ["find"] + (["-L"] if s["follow"] else []) + s["path"]
    if s["daystart"]: out.append("-daystart")
    if s["xdev"]: out.append("-xdev")
    if s["mindepth"]: out += ["-mindepth", s["mindepth"]]
    if s["maxdepth"]: out += ["-maxdepth", s["maxdepth"]]
    filt = []
    if s["type"]: filt += ["-type", s["type"]]
    nm = "-iname" if s["iname"] else "-name"
    if len(s["name"]) == 1:
        filt += (["!"] if s["name_neg"] else []) + [nm, f"'{s['name'][0]}'"]
    elif len(s["name"]) > 1:
        g = []
        for k, n in enumerate(s["name"]):
            g += (["-o"] if k else []) + [nm, f"'{n}'"]
        filt += ["\\("] + g + ["\\)"]
    for z in s["size"]: filt += ["-size", z]
    for f, v in s["time"]: filt += [f, v]
    for p in s["perm"]: filt += p.split(" ")[:-1] + ["-perm", p.split(" ")[-1]]
    if s["user"]: filt += (["!"] if s["user_neg"] else []) + ["-user", s["user"]]
    if s["group"]: filt += ["-group", s["group"]]
    if s["empty"]: filt.append("-empty")
    if s["access"]: filt += s["access"].split(" ")
    action = s["action"]
    for k, v in s["args"].items():
        action = action.replace("{" + k + "}", v)
    if s["exclude"]:
        if len(s["exclude"]) == 1:
            ex = ["-name", s["exclude"][0]]
        else:
            ex = ["\\("] + sum([(["-o"] if k else []) + ["-name", e] for k, e in enumerate(s["exclude"])], []) + ["\\)"]
        return " ".join(out + ex + ["-prune", "-o"] + filt + ["-print"])
    if action == "-print":
        return " ".join(out + filt)
    if action.startswith("| "):
        return " ".join(out + filt) + " " + action
    return " ".join(out + filt + [action])


# ---------------------------------------------------------------- BIO tagging
def tag(intent, s):
    toks = intent.split()
    tags = ["O"] * len(toks)
    low = [w.lower().strip("?,.'\"") for w in toks]

    def mark(val, label, numeric_only=False):
        if not val: return
        v = str(val).lower().strip("'~+-")
        if numeric_only:
            v = re.sub(r"[^\d]", "", v)
            if not v: return
        for k, w in enumerate(low):
            if tags[k] != "O": continue
            ww = w if not numeric_only else re.sub(r"[^\d]", "", w)
            if ww == v or (not numeric_only and (w == "." + v or w.rstrip("s") == v)):
                tags[k] = "B-" + label; return

    for p in s["path"]:
        if p not in (".", "~", "/"):
            mark(p, "PATH")
    for n in s["name"]:
        core = n.replace("*", "")
        mark(core.lstrip("."), "NAME") if not n.startswith("*.") else mark(core.lstrip("."), "EXT")
    for z in s["size"]: mark(z, "SIZE", numeric_only=True)
    for _, v in s["time"]: mark(v, "TIME", numeric_only=True)
    mark(s["user"], "USER"); mark(s["group"], "GROUP")
    mark(s["maxdepth"], "DEPTH", numeric_only=True)
    for e in s["exclude"]: mark(e, "EXCLUDE")
    for k, v in s["args"].items(): mark(v, k)
    return toks, tags



def targets(s, text):
    t = {
        "type": s["type"] or "none",
        "action": s["action"],
        "path_default": "tagged" if any(p not in (".", "~", "/") for p in s["path"]) else s["path"][0],
        "time_flag": s["time"][0][0] if s["time"] else "none",
        "time_dir": (s["time"][0][1][0] if s["time"][0][1][0] in "+-" else "=") if s["time"] else "none",
        "size_dir": (s["size"][0][0] if s["size"][0][0] in "+-" else "=") if len(s["size"]) == 1 else
                    ("range" if s["size"] else "none"),
        "perm": " && ".join(s["perm"]) or "none",
        "access": s["access"] or "none",
        "name_kind": "none",
    }
    if s["name"]:
        n = s["name"][0]
        t["name_kind"] = ("ext" if n.startswith("*.") else "contains" if n.startswith("*") and n.endswith("*")
                          else "prefix" if n.endswith("*") else "exact")
    for f in FLAGS:
        t[f] = str(bool(s[f]))
    return t
