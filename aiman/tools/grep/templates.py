"""Generate intent -> `grep` command pairs for `aiman grep "<intent>"`.

Coverage follows `man grep` (GNU grep 3.11): -E/-F/-P, -i, -w, -x, -v, -n, -c, -l, -L, -o, -q,
-H/-h, -s, -I, -m, -A/-B/-C, -r with --include / --exclude-dir, anchors, alternation and a few
named patterns (IP, email, URL, blank line, digit). IDIOMS holds hand-written common usage.

Most rows come from g_combo(): a pattern phrase, a target (file, directory, extension filter)
and 0-3 modifiers, written through slots.build() so every command is canonical.
g_variant() re-spells some of them (split flags, long options) to exercise parse().
"""
import random
import re

from . import slots

SEED = 42
rng = random.Random(SEED)
pairs = []

# ---------------------------------------------------------------- vocab
WORDS = ["error", "ERROR", "TODO", "FIXME", "warning", "failed", "timeout", "password", "localhost",
         "import", "deprecated", "Exception", "Traceback", "panic", "nginx", "sshd", "root", "admin",
         "null", "undefined", "404", "500", "segfault", "debug", "api_key", "secret", "token", "user_id",
         "printf", "console.log", "127.0.0.1", "8080", "docker", "kernel", "CRITICAL", "denied", "fatal",
         "assert", "main", "HACK", "XXX", "session", "cron", "OOM", "refused", "certificate", "mysql",
         "redis", "useEffect", "getUser", "DATABASE_URL", "v2.1", "bob", "alice"]
PHRASES = ["connection refused", "permission denied", "out of memory", "no such file", "Failed password",
           "import numpy", "def main", "access denied", "disk full", "segmentation fault", "not found",
           "invalid user", "Accepted publickey", "class User", "SELECT id", "GET /api",
           "status 500", "unit test", "public static void", "use strict"]
LITERALS = ["[ERROR]", "*.tmp", "$HOME", "foo()", "1+1", "C++", "{name}", "x^2", "a|b", "(null)",
            "[WARN]", "$PATH", "a.b", "**kwargs", "${VAR}", "^_^", "[1]", "?id="]
REGEXES = ["colou?r", r"v[0-9]+\.[0-9]+", "err(or)?", "(GET|POST) /api", "user[0-9]{3}", "fo+bar",
           "[A-Z]{3}-[0-9]+", "https?://", "[0-9]+ ms", "TODO.*fix", "a.*b", "^(INFO|WARN)",
           "[0-9]{4}-[0-9]{2}-[0-9]{2}", "(cat|dog)s?", "id=[0-9]+"]
PERL = [r"\d{3}-\d{4}", r"\bfoo\b", r"(?<=id=)\d+", r"\w+@\w+", r"\d+\.\d+", r"(?i)error",
        r"\s+$", r"^\s*#"]
ANCHOR_WORDS = ["ERROR", "INFO", "import", "def", "//", "export", "Subject:", "From",
                ";", "TODO", "root", "server", "-", "WARN", "class"]

DIRS = [
    (".", ["", "", "", "here", "in this directory", "in the current folder", "in this project",
           "in the codebase", "in the repo", "in the current directory", "recursively here",
           "in all files here", "everywhere in this folder"]),
    ("/etc", ["in /etc", "under /etc", "inside /etc", "throughout /etc", "in the config directory"]),
    ("/var/log", ["in /var/log", "under /var/log", "in the log directory", "across /var/log"]),
    ("src", ["in src", "under src", "in the src directory", "inside src/", "in the source folder"]),
    ("~", ["in my home directory", "in ~", "in my home folder"]),
    ("~/projects", ["in ~/projects", "under ~/projects"]),
    ("/srv/www", ["in /srv/www", "in the web root"]),
    ("app", ["in app", "in the app folder", "under app/"]),
    ("lib", ["in lib", "inside lib"]),
    ("docs", ["in docs", "in the docs folder"]),
    ("/usr/include", ["in /usr/include", "under /usr/include"]),
    ("tests", ["in tests", "in the tests folder"]),
    ("/opt/app", ["in /opt/app", "under /opt/app"]),
]
FILES = ["/var/log/syslog", "/var/log/auth.log", "app.log", "/etc/passwd", "/etc/hosts", "config.yaml",
         "main.py", "README.md", "access.log", "notes.txt", "/etc/nginx/nginx.conf", "package.json",
         "Dockerfile", ".env", "error.log", "users.csv", "server.js", "requirements.txt",
         "/var/log/nginx/access.log", "/etc/ssh/sshd_config", "~/.bashrc", "data.json", "build.log",
         "/etc/group", "Makefile", "docker-compose.yml", "/var/log/kern.log", "index.html"]
