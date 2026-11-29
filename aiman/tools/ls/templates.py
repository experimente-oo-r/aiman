#!/usr/bin/env python3
"""Generate intent -> `ls` command pairs for `aiman ls "<intent>"`.

Coverage follows `man ls` (GNU coreutils 9.4): -a/-A, -l/-g/-o/-n/-1, -h, -S/-t/-X/-v/-U, -r,
-u/-c/--time=birth, -R, -d, -i, -s, -F/-p, -B, -L, -I, --group-directories-first, --full-time,
--time-style=long-iso, plus globs and | head / tail / wc -l. The man page has no EXAMPLES
section, so IDIOMS holds hand-written common usage.

Most rows come from g_combo(): a verb, a path and 0-3 modifiers, written through
slots.build() so every command is canonical. g_variant() re-spells some of them
(flag order, long options) to exercise parse() normalisation.
"""
import random
import re

from aiman.tools.find.templates import EXTS

from . import slots

SEED = 42
rng = random.Random(SEED)
pairs = []

# ---------------------------------------------------------------- vocab
PATHS = [
    (".", ["", "", "", "here", "in the current directory", "in this folder", "in cwd", "in the current dir"]),
    ("/var/log", ["in /var/log", "under /var/log", "inside /var/log", "in the log directory"]),
    ("/etc", ["in /etc", "inside /etc", "in the config directory"]),
    ("/tmp", ["in /tmp", "in the temp directory", "in the tmp folder"]),
    ("~", ["in my home directory", "in ~", "in my home folder", "in home"]),
    ("~/Downloads", ["in ~/Downloads", "in my downloads folder", "in Downloads", "in the downloads directory"]),
    ("~/Documents", ["in ~/Documents", "in my documents folder", "in Documents"]),
    ("~/Desktop", ["on my desktop", "in ~/Desktop"]),
    ("/usr/bin", ["in /usr/bin", "inside /usr/bin"]),
    ("src", ["in src", "in the src directory", "inside src/", "in the source folder"]),
    ("/", ["in /", "in the root directory", "at the filesystem root"]),
    ("/srv/www", ["in /srv/www", "in the web root"]),
    ("/opt", ["in /opt", "under /opt"]),
    ("/home", ["in /home", "under /home"]),
    ("/var/lib/docker", ["in /var/lib/docker"]),
    ("projects/api", ["in projects/api", "inside projects/api"]),
]
FILES = ["/etc/passwd", "/etc/hosts", "~/.bashrc", "/var/log/syslog", "/usr/bin/python3", "/etc/fstab",
         "notes.txt", "README.md", "/etc/nginx/nginx.conf", "script.sh"]
VERBS = ["list", "show", "ls", "display", "show me", "list the contents", "print", "give me", "list out", "view"]
OBJECTS = ["", "", "files", "the files", "everything", "all files", "the contents", "entries", "what's there"]
PREFIXES = ["report", "test", "backup", "img", "data", "draft", "log", "config"]
SUBSTRS = ["2024", "old", "final", "copy", "temp", "v2", "invoice", "cache"]
IGNORE_EXTS = ["pyc", "o", "swp", "log", "tmp", "json"]
IGNORE_NAMES = ["node_modules", "__pycache__", "venv", ".git", "build", "dist", "target"]


def _long(s):
    if s["format"] in (None, "1") and s["time_style"] != "full-time":
        s["format"] = "l"


def _set(**kv):
    def f(s):
        for k, v in kv.items():
            s[k] = v
    return f


def _and_long(**kv):
    def f(s):
        _set(**kv)(s)
        _long(s)
    return f


