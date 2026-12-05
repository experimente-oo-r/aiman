#!/usr/bin/env python3
"""Generate intent -> `tar` command pairs for `aiman tar "<intent>"`.

Coverage follows `man tar` (GNU tar 1.35) for the everyday subset: -c/-x/-t, -z/-j/-J/--zstd,
-v, -f, -C, -k, -p, --exclude, --strip-components, --wildcards, --remove-files, a dated
archive name, and `| wc -l` on a listing. IDIOMS holds hand-written common usage.

Rows are written through slots.build() so commands are canonical; g_variant() re-spells
some (dashless bundles, split flags, long options, -a, dropped read-side compression letter).
"""
import random
import re

from aiman.tools.find.templates import EXTS

from . import slots

SEED = 42
rng = random.Random(SEED)
pairs = []

# ---------------------------------------------------------------- vocab
# (path, phrases). Phrases without the literal path are resolved by rules.PATH_LEX.
SOURCES = [
    ("/etc", ["/etc", "/etc", "the /etc directory", "the config directory"]),
    ("/var/log", ["/var/log", "/var/log", "the log directory"]),
    ("~", ["my home directory", "my home folder", "~"]),
    ("~/Documents", ["~/Documents", "my documents folder", "Documents"]),
    ("~/Downloads", ["~/Downloads", "my downloads folder"]),
    ("~/Pictures", ["~/Pictures", "my pictures folder"]),
    ("/srv/www", ["/srv/www", "the web root"]),
    ("/var/www/html", ["/var/www/html"]),
    ("src", ["src", "src/", "the src directory", "the source folder"]),
    ("project", ["project", "the project folder", "project/"]),
    ("logs", ["logs", "the logs folder", "logs/"]),
    ("data", ["data", "the data directory"]),
    ("build", ["build", "the build folder"]),
    ("dist", ["dist", "the dist directory"]),
    ("photos", ["photos", "the photos folder"]),
    ("notes.txt", ["notes.txt"]),
    ("config.yml", ["config.yml"]),
    ("db.sql", ["db.sql", "the db.sql dump"]),
    ("/opt/app", ["/opt/app"]),
    ("~/.config", ["~/.config"]),
    ("/home/alice", ["/home/alice"]),
    ("site", ["site", "the site folder"]),
    (".", ["the current directory", "this folder", "everything here", "the current folder"]),
]
NAMES = ["backup", "site", "logs", "project", "release", "data", "photos", "etc-backup", "src", "dump",
         "archive", "configs", "home-backup", "web", "app", "docs", "snapshot", "files", "bundle", "v1.2"]
EXT_BY = {"z": [".tar.gz", ".tar.gz", ".tgz"], "j": [".tar.bz2", ".tbz2"], "J": [".tar.xz", ".txz"],
          "zstd": [".tar.zst"], "none": [".tar"]}
OUTDIRS = ["/backups", "~/backups", "/tmp", "/mnt/usb", "/var/backups", "~/archives", "/srv/backup"]
DESTS = ["/opt", "/tmp", "~/src", "/srv/www", "/tmp/out", "~/projects", "/usr/local", "restored",
         "out", "/mnt/data", "~/Downloads", "/var/www", "extracted", "/opt/app"]
MEMBERS = ["etc/hosts", "config.yml", "README.md", "src/main.c", "home/alice/.bashrc", "etc/nginx/nginx.conf",
           "data/users.csv", "docs/index.html", "app/settings.py", "package.json", "var/log/syslog"]
EXCL_NAMES = ["node_modules", ".git", "__pycache__", "venv", "build", "cache", "tmp", ".cache", "target", "dist"]
EXCL_EXTS = ["log", "tmp", "pyc", "o", "swp", "bak", "mp4", "iso", "jpg", "zip"]

COMP_PH = {
    "z": ["gzipped", "with gzip", "compressed with gzip", "gzip-compressed", "as a .tar.gz", "as a tgz",
          "using gzip", "compressed", "as a gzip tarball"],
    "j": ["with bzip2", "bzip2-compressed", "compressed with bzip2", "as a .tar.bz2", "using bzip2", "bz2"],
    "J": ["with xz", "xz-compressed", "compressed with xz", "as a .tar.xz", "using xz", "with xz compression"],
    "zstd": ["with zstd", "zstd-compressed", "using zstandard", "as a .tar.zst", "compressed with zstd",
             "with zstandard compression"],
    "none": ["uncompressed", "without compression", "as a plain tar", "as a .tar file", "with no compression",
             "as a plain tarball"],
}
CREATE_VERBS = ["create a tar archive of", "archive", "compress", "tar up", "make a tarball of", "pack",
                "bundle", "back up", "create a backup of", "zip up", "tar", "create an archive of",
                "make an archive of", "package", "put", "create a tarball from", "archive up"]