GREP_EXTS = {
    "py": ["python files", "Python files", ".py files", "python sources"],
    "js": ["javascript files", ".js files", "JS files"],
    "ts": ["typescript files", ".ts files"],
    "go": ["go files", ".go files"],
    "rs": ["rust files", ".rs files"],
    "java": ["java files", ".java files"],
    "c": ["C files", ".c files", "C sources"],
    "h": ["header files", ".h files"],
    "sh": ["shell scripts", ".sh files"],
    "md": ["markdown files", ".md files"],
    "txt": ["text files", ".txt files"],
    "log": ["log files", ".log files", "logs"],
    "conf": ["config files", ".conf files"],
    "yaml": ["yaml files", "YAML files", ".yaml files"],
    "json": ["json files", ".json files"],
    "html": ["html files", ".html files"],
    "css": ["css files", ".css files", "stylesheets"],
    "php": ["php files", ".php files"],
    "rb": ["ruby files", ".rb files"],
    "sql": ["sql files", ".sql files"],
    "xml": ["xml files", ".xml files"],
    "ini": [".ini files", "ini files"],
    "toml": [".toml files", "toml files"],
    "cpp": [".cpp files", "C++ files"],
}
EXCLUDES = ["node_modules", ".git", "vendor", "build", "dist", "venv", "__pycache__", "target", ".venv"]
GLOB_DIRS = [".", "/var/log", "/etc", "src", "/etc/nginx", "logs", "config", "/var/log/nginx", "~"]

SEARCH = ["search for {P}", "find {P}", "grep for {P}", "grep {P}", "look for {P}", "find lines containing {P}",
          "show lines with {P}", "lines matching {P}", "find occurrences of {P}", "print lines that contain {P}",
          "show me {P}", "search {P}", "where does {P} appear", "find every line with {P}", "lines that mention {P}",
          "show lines containing {P}", "find all lines with {P}", "match {P}"]
INVERT = ["lines without {P}", "lines not containing {P}", "show lines that don't match {P}",
          "everything except lines with {P}", "filter out {P}", "exclude lines containing {P}",
          "hide lines with {P}", "show lines that do not contain {P}", "print lines not matching {P}",
          "remove lines with {P} from the output"]
OUT_FRAMES = {
    "l": ["which files contain {P}", "list files containing {P}", "files that mention {P}",
          "names of files with {P}", "just the file names with {P}", "find files that contain {P}",
          "which files have {P}", "show the files that include {P}", "list the filenames matching {P}"],
    "L": ["which files don't contain {P}", "files that do not mention {P}", "list files missing {P}",
          "files without {P}", "find files lacking {P}", "which files are missing {P}",
          "list files that don't contain {P}", "files that don't have {P}"],
    "c": ["count lines containing {P}", "how many lines contain {P}", "number of lines matching {P}",
          "count matches of {P}", "count the lines with {P}", "how many lines mention {P}"],
    "o": ["show only the matching part for {P}", "show only the matching parts of {P}", "only matching parts of {P}",
          "print just the part that matches {P}", "print only the matches of {P}", "extract {P}",
          "output just the matched text for {P}", "only print what matches {P}", "pull out {P}"],
    "q": ["check if {P} appears", "quietly test whether {P} is present", "silently check for {P}",
          "test if there is {P}", "check whether {P} exists", "exit status only: is {P} there"],
}
INV_OUT = {"c": ["count lines not containing {P}", "how many lines don't contain {P}",
                 "count lines without {P}"]}