# (groups it occupies, apply(slots), phrases). "single" = needs a long listing (clashes with -1).
MODS = [
    ({"format"}, _set(format="l"), ["in long format", "with details", "with full details", "in long listing format",
                                   "with permissions and owners", "with sizes and dates", "in detail", "verbosely"]),
    ({"format", "single"}, _set(format="1"), ["one per line", "one entry per line", "in a single column",
                                              "one file per line"]),
    ({"format"}, _set(format="n"), ["with numeric user and group ids", "showing uid and gid numbers",
                                    "with numeric owners"]),
    ({"format"}, _set(format="g"), ["in long format without the owner", "with details but no owner column"]),
    ({"format"}, _set(format="o"), ["in long format without the group", "with details but no group column"]),
    ({"format", "time_style", "single"}, _set(time_style="full-time"),
     ["with full timestamps", "with full date and time", "with exact modification times", "with complete timestamps"]),
    ({"time_style", "single"}, _and_long(time_style="long-iso"), ["with ISO dates", "with dates in ISO format",
                                                                  "with long-iso timestamps"]),
    ({"all"}, _set(all="a"), ["including hidden files", "with hidden files", "including dotfiles",
                              "showing hidden files too", "with hidden ones", "including hidden entries",
                              "even hidden files"]),
    ({"all"}, _set(all="A"), ["including hidden files but not . and ..", "with dotfiles except . and ..",
                              "almost all entries", "with hidden files, without . and .."]),
    ({"human", "single"}, _and_long(human=True), ["with human-readable sizes", "with readable file sizes",
                                                  "human readable", "with sizes in KB and MB", "with friendly sizes"]),
    ({"sort", "reverse"}, _set(sort="S"), ["sorted by size", "largest first", "biggest first", "by size",
                                           "biggest to smallest", "ordered by size"]),
    ({"sort", "reverse"}, _set(sort="S", reverse=True), ["smallest first", "sorted by size, smallest first",
                                                         "smallest to largest", "by size ascending"]),
    ({"sort", "reverse"}, _set(sort="t"), ["sorted by modification time", "newest first", "most recently modified first",
                                           "by date, newest first", "latest first", "sorted by date", "by time"]),
    ({"sort", "reverse"}, _set(sort="t", reverse=True), ["oldest first", "sorted by date, oldest first",
                                                         "newest last", "by time, oldest first", "oldest to newest"]),
    ({"sort"}, _set(sort="X"), ["sorted by extension", "grouped by file type", "by extension", "ordered by suffix"]),
    ({"sort"}, _set(sort="v"), ["in natural number order", "with version sort", "sorting numbers naturally",
                                "in version order"]),
    ({"sort", "reverse"}, _set(sort="U"), ["unsorted", "in directory order", "without sorting", "in raw disk order"]),
    ({"sort", "reverse"}, _set(reverse=True), ["in reverse order", "reverse alphabetical", "Z to A",
                                               "in reverse alphabetical order"]),
    ({"sort", "time", "reverse"}, _set(sort="t", time="u"), ["sorted by access time", "most recently accessed first",
                                                             "by last access"]),
    ({"time", "single"}, _and_long(time="u"), ["showing access times", "with last access time", "with atime"]),
    ({"sort", "time", "reverse"}, _set(sort="t", time="c"), ["sorted by status change time", "by ctime",
                                                             "most recently changed metadata first"]),
    ({"time", "single"}, _and_long(time="c"), ["showing change times", "with ctime", "with status change time"]),
    ({"sort", "time", "reverse"}, _set(sort="t", time="birth"), ["sorted by creation time", "newest created first",
                                                                 "by birth time"]),
    ({"time", "single"}, _and_long(time="birth"), ["with creation time", "showing birth time", "with creation dates"]),
    ({"recursive", "directory", "glob"}, _set(recursive=True), ["recursively", "including subdirectories",
                                                                "and all subfolders", "recursing into subdirectories",
                                                                "with everything below it"]),
    ({"inode"}, _set(inode=True), ["with inode numbers", "showing inodes", "with the inode of each file"]),
    ({"blocks"}, _set(blocks=True), ["with allocated size in blocks", "showing block counts", "with disk blocks used"]),
    ({"indicator"}, _set(indicator="F"), ["with type indicators", "marking directories and executables",
                                          "with a symbol after each type", "classified"]),
    ({"indicator"}, _set(indicator="p"), ["with a slash after directories", "marking folders with /",
                                          "with trailing slashes on dirs"]),
    ({"backups"}, _set(backups=True), ["ignoring backup files ending in ~", "without ~ backup files",
                                       "skipping editor backups", "hiding files ending with ~"]),
    ({"deref"}, _set(deref=True), ["following symlinks", "dereferencing symbolic links", "resolving symlinks"]),
    ({"dirs_first"}, _set(dirs_first=True), ["with folders first", "directories first",
                                             "grouping directories before files", "dirs before files"]),
]