CREATE_VERBS_PLAIN = ["create a tar archive of", "archive", "tar up", "make a tarball of", "pack", "bundle",
                      "tar", "create an archive of", "package", "put"]
INTO = ["into", "as", "to", "named", "called", "in", "into a file called"]
EXTRACT_VERBS = ["extract", "unpack", "untar", "decompress", "unzip", "expand", "extract the contents of",
                 "unarchive", "open", "extract files from", "uncompress", "unpack the archive", "restore"]
LIST_VERBS = ["list the contents of", "show what's in", "what files are in", "list files in", "peek inside",
              "show the files inside", "view the contents of", "what's inside", "list", "show the contents of",
              "list everything in", "what's in"]
VERBOSE_C = ["verbosely", "showing each file", "with verbose output", "listing files as they're added",
             "and show progress", "printing every file"]
VERBOSE_X = ["verbosely", "showing each file", "with verbose output", "listing files as they're extracted",
             "and show progress", "printing every file name"]
VERBOSE_T = ["with details", "with permissions and sizes", "in long format", "verbosely", "with sizes and dates",
             "with owners and timestamps"]


# ---------------------------------------------------------------- helpers
def join_intent(*parts):
    s = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()
    s = s.replace(" ,", ",")
    r = rng.random()
    return s[:1].upper() + s[1:] if r < 0.15 else s + "?" if r < 0.2 else s


def add(intent, s):
    c = slots.build(s)
    p = slots.parse(c)
    pairs.append((intent, slots.build(p) if p else c))


def add_raw(intent, cmd):
    pairs.append((intent, cmd))


def _new(mode):
    s = slots.empty()
    s["mode"] = mode
    return s


def _comp():
    return rng.choices(["z", "j", "J", "zstd", "none"], [50, 10, 15, 10, 15])[0]


def _archive(comp, dirs=0.25):
    name = rng.choice(NAMES) + rng.choice(EXT_BY[comp])
    if rng.random() < dirs:
        name = rng.choice(OUTDIRS) + "/" + name
    return name


def _joinmods(ph):
    ph = [p for p in ph if p]
    if len(ph) < 2:
        return " ".join(ph)
    sep = rng.choice([" ", ", ", " and "])
    return sep.join(ph[:-1]) + rng.choice([sep, " and "]) + ph[-1]


def _exclude_phrase(s):
    out = []
    for _ in range(rng.choice([1, 1, 1, 2])):
        if rng.random() < 0.5:
            n = rng.choice(EXCL_NAMES)
            if n in s["exclude"]:
                continue
            s["exclude"].append(n)
            out.append(n)
        else:
            e = rng.choice(EXCL_EXTS)
            if f"*.{e}" in s["exclude"]:
                continue
            s["exclude"].append(f"*.{e}")
            out.append(rng.choice([f"{e} files", f".{e} files", f"*.{e}", f"the .{e} files", f"all {e} files"]))
    if not out:
        return ""
    cue = rng.choice(["excluding", "but exclude", "without", "skipping", "leaving out", "except", "ignoring"])
    return cue + " " + " and ".join(out)


