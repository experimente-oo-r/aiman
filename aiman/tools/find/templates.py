#!/usr/bin/env python3
"""Generate an intent -> `find` command dataset for `aiman find "<intent>"`.

Coverage is derived from the GNU find man page: tests (-name/-iname/-path/-regex,
-type, -size, -empty, -mtime/-mmin/-atime/-ctime/-newer, -perm, -user/-group,
-nouser/-nogroup, -executable/-readable/-writable, -links, -samefile), global
options (-maxdepth/-mindepth/-xdev), operators (! -o \\( \\)), -prune, and actions
(-print0, -delete, -exec ... {} + / \\;, -execdir, -ok, -ls, -printf, -quit, -fprint).

Used by aiman.tools.find.FindTool.generate().
"""
import random
import re

SEED = 42
rng = random.Random(SEED)

# ---------------------------------------------------------------- vocab
PATHS = [
    (".", ["in the current directory", "here", "in this folder", "under the current dir", "in cwd", ""]),
    ("/var/log", ["in /var/log", "under /var/log", "inside /var/log"]),
    ("/tmp", ["in /tmp", "under /tmp", "in the temp directory"]),
    ("~", ["in my home directory", "under my home folder", "in ~", "in home"]),
    ("/etc", ["in /etc", "under /etc", "in the config directory /etc"]),
    ("/home", ["under /home", "in all home directories", "in /home"]),
    ("/usr/bin", ["in /usr/bin", "under /usr/bin"]),
    ("src", ["in the src directory", "under src", "inside src/"]),
    ("/", ["on the whole system", "across the entire filesystem", "everywhere", "from root"]),
    ("/srv/www", ["in /srv/www", "under the web root /srv/www"]),
    ("/opt", ["in /opt", "under /opt"]),
]

EXTS = {
    "py": ["Python files", "python scripts", ".py files"],
    "log": ["log files", ".log files", "logs"],
    "txt": ["text files", ".txt files"],
    "conf": ["config files", ".conf files"],
    "jpg": ["JPG images", "jpg files", ".jpg photos"],
    "png": ["PNG images", ".png files"],
    "c": ["C source files", ".c files"],
    "sh": ["shell scripts", ".sh files"],
    "md": ["markdown files", ".md files"],
    "json": ["JSON files", ".json files"],
    "yaml": ["YAML files", ".yaml files"],
    "tmp": ["temp files", ".tmp files"],
    "bak": ["backup files", ".bak files"],
    "mp4": ["MP4 videos", ".mp4 files"],
    "pdf": ["PDFs", "PDF documents", ".pdf files"],
    "csv": ["CSV files", ".csv files"],
    "js": ["JavaScript files", ".js files"],
    "gz": ["gzip archives", ".gz files", "compressed .gz files"],
    "iso": ["ISO images", ".iso files"],
    "html": ["HTML files", ".html pages"],
}

NAMES = ["core", "needle", "config.yaml", "README.md", "Makefile", ".env",
         "id_rsa", "docker-compose.yml", "package.json", "nginx.conf", "hosts",
         "settings.py", "Dockerfile", ".gitignore", "notes.txt"]

SUBSTRS = ["backup", "test", "report", "2024", "draft", "cache", "old", "invoice", "temp", "log"]

SIZES = [  # (find arg, phrases)
    ("+100M", ["larger than 100MB", "bigger than 100 MB", "over 100M", "more than 100 megabytes"]),
    ("+1G", ["larger than 1GB", "bigger than 1 gigabyte", "over 1G"]),
    ("+500M", ["larger than 500MB", "over 500 MB"]),
    ("+10M", ["larger than 10MB", "over 10 megs", "bigger than 10M"]),
    ("+50k", ["larger than 50KB", "over 50k"]),
    ("-10k", ["smaller than 10KB", "under 10k", "less than 10 kilobytes"]),
    ("-1M", ["smaller than 1MB", "under a megabyte"]),
    ("+2G", ["bigger than 2GB", "over 2 gigabytes"]),
]