def _ignore_mod():
    if rng.random() < 0.5:
        e = rng.choice(IGNORE_EXTS)
        ph = rng.choice([f"ignoring {e} files", f"excluding .{e} files", f"hiding *.{e} files",
                         f"without the .{e} files", f"skipping {e} files"])
        return ph, f"*.{e}"
    n = rng.choice(IGNORE_NAMES)
    return rng.choice([f"ignoring {n}", f"excluding {n}", f"hiding {n}", f"except {n}", f"skipping {n}"]), n


# ---------------------------------------------------------------- helpers
def _path():
    p, phr = rng.choice(PATHS)
    return p, rng.choice(phr)


def join_intent(*parts):
    s = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()
    s = s.replace(" ,", ",")
    r = rng.random()
    # upper-case only the first letter: str.capitalize() would lowercase paths like ~/Downloads
    return s[:1].upper() + s[1:] if r < 0.15 else s + "?" if r < 0.2 else s


def add(intent, s):
    c = slots.build(s)
    p = slots.parse(c)
    if p is not None:
        c = slots.build(p)            # normalise e.g. -l + --full-time
    pairs.append((intent, c))


def add_raw(intent, cmd):
    pairs.append((intent, cmd))


def _mods(s, k, taken=()):
    used, phrases = set(taken), []
    for m in rng.sample(MODS, len(MODS)):
        if len(phrases) >= k:
            break
        groups, fn, phr = m
        if groups & used:
            continue
        used |= groups
        fn(s)
        phrases.append(rng.choice(phr))
    if k and "ignore" not in used and rng.random() < 0.08:
        ph, ig = _ignore_mod()
        s["ignore"] = ig
        phrases.append(ph)
    return phrases


def _joinmods(ph):
    if len(ph) < 2:
        return " ".join(ph)
    sep = rng.choice([" ", ", ", " and "])
    return sep.join(ph[:-1]) + rng.choice([sep, " and "]) + ph[-1]


def _glob():
    """-> (glob, object phrase, kind)"""
    r = rng.random()
    if r < 0.5:
        e, phr = rng.choice(list(EXTS.items()))
        return f"*.{e}", rng.choice(phr), "ext"
    if r < 0.65:
        w = rng.choice(PREFIXES)
        return f"{w}*", rng.choice([f"files starting with {w}", f"files beginning with {w}",
                                     f"names that start with {w}", f"{w}* files"]), "prefix"
    if r < 0.8:
        w = rng.choice(SUBSTRS)
        return f"*{w}*", rng.choice([f"files with {w} in the name", f"files whose name contains {w}",
                                      f"files named like *{w}*"]), "contains"
    if r < 0.92:
        return "*/", rng.choice(["only directories", "just the folders", "subdirectories only",
                                 "only the directories", "only folders", "directories only"]), "dirs"
    return ".*", rng.choice(["only hidden files", "just the dotfiles", "hidden entries only",
                             "only the hidden files"]), "hidden"


# ---------------------------------------------------------------- generators
def g_combo():
    s = slots.empty()
    p, pp = _path()
    s["path"] = [p]
    taken = set()
    obj = rng.choice(OBJECTS)
    if rng.random() < 0.3:
        g, obj, kind = _glob()
        s["glob"] = g
        taken |= {"glob", "recursive"}
        if kind in ("dirs", "hidden"):
            s["directory"] = True
            taken |= {"directory", "all"} if kind == "hidden" else {"directory"}
    k = rng.choices([0, 1, 2, 3], [5, 35, 35, 25])[0]
    ph = _joinmods(_mods(s, k, taken))
    v = rng.choice(VERBS)
    if v == "list the contents" and obj:
        v = "list"
    if rng.random() < 0.7:
        add(join_intent(v, obj, pp, ph), s)
    else:
        add(join_intent(v, obj, ph, pp), s)