ANCHOR_FRAMES = {
    "start": ["lines starting with {P}", "lines that begin with {P}", "lines beginning with {P}",
              "find lines that start with {P}", "show lines starting with {P}"],
    "end": ["lines ending with {P}", "lines that end in {P}", "lines ending in {P}",
            "find lines that end with {P}", "show lines ending with {P}"],
    "line": ["lines that are exactly {P}", "lines consisting only of {P}", "whole lines matching {P}",
             "lines equal to {P}", "lines that match {P} exactly"],
}
INV_ANCHOR = {"start": ["lines not starting with {P}", "lines that don't begin with {P}",
                        "skip lines starting with {P}"],
              "end": ["lines not ending with {P}", "lines that don't end in {P}"],
              "line": ["lines other than exactly {P}"]}
MODE_WRAP = {
    "F": ["the literal string {P}", "the exact text {P}", "{P} as a fixed string", "{P} literally",
          "the plain text {P}, not a regex", "the fixed string {P}", "literal {P}"],
    "E": ["the regex {P}", "the extended regex {P}", "the pattern {P}", "regular expression {P}",
          "anything matching {P}", "regex {P}", "the egrep pattern {P}"],
    "P": ["the perl regex {P}", "the PCRE pattern {P}", "perl-style regex {P}", "the perl pattern {P}",
          "pcre {P}"],
}
NAMED_NOUNS = {
    "ip": ["IP addresses", "IPv4 addresses", "ip addresses", "IPs"],
    "email": ["email addresses", "emails", "e-mail addresses", "email ids"],
    "url": ["URLs", "links", "web addresses", "http links"],
    "blank": ["empty lines", "blank lines"],
    "digit": ["lines with numbers", "lines containing digits", "lines with a digit", "numeric lines"],
    "comment": ["comment lines", "comments", "commented lines", "# comments"],
}

MODS = [  # (groups it occupies, apply(slots), phrases)
    ({"case"}, "ignore_case", ["ignoring case", "case-insensitive", "case insensitively", "in any case",
                               "regardless of case", "upper or lower case", "case insensitive",
                               "no matter the case"]),
    ({"lnum", "out"}, "line_number", ["with line numbers", "showing line numbers", "and line numbers",
                                      "with the line number", "numbering the lines", "plus line numbers"]),
    ({"word"}, "word", ["as a whole word", "as a word", "matching whole words only", "whole word only",
                        "but not as part of other words", "only as a complete word"]),
    ({"err"}, "no_messages", ["suppressing error messages", "hiding errors about unreadable files",
                              "quietly ignoring permission errors", "without error messages",
                              "silencing errors"]),
    ({"bin"}, "binary", ["skipping binary files", "ignoring binary files", "excluding binaries",
                         "but not in binary files"]),
]
CTX = {"A": ["with {N} lines after", "and the {N} lines after each match", "plus {N} lines of trailing context",
             "showing {N} lines after each hit", "with {N} lines following"],
       "B": ["with {N} lines before", "and {N} lines before each match", "with {N} lines of leading context",
             "showing {N} lines before each hit", "with the {N} preceding lines"],
       "C": ["with {N} lines of context", "with {N} lines around each match", "plus {N} lines of context",
             "showing {N} lines on either side", "with {N} lines of surrounding context",
             "including {N} lines before and after"]}
MAXP = ["only the first {N} matches", "stop after {N} matches", "at most {N} matching lines", "max {N} results",
        "just the first {N} hits", "limit to {N} matches", "first {N} matching lines only"]
FNAME = {"H": ["with file names", "showing the filename", "prefixing each line with its file",
               "including the file name"],
         "h": ["without file names", "hide the filenames", "no filename prefix", "without the file prefix"]}