MTIMES = [  # (expr, phrases)
    ("-mtime -1", ["modified in the last day", "changed within the last 24 hours", "edited since yesterday"]),
    ("-mtime 0", ["modified today", "modified in the last 24 hours"]),
    ("-mtime -7", ["modified in the last week", "changed within 7 days", "edited this week"]),
    ("-mtime +30", ["older than 30 days", "not modified in 30 days", "last modified over a month ago"]),
    ("-mtime +7", ["older than a week", "not touched in 7 days", "modified more than 7 days ago"]),
    ("-mtime +90", ["older than 90 days", "not modified in 3 months"]),
    ("-mtime +365", ["older than a year", "not modified for a year"]),
    ("-mmin -60", ["modified in the last hour", "changed within 60 minutes"]),
    ("-mmin -10", ["modified in the last 10 minutes", "changed in the past 10 min"]),
    ("-mmin -30", ["modified in the last half hour", "changed in the past 30 minutes"]),
    ("-atime +90", ["not accessed in 90 days", "unused for 3 months"]),
    ("-atime -1", ["accessed in the last day", "opened within 24 hours"]),
    ("-amin -5", ["accessed in the last 5 minutes"]),
    ("-ctime -2", ["whose status changed in the last 2 days", "with metadata changed in the past 2 days"]),
    ("-cmin -15", ["whose status changed in the last 15 minutes"]),
]

TYPES = {
    "f": ["files", "regular files", "plain files"],
    "d": ["directories", "folders", "dirs", "subdirectories"],
    "l": ["symlinks", "symbolic links", "soft links"],
    "s": ["sockets", "unix sockets"],
    "p": ["named pipes", "FIFOs"],
    "b": ["block devices", "block special files"],
    "c": ["character devices", "char special files"],
}

USERS = ["root", "www-data", "alice", "bob", "postgres", "nobody", "deploy"]
GROUPS = ["staff", "www-data", "docker", "adm", "developers", "wheel"]

PERMS = [
    ("-perm 777", ["with permissions 777", "with mode 777", "that are chmod 777"]),
    ("-perm 644", ["with exactly 644 permissions", "with mode exactly 644"]),
    ("-perm 600", ["with exactly 600 permissions"]),
    ("-perm -4000", ["with the SUID bit set", "that are setuid", "with setuid permission"]),
    ("-perm -2000", ["with the SGID bit set", "that are setgid"]),
    ("-perm -1000", ["with the sticky bit set"]),
    ("-perm -o+w", ["that are world-writable", "writable by everyone", "writable by others"]),
    ("-perm /222", ["writable by somebody", "writable by anyone (owner, group or other)"]),
    ("-perm /u+x", ["executable by the owner"]),
    ("-perm -664", ["readable and writable by owner and group and readable by others"]),
    ("-perm -444", ["readable by everybody", "world-readable"]),
    ("! -perm /111", ["not executable by anyone", "without any execute bit"]),
    ("-perm -u+w,g+w", ["writable by both owner and group"]),
]

EXCLUDES = ["node_modules", ".git", "venv", "build", "__pycache__", ".cache", "vendor", "dist"]

GREP_WORDS = ["TODO", "password", "error", "FIXME", "localhost", "api_key"]

FIND_VERBS = ["find", "list", "show", "search for", "locate", "get", "look for", "show me", "find all",
              "list all", "give me", "which are the"]


def v():
    return rng.choice(FIND_VERBS)


def path():
    p, phrases = rng.choice(PATHS)
    return p, rng.choice(phrases)


def q(s):
    """single-quote a glob for the shell"""
    return "'" + s + "'"


def join_intent(*parts):
    s = " ".join(p for p in parts if p).strip()
    s = re.sub(r"\s+", " ", s)
    # random casing / punctuation noise for robustness
    r = rng.random()
    if r < 0.15:
        s = s.capitalize()
    elif r < 0.2:
        s = s + "?"
    return s


def cmd(p, *expr, pipe=None):
    c = " ".join(["find", p] + [e for e in expr if e])
    if pipe:
        c += " | " + pipe
    return c


pairs = []


def add(intent, command):
    pairs.append((intent, command))


# ---------------------------------------------------------------- generators
def g_name_ext():
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent(v(), rng.choice(phr), pp), cmd(p, "-type f", "-name", q("*." + ext)))


def g_exact_name():
    n = rng.choice(NAMES)
    p, pp = path()
    t = rng.choice([f"a file named {n}", f"the file {n}", f"where is {n}", f"{n}", f"files called {n}"])
    if t.startswith("where"):
        add(join_intent(t, pp), cmd(p, "-name", q(n)))
    else:
        add(join_intent(v(), t, pp), cmd(p, "-name", q(n)))