def g_whats_in():
    s = slots.empty()
    p, phr = rng.choice([x for x in PATHS if x[0] != "."])
    pp = rng.choice(phr)
    s["path"] = [p]
    lead = rng.choice(["what's in", "what is in", "contents of", "what files are in"])
    where = pp.split(" ", 1)[1] if pp.startswith(("in ", "on ", "under ", "inside ", "at ")) else pp
    add(join_intent(lead, where, _joinmods(_mods(s, rng.choice([0, 1, 1, 2])))), s)


TOPN = [("t", False, ["newest", "most recently modified", "latest", "most recent", "last modified"]),
        ("t", True, ["oldest", "least recently modified"]),
        ("S", False, ["largest", "biggest", "heaviest"]),
        ("S", True, ["smallest", "tiniest"])]


def g_topn():
    s = slots.empty()
    p, pp = _path()
    s["path"] = [p]
    srt, rev, adj = rng.choice(TOPN)
    s["sort"], s["reverse"] = srt, rev
    n = str(rng.choice([3, 5, 5, 10, 10, 20, 15, 8, 2, 50]))
    s["action"], s["args"] = "| head -n {N}", {"N": n}
    a = rng.choice(adj)
    noun = "files"
    if rng.random() < 0.25:
        e, phr = rng.choice(list(EXTS.items()))
        s["glob"], noun = f"*.{e}", rng.choice(phr)
    t = rng.choice([f"show the {n} {a} {noun}", f"list the {n} {a} {noun}", f"{n} {a} {noun}",
                    f"top {n} {a} {noun}", f"which are the {n} {a} {noun}", f"the {a} {n} {noun}"])
    add(join_intent(t, pp), s)


def g_head_tail():
    s = slots.empty()
    p, pp = _path()
    s["path"] = [p]
    n = str(rng.choice([3, 5, 10, 20]))
    if rng.random() < 0.5:
        s["action"], t = "| head -n {N}", rng.choice([f"first {n} entries", f"the first {n} files", f"only {n} files"])
    else:
        s["action"], t = "| tail -n {N}", rng.choice([f"last {n} entries", f"the last {n} files alphabetically",
                                                      f"the final {n} names"])
    s["args"] = {"N": n}
    add(join_intent(rng.choice(["show", "list"]), t, pp), s)


def g_count():
    s = slots.empty()
    p, pp = _path()
    s["path"] = [p]
    s["action"] = "| wc -l"
    r = rng.random()
    if r < 0.5:
        t = rng.choice(["how many files are there", "count the files", "count entries", "number of files",
                        "how many entries are", "count items"])
    elif r < 0.7:
        e, phr = rng.choice(list(EXTS.items()))
        s["glob"] = f"*.{e}"
        ph = rng.choice(phr)
        t = rng.choice([f"how many {ph} are there", f"count the {ph}", f"number of {ph}"])
    elif r < 0.85:
        s["all"] = "A"
        t = rng.choice(["count all files including hidden ones", "how many entries including dotfiles",
                        "count everything including hidden files"])
    else:
        s["glob"], s["directory"] = "*/", True
        t = rng.choice(["how many directories are there", "count the folders", "number of subdirectories"])
    add(join_intent(t, pp), s)


def g_dir_itself():
    s = slots.empty()
    p, _ = rng.choice([x for x in PATHS if x[0] not in (".",)])
    s["path"], s["directory"], s["format"] = [p], True, "l"
    t = rng.choice([f"show permissions of the {p} directory itself", f"long listing of {p} itself, not its contents",
                    f"details of the folder {p}, not what's inside", f"show the owner of directory {p}",
                    f"permissions on {p} itself"])
    if rng.random() < 0.2:
        s["format"], s["inode"] = None, True
        t = rng.choice([f"inode number of the directory {p} itself", f"show the inode of {p} itself"])
    add(join_intent(t), s)