# ---------------------------------------------------------------- helpers
def join_intent(*parts):
    s = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()
    s = s.replace(" ,", ",")
    r = rng.random()
    # upper-case only the first letter: str.capitalize() would lowercase paths and patterns
    return s[:1].upper() + s[1:] if r < 0.15 else s + "?" if r < 0.2 else s


def add(intent, s):
    pairs.append((intent, slots.build(s)))


def add_raw(intent, cmd):
    pairs.append((intent, cmd))


def quote(p, force=False):
    r = rng.random()
    if force or " " in p and r < 0.65 or r < 0.35:
        return f"'{p}'" if "'" not in p and rng.random() < 0.5 else f'"{p}"'
    return p


def _pattern(s):
    """Fill the pattern slots; return the phrase that names it (for a {P} frame)."""
    r = rng.random()
    if r < 0.50:
        p = rng.choice(WORDS)
        s["patterns"] = [p]
        return quote(p)
    if r < 0.62:
        p = rng.choice(PHRASES)
        s["patterns"] = [p]
        return quote(p)
    if r < 0.70:
        p = rng.choice(LITERALS)
        s["patterns"], s["mode"] = [p], "F"
        return rng.choice(MODE_WRAP["F"]).format(P=quote(p, force=True))
    if r < 0.79:
        p = rng.choice(REGEXES)
        sp = slots.split_pattern([p], "E")
        s["patterns"], s["anchor"], s["named"], s["mode"] = sp
        return rng.choice(MODE_WRAP["E"]).format(P=quote(p, force=True))
    if r < 0.83:
        p = rng.choice(PERL)
        sp = slots.split_pattern([p], "P")
        s["patterns"], s["anchor"], s["named"], s["mode"] = sp
        return rng.choice(MODE_WRAP["P"]).format(P=quote(p, force=True))
    # alternation
    k = rng.choice([2, 2, 2, 3])
    ws = rng.sample([w for w in WORDS if plain_word(w)], k)
    s["patterns"], s["mode"] = ws, "E"
    qs = [quote(w) for w in ws]
    if k == 2:
        return rng.choice(["{} or {}", "either {} or {}", "{} or {} lines"]).format(*qs)
    return rng.choice(["{}, {} or {}", "any of {}, {}, {}", "{}, {}, or {}"]).format(*qs)


def plain_word(w):
    return re.fullmatch(r"[\w.]+", w) is not None


def _target(s):
    """Fill path/ext/recursive; return the location phrase."""
    r = rng.random()
    if r < 0.38:                                  # a directory: always -r
        d, phr = rng.choice(DIRS)
        s["path"], s["recursive"] = [d], True
        return rng.choice(phr)
    if r < 0.70:                                  # one file
        f = rng.choice(FILES)
        s["path"] = [f]
        return rng.choice([f"in {f}", f"in {f}", f"inside {f}", f"from {f}", f"within {f}",
                           f"in the file {f}", f"of {f}"])
    if r < 0.76:                                  # two files
        a, b = rng.sample(FILES, 2)
        s["path"] = [a, b]
        return rng.choice([f"in {a} and {b}", f"in {a} {b}", f"across {a} and {b}"])
    e = rng.choice(list(GREP_EXTS))
    eph = rng.choice(GREP_EXTS[e])
    s["ext"] = e
    if r < 0.86:                                  # dir/*.ext, not recursive
        d = rng.choice(GLOB_DIRS)
        s["path"] = [d]
        if d == ".":
            return rng.choice([f"in {eph} here", f"in the {eph} in this folder",
                               f"in {eph} in the current directory", f"in the {eph} here"])
        return rng.choice([f"in {eph} in {d}", f"in the {eph} in {d}", f"in {d} {eph}",
                           f"in the {eph} directly in {d}"])
    d, phr = rng.choice(DIRS)                     # recursive with --include
    s["path"], s["recursive"] = [d], True
    if d == ".":
        ph = rng.choice([f"in all {eph}", f"in {eph}", f"in {eph} in the project", f"in every {eph} in the repo",
                         f"across all {eph}", f"recursively in {eph}", f"in {eph} in all subfolders"])
    else:
        dd = rng.choice(phr).split(" ", 1)[-1] if rng.random() < 0.3 else d
        ph = rng.choice([f"in {eph} under {dd}", f"in all {eph} under {dd}", f"recursively in {eph} in {dd}",
                         f"in {eph} anywhere in {dd}", f"in every {eph} in {dd} and its subfolders",
                         f"across all {eph} in {dd}"])
    if rng.random() < 0.25:
        x = rng.choice(EXCLUDES)
        s["exclude_dir"] = x
        ph += " " + rng.choice([f"excluding {x}", f"but not in {x}", f"skipping the {x} folder",
                                f"ignoring {x}", f"outside {x}", f"except {x}"])
    return ph