def g_iname():
    w = rng.choice(SUBSTRS)
    p, pp = path()
    t = rng.choice([f"files with '{w}' in the name, ignoring case",
                    f"case-insensitive search for names containing {w}",
                    f"files whose name contains {w} regardless of case"])
    add(join_intent(v(), t, pp), cmd(p, "-iname", q(f"*{w}*")))


def g_name_contains():
    w = rng.choice(SUBSTRS)
    p, pp = path()
    t = rng.choice([f"files with {w} in the name", f"files whose name contains {w}",
                    f"anything named like *{w}*"])
    add(join_intent(v(), t, pp), cmd(p, "-name", q(f"*{w}*")))


def g_name_starts():
    w = rng.choice(SUBSTRS)
    p, pp = path()
    add(join_intent(v(), f"files starting with {w}", pp), cmd(p, "-type f", "-name", q(f"{w}*")))


def g_type():
    t, phr = rng.choice(list(TYPES.items()))
    p, pp = path()
    add(join_intent(v(), "all", rng.choice(phr), pp), cmd(p, "-type", t))


def g_multi_ext():
    a, b = rng.sample(list(EXTS), 2)
    p, pp = path()
    add(join_intent(v(), f"all .{a} and .{b} files", pp),
        cmd(p, "-type f", "\\(", "-name", q("*." + a), "-o", "-name", q("*." + b), "\\)"))


def g_not_name():
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent(v(), f"files that are not {rng.choice(phr)}", pp),
        cmd(p, "-type f", "! -name", q("*." + ext)))


def g_size():
    s, phr = rng.choice(SIZES)
    p, pp = path()
    add(join_intent(v(), "files", rng.choice(phr), pp), cmd(p, "-type f", "-size", s))


def g_size_range():
    p, pp = path()
    rr =rng.choice([("+10M", "-100M", "10MB", "100MB"), ("+1M", "-10M", "1MB", "10MB"),
                     ("+100M", "-1G", "100MB", "1GB")])
    add(join_intent(v(), f"files between {rr[2]} and {rr[3]}", pp),
        cmd(p, "-type f", "-size", rr[0], "-size", rr[1]))


def g_empty():
    p, pp = path()
    kind = rng.choice([("f", ["empty files", "zero-byte files", "files with size 0"]),
                       ("d", ["empty directories", "empty folders"]),
                       ("", ["empty files and directories", "anything empty"])])
    add(join_intent(v(), rng.choice(kind[1]), pp),
        cmd(p, f"-type {kind[0]}" if kind[0] else "", "-empty"))


def g_time():
    e, phr = rng.choice(MTIMES)
    p, pp = path()
    t, tphr = rng.choice([("f", "files"), ("", "files and folders"), ("f", "")])
    obj = tphr or "files"
    add(join_intent(v(), obj, rng.choice(phr), pp), cmd(p, f"-type {t}" if t else "", e))


def g_ext_time():
    ext, phr = rng.choice(list(EXTS.items()))
    e, tp = rng.choice(MTIMES)
    p, pp = path()
    add(join_intent(v(), rng.choice(phr), rng.choice(tp), pp), cmd(p, "-type f", "-name", q("*." + ext), e))


def g_ext_size():
    ext, phr = rng.choice(list(EXTS.items()))
    s, sp = rng.choice(SIZES)
    p, pp = path()
    add(join_intent(v(), rng.choice(phr), rng.choice(sp), pp), cmd(p, "-type f", "-name", q("*." + ext), "-size", s))


def g_newer():
    ref = rng.choice(["main.c", "/etc/passwd", "build.stamp", "last_backup", "config.yaml"])
    p, pp = path()
    if rng.random() < 0.7:
        add(join_intent(v(), f"files newer than {ref}", pp), cmd(p, "-type f", "-newer", ref))
    else:
        add(join_intent(v(), f"files older than {ref}", pp), cmd(p, "-type f", "! -newer", ref))


def g_newermt():
    d = rng.choice(["2026-01-01", "2025-06-15", "2026-11-01", "yesterday", "2026-10-31 12:00"])
    p, pp = path()
    if rng.random() < 0.5:
        add(join_intent(v(), f"files modified after {d}", pp), cmd(p, "-type f", "-newermt", q(d)))
    else:
        d2 = "2026-03-31"
        add(join_intent(v(), f"files modified between 2026-01-01 and {d2}", pp),
            cmd(p, "-type f", "-newermt", q("2026-01-01"), "! -newermt", q(d2)))