# ---------------------------------------------------------------- generators
def g_create():
    s = _new("c")
    srcs = rng.sample(SOURCES, rng.choices([1, 2], [85, 15])[0])
    s["files"] = [p for p, _ in srcs]
    src_ph = " and ".join(rng.choice(ph) for _, ph in srcs)
    comp = _comp()
    s["compress"] = comp
    mods = []
    named = rng.random() < 0.55
    if named:
        s["archive"] = _archive(comp)
        arch_ph = rng.choice(INTO) + " " + s["archive"]
        comp_ph = rng.choice(COMP_PH[comp]) if rng.random() < 0.25 else ""
    else:
        s["archive"] = slots.derive(s["files"], comp)
        arch_ph = ""
        if rng.random() < 0.35:
            d = rng.choice(OUTDIRS)
            s["archive"] = d + "/" + s["archive"]
            arch_ph = rng.choice(["into", "to", "and save it in", "and put it in", "in"]) + " " + d
        # unnamed archives default to gzip unless a compression is said
        comp_ph = rng.choice(COMP_PH[comp]) if comp != "z" or rng.random() < 0.6 else ""
    if rng.random() < 0.12:
        s["dated"] = True
        mods.append(rng.choice(["with today's date in the name", "with the date in the filename", "dated",
                                "stamped with today's date", "with a date stamp"]))
    if rng.random() < 0.22:
        s["verbose"] = True
        mods.append(rng.choice(VERBOSE_C))
    if rng.random() < 0.15:
        mods.append(_exclude_phrase(s))
    if rng.random() < 0.07:
        s["remove_files"] = True
        mods.append(rng.choice(["and delete the originals", "then remove the source files",
                                "removing the files after archiving", "and delete the files afterwards",
                                "deleting the source when done"]))
    verbs = CREATE_VERBS if comp != "none" else CREATE_VERBS_PLAIN
    v = rng.choice(verbs)
    r = rng.random()
    if named and r < 0.2:
        lead = rng.choice(["create", "make", "build", "create the archive", "make a tarball"])
        prep = rng.choice(["from", "of", "containing", "with"])
        add(join_intent(lead, s["archive"], comp_ph, prep, src_ph, _joinmods(mods)), s)
    elif r < 0.6:
        add(join_intent(v, src_ph, comp_ph, arch_ph, _joinmods(mods)), s)
    else:
        add(join_intent(v, src_ph, arch_ph, comp_ph, _joinmods(mods)), s)


def g_extract():
    s = _new("x")
    comp = _comp()
    s["compress"] = comp
    s["archive"] = _archive(comp, dirs=0.2)
    lead = rng.choice(EXTRACT_VERBS)
    what = s["archive"]
    mods = []
    r = rng.random()
    if r < 0.12:
        s["files"] = rng.sample(MEMBERS, rng.choice([1, 1, 2]))
        lead = rng.choice(["extract", "pull out", "get", "extract only", "restore just", "unpack only"])
        what = " and ".join(s["files"]) + " " + rng.choice(["from", "out of"]) + " " + s["archive"]
    elif r < 0.22:
        e, phr = rng.choice(list(EXTS.items()))
        s["glob"] = f"*.{e}"
        lead = rng.choice(["extract", "extract only", "pull out", "unpack only", "get"])
        what = rng.choice(["the ", "all the ", "only the ", "just the ", ""]) + rng.choice(phr) + " " \
            + rng.choice(["from", "out of", "in"]) + " " + s["archive"]
    if rng.random() < 0.4:
        s["dest"] = rng.choice(DESTS)
        mods.append(rng.choice(["into", "to", "in", "under", "inside"]) + " " + s["dest"])
    if rng.random() < 0.12:
        if rng.random() < 0.6:
            s["strip"] = "1"
            mods.append(rng.choice(["without the top-level folder", "stripping the leading directory",
                                    "dropping the top directory", "without the outer folder",
                                    "removing the first path component", "flattening the top-level dir"]))
        else:
            n = rng.choice(["2", "3", "1"])
            s["strip"] = n
            mods.append(rng.choice([f"stripping {n} leading path components", f"dropping the first {n} directories",
                                    f"with strip-components {n}", f"removing {n} leading folders"]))
    if rng.random() < 0.08:
        s["keep_old"] = True
        mods.append(rng.choice(["without overwriting existing files", "keeping existing files",
                                "don't overwrite anything", "without replacing files that exist",
                                "but never overwrite"]))
    if rng.random() < 0.08:
        s["preserve"] = True
        mods.append(rng.choice(["preserving permissions", "keeping file permissions", "with original permissions",
                                "keeping the permissions intact"]))
    if rng.random() < 0.22:
        s["verbose"] = True
        mods.append(rng.choice(VERBOSE_X))
    if rng.random() < 0.04:
        mods.append(_exclude_phrase(s))
    rng.shuffle(mods)
    add(join_intent(lead, what, _joinmods(mods)), s)