def _joinmods(ph):
    if len(ph) < 2:
        return " ".join(ph)
    sep = rng.choice([" ", ", ", " and "])
    return sep.join(ph[:-1]) + rng.choice([sep, " and "]) + ph[-1]


def _mods(s, k, taken):
    used, phrases = set(taken), []
    opts = list(MODS) + [("ctx", None, None), ("max", None, None), ("fname", None, None)]
    for m in rng.sample(opts, len(opts)):
        if len(phrases) >= k:
            break
        if m[0] == "ctx":
            if used & {"out", "ctx"}:
                continue
            kind = rng.choice("ABC")
            n = str(rng.choice([1, 2, 2, 3, 3, 4, 5, 10]))
            s["context"], s["ctx_n"] = kind, n
            used |= {"ctx"}
            phrases.append(rng.choice(CTX[kind]).format(N=n))
        elif m[0] == "max":
            if used & {"max", "q"}:
                continue
            n = str(rng.choice([2, 5, 10, 20, 50, 100, 1000]))
            if n == s["ctx_n"]:
                continue
            s["max"] = n
            used |= {"max"}
            phrases.append(rng.choice(MAXP).format(N=n))
        elif m[0] == "fname":
            if "fname" in used:
                continue
            many = s["recursive"] or len(s["path"]) > 1 or s["ext"]
            f = "h" if many else "H"
            s["filename"] = f
            used |= {"fname"}
            phrases.append(rng.choice(FNAME[f]))
        else:
            groups, key, phr = m
            if groups & used:
                continue
            used |= groups
            s[key] = True
            phrases.append(rng.choice(phr))
    return phrases


# ---------------------------------------------------------------- generators
def _compose(frame_phrase, loc, mods):
    r = rng.random()
    if r < 0.55:
        return join_intent(frame_phrase, loc, mods)
    if r < 0.85:
        return join_intent(frame_phrase, mods, loc)
    if loc:
        return join_intent(loc + ",", frame_phrase, mods)
    return join_intent(frame_phrase, mods)


def g_combo():
    s = slots.empty()
    P = _pattern(s)
    taken = set()
    r = rng.random()
    loc = _target(s)
    if r < 0.15:
        s["invert"] = True
        frame = rng.choice(INVERT)
    elif r < 0.33:
        out = rng.choices("lLcoq", [40, 12, 25, 12, 11])[0]
        if out == "q" and (s["recursive"] or len(s["path"]) > 1):
            out = "l"
        s["output"] = out
        frame = rng.choice(OUT_FRAMES[out])
        taken |= {"out", "fname", "lnum", "ctx"} if out in "lLq" else {"out", "ctx"}
        if out == "q":
            taken |= {"q", "max"}
    elif s["patterns"] and s["patterns"][0] in ("TODO", "FIXME", "HACK", "XXX") and rng.random() < 0.4:
        frame = rng.choice(["find {P} comments", "list all {P} comments", "show {P} comments",
                            "where are the {P} comments", "find {P} notes"])
    else:
        frame = rng.choice(SEARCH)
    if s["mode"] == "F" or s["anchor"]:
        taken |= {"word"} if s["anchor"] else set()
    k = rng.choices([0, 1, 2, 3], [25, 40, 25, 10])[0]
    ph = _joinmods(_mods(s, k, taken))
    add(_compose(frame.format(P=P), loc, ph), s)