def g_perm():
    e, phr = rng.choice(PERMS)
    p, pp = path()
    add(join_intent(v(), "files", rng.choice(phr), pp), cmd(p, "-type f", e))


def g_user():
    u = rng.choice(USERS)
    p, pp = path()
    add(join_intent(v(), rng.choice([f"files owned by {u}", f"files belonging to user {u}", f"{u}'s files"]), pp),
        cmd(p, "-user", u))


def g_not_user():
    u = rng.choice(USERS)
    p, pp = path()
    add(join_intent(v(), f"files not owned by {u}", pp), cmd(p, "-type f", "! -user", u))


def g_group():
    g = rng.choice(GROUPS)
    p, pp = path()
    add(join_intent(v(), f"files in group {g}", pp), cmd(p, "-group", g))


def g_orphan():
    p, pp = path()
    if rng.random() < 0.5:
        add(join_intent(v(), rng.choice(["files with no owner", "orphaned files with no valid user",
                                          "files whose user doesn't exist"]), pp), cmd(p, "-nouser"))
    else:
        add(join_intent(v(), "files with no valid group", pp), cmd(p, "-nogroup"))


def g_access():
    p, pp = path()
    k = rng.choice([("-executable", "executable files"), ("-readable", "files I can read"),
                    ("-writable", "files I can write to"), ("! -readable", "files I can't read")])
    add(join_intent(v(), k[1], pp), cmd(p, "-type f", k[0]))


def g_depth():
    p, pp = path()
    n = rng.choice([1, 2, 3])
    ext, phr = rng.choice(list(EXTS.items()))
    phrase = {1: rng.choice(["without recursing", "only at the top level", "not in subdirectories",
                             "non-recursively"]),
              2: "at most 2 levels deep", 3: "no deeper than 3 levels"}[n]
    add(join_intent(v(), rng.choice(phr), pp, phrase), cmd(p, f"-maxdepth {n}", "-type f", "-name", q("*." + ext)))


def g_mindepth():
    p, pp = path()
    add(join_intent(v(), "everything except the starting directory itself", pp), cmd(p, "-mindepth 1"))


def g_subdirs_only():
    p, pp = path()
    add(join_intent(v(), "immediate subdirectories", pp), cmd(p, "-mindepth 1", "-maxdepth 1", "-type d"))


def g_xdev():
    p, pp = path()
    add(join_intent(v(), "large files", pp, "without crossing into other filesystems"),
        cmd(p, "-xdev", "-type f", "-size", "+100M"))


def g_prune():
    ex = rng.choice(EXCLUDES)
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent(v(), rng.choice(phr), pp, rng.choice([f"excluding {ex}", f"but skip {ex}",
                                                           f"ignoring the {ex} directory"])),
        cmd(p, "-name", ex, "-prune", "-o", "-type f", "-name", q("*." + ext), "-print"))


def g_prune_two():
    a, b = rng.sample(EXCLUDES, 2)
    p, pp = path()
    add(join_intent(v(), "all files", pp, f"excluding {a} and {b}"),
        cmd(p, "\\(", "-name", a, "-o", "-name", b, "\\)", "-prune", "-o", "-type f", "-print"))


def g_path():
    p, pp = path()
    d = rng.choice(["test", "tests", "config", "migrations", "logs"])
    add(join_intent(v(), f"files under any {d} directory", pp), cmd(p, "-type f", "-path", q(f"*/{d}/*")))


def g_not_path():
    p, pp = path()
    d = rng.choice(EXCLUDES)
    add(join_intent(v(), "files", pp, f"whose path doesn't include {d}"),
        cmd(p, "-type f", "-not -path", q(f"*/{d}/*")))


def g_regex():
    p, pp = path()
    k = rng.choice([
        ("files whose name is all digits", "-regextype posix-extended", "-regex", q(".*/[0-9]+")),
        ("files named like IMG_1234.jpg", "-regextype posix-extended", "-regex", q(".*/IMG_[0-9]{4}\\.jpg")),
        ("files ending in .log or .log.N", "-regextype posix-extended", "-regex", q(".*\\.log(\\.[0-9]+)?")),
        ("jpg, jpeg or png images using a regex", "-regextype posix-extended", "-iregex", q(".*\\.(jpe?g|png)")),
    ])
    add(join_intent(v(), k[0], pp), cmd(p, "-type f", *k[1:]))