def g_file_info():
    s = slots.empty()
    f = rng.choice(FILES)
    s["path"] = [f]
    r = rng.random()
    if r < 0.6:
        s["format"] = "l"
        t = rng.choice([f"show details of {f}", f"permissions of {f}", f"who owns {f}", f"long listing for {f}",
                        f"is {f} a symlink", f"show size and date of {f}"])
        if rng.random() < 0.3:
            s["human"] = True
            t = rng.choice([f"how big is {f}", f"size of {f} in human readable form"])
    elif r < 0.8:
        s["inode"] = True
        t = rng.choice([f"inode number of {f}", f"show the inode of {f}"])
    else:
        s["format"], s["time_style"] = None, "full-time"
        t = rng.choice([f"exact modification time of {f}", f"full timestamp of {f}"])
    add(join_intent(t), s)


def g_multi_path():
    a, b = rng.sample([x for x in PATHS if x[0] not in (".", "/")], 2)
    s = slots.empty()
    s["path"] = [a[0], b[0]]
    ph = _joinmods(_mods(s, rng.choice([0, 1, 1, 2]), {"glob"}))
    add(join_intent(rng.choice(["list", "show"]), a[0], "and", b[0], ph), s)


INV_LONG = {}
for _k, _v in slots.LONG.items():
    INV_LONG.setdefault(_v, _k)


def g_variant():
    """A combo row re-spelled: shuffled flags, split flags or long options (same slots)."""
    n0 = len(pairs)
    g_combo()
    intent, canon = pairs.pop(n0)
    head, sep, pipe = canon.partition(" | ")
    toks = head.split(" ")
    if len(toks) < 2 or not toks[1].startswith("-") or toks[1].startswith("--"):
        pairs.append((intent, canon))
        return
    chars = list(toks[1][1:])
    rng.shuffle(chars)
    r = rng.random()
    if r < 0.4:
        flags = ["-" + "".join(chars)]
    elif r < 0.7:
        flags = ["-" + c for c in chars]
    else:
        flags = [INV_LONG.get(c, "-" + c) if rng.random() < 0.6 else "-" + c for c in chars]
    add_raw(intent, " ".join([toks[0]] + flags + toks[2:]) + (sep + pipe if sep else ""))


GENS = [(g_combo, 3200), (g_whats_in, 150), (g_topn, 400), (g_head_tail, 120), (g_count, 300),
        (g_dir_itself, 120), (g_file_info, 200), (g_multi_path, 120), (g_variant, 350)]

IDIOMS = [
    ("list everything with details, oldest first", "ls -ltr"),
    ("show all files with human readable sizes", "ls -lah"),
    ("long listing of all files including hidden with readable sizes", "ls -lah"),
    ("list files by size with readable sizes", "ls -lhS"),
    ("list only directories", "ls -d */"),
    ("count entries in the current directory", "ls | wc -l"),
    ("show the 10 most recently modified files", "ls -t | head -n 10"),
    ("show hidden files only", "ls -d .*"),
    ("long listing of /etc itself", "ls -ld /etc"),
    ("show inode numbers of files here", "ls -i"),
    ("recursively list everything under src", "ls -R src"),
    ("list files with full timestamps", "ls --full-time"),
    ("list directories first, with details", "ls -l --group-directories-first"),
    ("list all files including hidden in one column", "ls -1a"),
    ("show numeric owner ids in /home", "ls -n /home"),
    ("list /etc ignoring conf files", "ls -I '*.conf' /etc"),
    ("what did I change most recently", "ls -lt"),
    ("biggest files first in my downloads folder", "ls -lS ~/Downloads"),
    ("list hidden config files in my home directory", "ls -d ~/.*"),
    ("show everything in long format sorted by size", "ls --format=long --sort=size"),
]


def generate(seed=SEED):
    """Return unique (intent, command) pairs, deterministic for a given seed."""
    rng.seed(seed)
    pairs.clear()
    for g, n in GENS:
        for _ in range(n):
            g()
    pairs.extend(IDIOMS)
    seen, out = set(), []
    for i, c in pairs:
        i = i.strip()
        if i and i.lower() not in seen:
            seen.add(i.lower())
            out.append((i, c))
    return out