def g_anchor():
    s = slots.empty()
    kind = rng.choices(["start", "end", "line"], [55, 25, 20])[0]
    w = rng.choice(ANCHOR_WORDS if kind != "line" else ["done", "OK", "END", "---", "true", "yes", "exit"])
    s["patterns"], s["anchor"] = [w], kind
    loc = _target(s)
    inv = rng.random() < 0.25
    s["invert"] = inv
    frame = rng.choice((INV_ANCHOR if inv else ANCHOR_FRAMES)[kind])
    P = quote(w, force=not w.isalnum())
    if rng.random() < 0.2:
        s["output"] = "c"
        frame = "count " + frame
    ph = _joinmods(_mods(s, rng.choice([0, 0, 1, 1, 2]), {"word", "out"} if s["output"] else {"word"}))
    add(_compose(frame.format(P=P), loc, ph), s)


def g_named():
    s = slots.empty()
    key = rng.choices(list(NAMED_NOUNS), [30, 25, 15, 20, 10, 20])[0]
    s["named"], s["mode"] = key, slots.NAMED[key][1]
    noun = rng.choice(NAMED_NOUNS[key])
    loc = _target(s)
    taken = set()
    if key in ("blank", "comment"):
        r = rng.random()
        if r < 0.45:
            s["invert"] = True
            frame = rng.choice(["show non-empty lines", "lines that aren't blank", "skip blank lines",
                                "print everything except empty lines", "hide blank lines", "non-blank lines"]
                               if key == "blank" else
                               [f"show the file without {noun}", f"hide {noun}", f"skip {noun}",
                                f"everything except {noun}", "uncommented lines", "lines that aren't comments",
                                f"strip {noun}", f"show active settings without {noun}"])
        elif r < 0.75:
            s["output"] = "c"
            frame = rng.choice([f"count {noun}", f"how many {noun} are there", f"number of {noun}"])
            taken |= {"out", "ctx", "lnum"}
        else:
            frame = rng.choice([f"find {noun}", f"show {noun}", f"where are the {noun}"])
            s["line_number"] = True
            frame += " " + rng.choice(["with line numbers", "and their line numbers"])
            taken |= {"lnum"}
    else:
        r = rng.random()
        if r < 0.5 and key != "digit":
            s["output"] = "o"
            frame = rng.choice([f"extract {noun}", f"extract all {noun}", f"pull out the {noun}",
                                f"print only the {noun}", f"list every {noun[:-1] if noun.endswith('s') else noun}",
                                f"get all {noun}"])
            taken |= {"out", "ctx"}
        elif r < 0.65:
            s["output"] = "l"
            frame = rng.choice([f"which files contain {noun}", f"files that have {noun}"])
            taken |= {"out", "fname", "lnum", "ctx"}
        elif r < 0.75:
            s["output"] = "c"
            frame = rng.choice([f"count lines with {noun}", f"how many lines contain {noun}"])
            taken |= {"out", "ctx", "lnum"}
        else:
            frame = rng.choice([f"find {noun}", f"lines with {noun}", f"search for {noun}", f"show {noun}"])
            if key == "digit":
                frame = rng.choice([f"find {noun}", f"show {noun}", f"print {noun}"])
    ph = _joinmods(_mods(s, rng.choice([0, 0, 1]), taken | {"word", "case"}))
    add(_compose(frame, loc, ph), s)


def g_file_first():
    """"does /etc/passwd contain bob", "search app.log for timeout" """
    s = slots.empty()
    P = _pattern(s)
    f = rng.choice(FILES)
    s["path"] = [f]
    r = rng.random()
    if r < 0.3:
        s["output"] = "q"
        t = rng.choice([f"does {f} contain {P}", f"is {P} in {f}", f"check if {f} has {P}"])
    elif r < 0.7:
        t = rng.choice([f"search {f} for {P}", f"grep {f} for {P}", f"look through {f} for {P}",
                        f"scan {f} for {P}"])
        t = join_intent(t, _joinmods(_mods(s, rng.choice([0, 1, 1, 2]), set())))
    else:
        s["output"] = "c"
        t = rng.choice([f"how many times does {P} appear in {f}", f"how many lines in {f} contain {P}",
                        f"count {P} in {f}"])
    add(join_intent(t), s)