def g_links():
    p, pp = path()
    add(join_intent(v(), "files with more than one hard link", pp), cmd(p, "-type f", "-links", "+1"))


def g_samefile():
    f = rng.choice(["data.bin", "/etc/hosts", "report.pdf"])
    p, pp = path()
    add(join_intent(v(), f"all hard links to {f}", pp), cmd(p, "-samefile", f))


def g_broken_links():
    p, pp = path()
    add(join_intent(v(), rng.choice(["broken symlinks", "dangling symbolic links", "dead links"]), pp),
        cmd(p, "-xtype", "l"))


def g_follow():
    p, pp = path()
    ext, phr = rng.choice(list(EXTS.items()))
    add(join_intent(v(), rng.choice(phr), pp, "following symlinks"),
        "find -L " + p + " -type f -name " + q("*." + ext))


def g_multitype():
    p, pp = path()
    add(join_intent(v(), "files, directories and symlinks", pp), cmd(p, "-type", "f,d,l"))


# ---- actions
def g_delete():
    p, pp = path()
    choice = rng.random()
    if choice < 0.35:
        ext, phr = rng.choice(list(EXTS.items()))
        add(join_intent(rng.choice(["delete", "remove", "clean up", "get rid of"]), "all", rng.choice(phr), pp),
            cmd(p, "-type f", "-name", q("*." + ext), "-delete"))
    elif choice < 0.65:
        e, tp = rng.choice([m for m in MTIMES if "+" in m[0]])
        ext, phr = rng.choice(list(EXTS.items()))
        add(join_intent(rng.choice(["delete", "remove", "purge"]), rng.choice(phr), rng.choice(tp), pp),
            cmd(p, "-type f", "-name", q("*." + ext), e, "-delete"))
    elif choice < 0.85:
        add(join_intent(rng.choice(["delete", "remove"]), "empty directories", pp), cmd(p, "-type d", "-empty", "-delete"))
    else:
        add(join_intent(rng.choice(["delete", "remove"]), "empty files", pp), cmd(p, "-type f", "-empty", "-delete"))


def g_rm_xargs():
    n = rng.choice(["core", "*.tmp", "*.pyc", ".DS_Store", "Thumbs.db"])
    p, pp = path()
    add(join_intent("delete all", n, "files", pp, "safely handling spaces in names"),
        cmd(p, "-name", q(n), "-type f", "-print0", pipe="xargs -0 rm -f"))


def g_exec_grep():
    w = rng.choice(GREP_WORDS)
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent(rng.choice(["find", "list", "which"]), rng.choice(phr), pp, f"contain {w}"),
        cmd(p, "-type f", "-name", q("*." + ext), "-exec", "grep", "-l", q(w), "{} +"))


def g_exec_chmod():
    p, pp = path()
    k = rng.choice([("f", "644", "files"), ("d", "755", "directories"), ("f", "600", "files")])
    add(join_intent(rng.choice(["set permissions", "chmod"]), f"{k[1]} on all {k[2]}", pp),
        cmd(p, f"-type {k[0]}", "-exec", "chmod", k[1], "{} +"))


def g_exec_chown():
    u = rng.choice(USERS)
    p, pp = path()
    add(join_intent(f"change owner of all files {pp} to {u}"), cmd(p, "-type f", "-exec", "chown", u, "{} +"))


def g_exec_ls():
    s, sp = rng.choice(SIZES[:5])
    p, pp = path()
    add(join_intent(rng.choice(["show details of", "ls -l", "list with sizes"]), "files", rng.choice(sp), pp),
        cmd(p, "-type f", "-size", s, "-exec", "ls", "-lh", "{} +"))


def g_ls_action():
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent("long listing of", rng.choice(phr), pp), cmd(p, "-type f", "-name", q("*." + ext), "-ls"))


def g_exec_gzip():
    e, tp = rng.choice([m for m in MTIMES if "+" in m[0]])
    p = "/var/log"
    add(join_intent("compress log files", rng.choice(tp), "in /var/log"),
        cmd(p, "-type f", "-name", q("*.log"), e, "-exec", "gzip", "{} \\;"))


def g_exec_mv():
    ext, phr = rng.choice(list(EXTS.items()))
    dest = rng.choice(["/backup", "~/archive", "/mnt/old"])
    p, pp = path()
    add(join_intent(rng.choice(["move", "relocate"]), "all", rng.choice(phr), pp, "to", dest),
        cmd(p, "-type f", "-name", q("*." + ext), "-exec", "mv", "-t", dest, "{} +"))