def g_list():
    s = _new("t")
    comp = _comp()
    s["compress"] = comp
    s["archive"] = _archive(comp, dirs=0.2)
    r = rng.random()
    mods = []
    if r < 0.15:
        s["action"] = "| wc -l"
        t = rng.choice([f"how many files are in {s['archive']}", f"count the files in {s['archive']}",
                        f"number of entries in {s['archive']}", f"count entries inside {s['archive']}",
                        f"how many files does {s['archive']} contain"])
    elif r < 0.25:
        e, phr = rng.choice(list(EXTS.items()))
        s["glob"] = f"*.{e}"
        t = rng.choice(["list only the", "show the", "list the", "which", "show just the"]) + " " \
            + rng.choice(phr) + " " + rng.choice(["in", "inside", "contained in"]) + " " + s["archive"]
    elif r < 0.33:
        s["files"] = [rng.choice(MEMBERS)]
        t = rng.choice([f"does {s['archive']} contain {s['files'][0]}", f"is {s['files'][0]} in {s['archive']}",
                        f"check whether {s['files'][0]} is inside {s['archive']}",
                        f"list {s['files'][0]} in {s['archive']}"])
    else:
        t = rng.choice(LIST_VERBS) + " " + s["archive"]
    if r >= 0.15 and rng.random() < 0.3:
        s["verbose"] = True
        mods.append(rng.choice(VERBOSE_T))
    add(join_intent(t, _joinmods(mods)), s)


INV_LONG = {"c": "--create", "x": "--extract", "t": "--list", "z": "--gzip", "j": "--bzip2", "J": "--xz",
            "v": "--verbose", "k": "--keep-old-files", "p": "--preserve-permissions"}


def g_variant():
    """A row re-spelled: dashless bundle, split flags, long options, -a, or no read-side compression."""
    g = rng.choice([g_create, g_create, g_extract, g_list])
    n0 = len(pairs)
    g()
    intent, canon = pairs.pop(n0)
    toks = canon.split(" ")
    bundle, arch, rest = toks[1][1:-1], toks[2], toks[3:]
    r = rng.random()
    if r < 0.3:
        head = [bundle + "f", arch]
    elif r < 0.5:
        head = ["-" + ch for ch in bundle] + ["-f", arch]
    elif r < 0.7:
        head = [INV_LONG[ch] for ch in bundle] + ["--file=" + arch]
    elif r < 0.85 and bundle[0] in "xt":
        head = ["-" + re.sub("[zjJ]", "", bundle) + "f", arch]
    elif bundle[0] == "c" and re.search("[zjJ]", bundle):
        head = ["-" + re.sub("[zjJ]", "a", bundle) + "f", arch]
    else:
        head = ["-" + bundle[::-1] + "f", arch]
    add_raw(intent, " ".join(["tar"] + head + rest))


GENS = [(g_create, 2700), (g_extract, 1700), (g_list, 800), (g_variant, 350)]

IDIOMS = [
    ("compress the folder project into project.tar.gz", "tar -czf project.tar.gz project"),
    ("extract archive.tar.gz", "tar -xzf archive.tar.gz"),
    ("extract archive.tar.gz verbosely", "tar -xzvf archive.tar.gz"),
    ("create a gzipped tarball of /etc", "tar -czf etc.tar.gz /etc"),
    ("list the files in backup.tar", "tar -tf backup.tar"),
    ("unpack site.tar.bz2 into /var/www", "tar -xjf site.tar.bz2 -C /var/www"),
    ("make an xz archive of src", "tar -cJf src.tar.xz src"),
    ("back up my home directory to /mnt/usb", "tar -czf /mnt/usb/home.tar.gz ~"),
    ("back up /etc with today's date in the name", "tar -czf etc-$(date +%F).tar.gz /etc"),
    ("tar up project excluding node_modules and .git",
     "tar -czf project.tar.gz --exclude=node_modules --exclude=.git project"),
    ("extract release.tar.gz into /opt without the top-level folder",
     "tar -xzf release.tar.gz -C /opt --strip-components=1"),
    ("how many files are in backup.tgz", "tar -tzf backup.tgz | wc -l"),
    ("extract just etc/hosts from backup.tar.gz", "tar -xzf backup.tar.gz etc/hosts"),
    ("extract only the config files from configs.tar.gz", "tar -xzf configs.tar.gz --wildcards '*.conf'"),
    ("show what's in data.tar.zst with details", "tar -tvf data.tar.zst --zstd"),
    ("create logs.tar.zst from /var/log using zstd", "tar -cf logs.tar.zst --zstd /var/log"),
    ("archive old logs and delete the originals", "tar -czf logs.tar.gz --remove-files logs"),
    ("uncompress dump.tar.xz keeping existing files", "tar -xJkf dump.tar.xz"),
    ("tar the current directory", "tar -czf archive.tar.gz ."),
    ("extract backup.tar preserving permissions", "tar -xpf backup.tar"),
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