def g_dir_first():
    s = slots.empty()
    P = _pattern(s)
    d, _ = rng.choice([x for x in DIRS if x[0] != "."])
    s["path"], s["recursive"] = [d], True
    r = rng.random()
    if r < 0.4:
        s["output"] = "l"
        t = rng.choice([f"which files in {d} contain {P}", f"find files under {d} that mention {P}",
                        f"what files in {d} reference {P}"])
    else:
        t = rng.choice([f"search {d} for {P}", f"grep {d} for {P}", f"search {d} recursively for {P}",
                        f"recursively search {d} for {P}"])
        t = join_intent(t, _joinmods(_mods(s, rng.choice([0, 1, 1, 2]), set())))
    add(join_intent(t), s)


LONGS = {}
for _k, _v in slots.LONG.items():
    LONGS.setdefault(_v, _k)


def g_variant():
    """A combo row re-spelled: split flags or long options (same slots)."""
    n0 = len(pairs)
    g_combo()
    intent, canon = pairs.pop(n0)
    toks = canon.split(" ")
    if len(toks) < 2 or not re.fullmatch(r"-[a-zA-Z]+", toks[1]):
        pairs.append((intent, canon))
        return
    chars = list(toks[1][1:])
    rng.shuffle(chars)
    flags = [LONGS.get(c, "-" + c) if rng.random() < 0.5 else "-" + c for c in chars]
    add_raw(intent, " ".join([toks[0]] + flags + toks[2:]))


GENS = [(g_combo, 3400), (g_anchor, 450), (g_named, 450), (g_file_first, 300), (g_dir_first, 250),
        (g_variant, 250)]

IDIOMS = [
    ("search for TODO recursively with line numbers", "grep -rn 'TODO' ."),
    ("find all TODO comments in the project", "grep -rn 'TODO' ."),
    ("which files mention password in /etc", "grep -rl 'password' /etc"),
    ("show config.yaml without comments", "grep -v '^#' config.yaml"),
    ("strip comment lines from /etc/ssh/sshd_config", "grep -v '^#' /etc/ssh/sshd_config"),
    ("count lines with 'Failed password' in /var/log/auth.log", "grep -c 'Failed password' /var/log/auth.log"),
    ("extract all ip addresses from access.log", "grep -oE '[0-9]{1,3}(\\.[0-9]{1,3}){3}' access.log"),
    ("does bob have an account in /etc/passwd", "grep -q 'bob' /etc/passwd"),
    ("show 3 lines of context around Traceback in app.log", "grep -C 3 'Traceback' app.log"),
    ("search python files for import os", "grep -r --include='*.py' 'import os' ."),
    ("find console.log calls in js files, skipping node_modules",
     "grep -r --include='*.js' --exclude-dir=node_modules 'console.log' ."),
    ("case insensitive search for error in /var/log/syslog", "grep -i 'error' /var/log/syslog"),
    ("lines with error or warning in app.log", "grep -E 'error|warning' app.log"),
    ("print non-empty lines of notes.txt", "grep -v '^$' notes.txt"),
    ("find the word main in main.py with line numbers", "grep -nw 'main' main.py"),
    ("first 5 lines containing fail in build.log", "grep -m 5 'fail' build.log"),
    ("list python files that don't import logging", "grep -rL --include='*.py' 'import logging' ."),
    ("grep for the literal string [ERROR] in app.log", "grep -F '[ERROR]' app.log"),
    ("search for 'connection refused' in all log files under /var/log",
     "grep -r --include='*.log' 'connection refused' /var/log"),
    ("search ERROR in the log files in /var/log", "grep 'ERROR' /var/log/*.log"),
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