def g_exec_cp():
    ext, phr = rng.choice(list(EXTS.items()))
    dest = rng.choice(["/backup", "~/copies"])
    p, pp = path()
    add(join_intent("copy all", rng.choice(phr), pp, "to", dest),
        cmd(p, "-type f", "-name", q("*." + ext), "-exec", "cp", "{}", dest, "\\;"))


def g_execdir():
    p, pp = path()
    add(join_intent("run file on every file", pp, "securely from each file's directory"),
        cmd(p, "-type f", "-execdir", "file", "{} +"))


def g_exec_file():
    p, pp = path()
    add(join_intent("run the file command on every file", pp), cmd(p, "-type f", "-exec", "file", q("{}"), "\\;"))


def g_ok():
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent("delete", rng.choice(phr), pp, rng.choice(["but ask before each one", "interactively",
                                                                "with confirmation"])),
        cmd(p, "-type f", "-name", q("*." + ext), "-ok", "rm", "{} \\;"))


def g_count():
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent(rng.choice(["count", "how many", "number of"]), rng.choice(phr), pp),
        cmd(p, "-type f", "-name", q("*." + ext), pipe="wc -l"))


def g_count_dirs():
    p, pp = path()
    add(join_intent("how many directories are", pp), cmd(p, "-type d", pipe="wc -l"))


def g_printf_size():
    p, pp = path()
    add(join_intent(v(), "file sizes in bytes with paths", pp), cmd(p, "-type f", "-printf", q("%s %p\\n")))


def g_largest():
    p, pp = path()
    n = rng.choice([5, 10, 20])
    add(join_intent(v(), f"the {n} largest files", pp),
        cmd(p, "-type f", "-printf", q("%s %p\\n"), pipe=f"sort -rn | head -n {n}"))


def g_newest():
    p, pp = path()
    n = rng.choice([5, 10])
    add(join_intent(v(), f"the {n} most recently modified files", pp),
        cmd(p, "-type f", "-printf", q("%T@ %p\\n"), pipe=f"sort -rn | head -n {n}"))


def g_printf_names():
    p, pp = path()
    add(join_intent(v(), "just the file names without directories", pp), cmd(p, "-type f", "-printf", q("%f\\n")))


def g_printf_perm():
    p, pp = path()
    add(join_intent(v(), "files with their octal permissions and owner", pp),
        cmd(p, "-type f", "-printf", q("%#m %u %p\\n")))


def g_printf_relative():
    p, pp = path()
    add(join_intent(v(), "files with paths relative to the start dir", pp), cmd(p, "-type f", "-printf", q("%P\\n")))


def g_quit():
    n = rng.choice(NAMES)
    p, pp = path()
    add(join_intent(rng.choice(["find the first", "stop at the first match for", "find just one"]), n, pp),
        cmd(p, "-name", q(n), "-print", "-quit"))


def g_fprint():
    p, pp = path()
    out = rng.choice(["/tmp/big.txt", "files.txt", "~/list.txt"])
    add(join_intent("save a list of files over 100MB", pp, "to", out), cmd(p, "-type f", "-size", "+100M", "-fprint", out))


def g_print0():
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent(v(), rng.choice(phr), pp, "null-separated for xargs"),
        cmd(p, "-type f", "-name", q("*." + ext), "-print0"))


def g_du():
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent("total size of all", rng.choice(phr), pp),
        cmd(p, "-type f", "-name", q("*." + ext), "-print0", pipe="du -ch --files0-from=- | tail -n 1"))


def g_tar():
    ext, phr = rng.choice(list(EXTS.items()))
    p, pp = path()
    add(join_intent("archive all", rng.choice(phr), pp, "into a tarball"),
        cmd(p, "-type f", "-name", q("*." + ext), "-print0", pipe="tar --null -czf archive.tar.gz -T -"))


def g_suid_report():
    add(join_intent(rng.choice(["audit", "list", "find"]), "all setuid binaries on the system"),
        "find / -xdev -type f -perm -4000 -exec ls -l {} +")


def g_world_writable_dirs():
    add(join_intent(v(), "world-writable directories without the sticky bit"),
        "find / -xdev -type d -perm -0002 ! -perm -1000")


def g_vcs_roots():
    p, pp = path()
    add(join_intent(v(), "git repositories", pp), cmd(p, "-type d", "-name", ".git", "-prune", pipe="xargs -n1 dirname"))


def g_and_user_size():
    u = rng.choice(USERS)
    s, sp = rng.choice(SIZES)
    p, pp = path()
    add(join_intent(v(), f"files owned by {u}", rng.choice(sp), pp), cmd(p, "-type f", "-user", u, "-size", s))


def g_daystart():
    p, pp = path()
    add(join_intent(v(), "files modified since midnight", pp), cmd(p, "-daystart", "-type f", "-mtime 0"))


GENS = [
    (g_name_ext, 300), (g_exact_name, 150), (g_iname, 100), (g_name_contains, 100), (g_name_starts, 60),
    (g_type, 120), (g_multi_ext, 100), (g_not_name, 60), (g_size, 180), (g_size_range, 60), (g_empty, 100),
    (g_time, 200), (g_ext_time, 200), (g_ext_size, 150), (g_newer, 80), (g_newermt, 80), (g_perm, 160),
    (g_user, 100), (g_not_user, 50), (g_group, 70), (g_orphan, 40), (g_access, 70), (g_depth, 150),
    (g_mindepth, 15), (g_subdirs_only, 30), (g_xdev, 30), (g_prune, 150), (g_prune_two, 60), (g_path, 60),
    (g_not_path, 60), (g_regex, 50), (g_links, 20), (g_samefile, 25), (g_broken_links, 35), (g_follow, 50),
    (g_multitype, 20), (g_delete, 200), (g_rm_xargs, 50), (g_exec_grep, 150), (g_exec_chmod, 50),
    (g_exec_chown, 40), (g_exec_ls, 60), (g_ls_action, 50), (g_exec_gzip, 30), (g_exec_mv, 60),
    (g_exec_cp, 50), (g_execdir, 15), (g_exec_file, 15), (g_ok, 50), (g_count, 100), (g_count_dirs, 25),
    (g_printf_size, 25), (g_largest, 50), (g_newest, 40), (g_printf_names, 25), (g_printf_perm, 25),
    (g_printf_relative, 20), (g_quit, 50), (g_fprint, 25), (g_print0, 50), (g_du, 50), (g_tar, 50),
    (g_suid_report, 5), (g_world_writable_dirs, 5), (g_vcs_roots, 30), (g_and_user_size, 60),
    (g_daystart, 20),
]

# Hand-written examples taken from the man page EXAMPLES section
MANPAGE = [
    ("delete files named core under /tmp", "find /tmp -name core -type f -print0 | xargs -0 /bin/rm -f"),
    ("run file on every file in or below the current directory", "find . -type f -exec file '{}' \\;"),
    ("files modified in the last 24 hours in my home directory", "find $HOME -mtime 0"),
    ("files in /sbin and /usr/sbin that are executable but not readable", "find /sbin /usr/sbin -executable \\! -readable -print"),
    ("files with permissions exactly 664", "find . -perm 664"),
    ("files writable by owner or group", "find . -perm /220"),
    ("files writable by both owner and group", "find . -perm -220"),
    ("files readable by everyone, writable by someone, executable by nobody", "find . -perm -444 -perm /222 \\! -perm /111"),
    ("skip src/emacs and print everything else", "find . -path ./src/emacs -prune -o -print"),
    ("find the first file named needle on the system and stop", "find / -name needle -print -quit"),
    ("files, directories and symlinks in /tmp", "find /tmp -type f,d,l"),
    ("in one pass, save setuid files to /root/suid.txt and files over 100M to /root/big.txt",
     "find / \\( -perm -4000 -fprintf /root/suid.txt '%#m %u %p\\n' \\) , \\( -size +100M -fprintf /root/big.txt '%-10s %p\\n' \\)"),
    ("find project roots in repo/ that contain .git, .svn or CVS",
     "find repo/ \\( -exec test -d '{}/.svn' \\; -or -exec test -d '{}/.git' \\; -or -exec test -d '{}/CVS' \\; \\) -print -prune"),
]


def generate(seed=SEED):
    """Return unique (intent, command) pairs, deterministic for a given seed."""
    rng.seed(seed)
    pairs.clear()
    for g, n in GENS:
        for _ in range(n):
            g()
    for i, c in MANPAGE:
        add(i, c)
    seen, out = set(), []
    for i, c in pairs:
        i = i.strip()
        if i and i.lower() not in seen:
            seen.add(i.lower())
            out.append((i, c))
    return out
