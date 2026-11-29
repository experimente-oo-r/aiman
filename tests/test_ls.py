"""Tests for the ls plugin (aiman/tools/ls).

Canonical form assumed by these tests (inferred from the original cases):
  * short flags combined into one group, in this order:  l|n  d  a|A  h  i  F|p  t|S|X|v  r  R  1
    e.g. ls -lah, ls -lhS, ls -ltr, ls -Sr, ls -ld
  * -n replaces -l (ls -ln -> ls -n); --full-time replaces -l
  * long options after the short group, then paths, then any pipe
  * trailing slashes on plain directory paths are dropped (ls src/ -> ls src)
  * `| head -N` is written `| head -n N`
"""
import pytest

from aiman.core import pipeline
from aiman.tools.ls import TOOL

# --------------------------------------------------------------------------- data generation


def test_generate_is_deterministic():
    assert TOOL.generate(1) == TOOL.generate(1)


def test_generate_has_no_duplicate_intents():
    intents = [i.lower() for i, _ in TOOL.generate()]
    assert len(intents) == len(set(intents))


def test_generate_only_ls_commands():
    assert all(c.startswith("ls") for _, c in TOOL.generate())


def test_validate_flags_bad_options():
    assert TOOL.validate("ls -lah /var/log")[0]
    assert not TOOL.validate("ls --bogus")[0]


@pytest.mark.parametrize("cmd", [
    "ls -y",
    "ls --sort=bogus",
    "ls --time=bogus",
    "ls -w abc",
    "ls --block-size=xyz",
])
def test_validate_rejects(cmd):
    assert not TOOL.validate(cmd)[0]


# --------------------------------------------------------------------------- safety


@pytest.mark.parametrize("cmd", [
    "ls -R /",
    "ls -la /etc",
    "ls -t /var/log | head -n 5",
    "ls | wc -l",
    "ls -d .*",
])
def test_read_only(cmd):
    assert not TOOL.is_destructive(cmd)
    assert TOOL.refuse(cmd) is None


# --------------------------------------------------------------------------- parse / build

ROUNDTRIP = [
    "ls -lah /var/log",
    "ls -ltr",
    "ls -lhS",
    "ls -d */",
    "ls -d .*",
    "ls -ld /etc",
    "ls -t /var/log | head -n 5",
    "ls | wc -l",
    "ls -l --group-directories-first",
    "ls --full-time",
    "ls -lt --time=birth",
    "ls -I '*.pyc' /etc",
    "ls ~/Downloads/*.pdf",
    "ls /etc /tmp",
    # added
    "ls",
    "ls -a",
    "ls -A",
    "ls -l",
    "ls -lh",
    "ls -la /home",
    "ls -lt",
    "ls -lS",
    "ls -lSr",
    "ls -ltr /var/log",
    "ls -R src",
    "ls -1",
    "ls -i",
    "ls -n",
    "ls -lX",
    "ls -lv",
    "ls -d /etc",
    "ls -ld */",
    "ls -F",
    "ls -p",
    "ls -lh /var/log/*.log",
    "ls -lt | head -n 10",
    "ls -S | head -n 3",
    "ls -A | wc -l",
    "ls -lt --time=atime",
    "ls -lh --group-directories-first",
    "ls -I '*.log' /var/log",
    "ls -l /etc/passwd",
    "ls ~/Downloads",
    "ls --full-time /etc",
]


@pytest.mark.parametrize("cmd", ROUNDTRIP)
def test_parse_build_roundtrip(cmd):
    assert TOOL.build(TOOL.parse(cmd)) == cmd


def test_roundtrip_every_generated_command():
    bad = [c for _, c in TOOL.generate()
           if (s := TOOL.parse(c)) is not None and not TOOL.equivalent(TOOL.build(s), c)]
    assert not bad, bad[:5]


@pytest.mark.parametrize("spelling,canonical", [
    ("ls -al", "ls -la"),
    ("ls --all -l", "ls -la"),
    ("ls -l -a -h", "ls -lah"),
    ("ls -ln", "ls -n"),
    ("ls -l --full-time", "ls --full-time"),
    ("ls --sort=size --reverse", "ls -Sr"),
    ("ls src/", "ls src"),
    ("ls -t | head -5", "ls -t | head -n 5"),
    # added
    ("ls --all", "ls -a"),
    ("ls --almost-all", "ls -A"),
    ("ls -h -l", "ls -lh"),
    ("ls --human-readable -l", "ls -lh"),
    ("ls -l -t -r", "ls -ltr"),
    ("ls -rtl", "ls -ltr"),
    ("ls -Shl", "ls -lhS"),
    ("ls --sort=time", "ls -t"),
    ("ls --reverse", "ls -r"),
    ("ls --sort=extension", "ls -X"),
    ("ls --recursive src", "ls -R src"),
    ("ls --directory /etc", "ls -d /etc"),
    ("ls -l | head -10", "ls -l | head -n 10"),
    ("ls --inode", "ls -i"),
])
def test_parse_normalises_spellings(spelling, canonical):
    assert TOOL.build(TOOL.parse(spelling)) == canonical
    assert TOOL.equivalent(spelling, canonical)


def test_equivalent_rejects_changes():
    assert not TOOL.equivalent("ls -lt", "ls -ltr")
    assert not TOOL.equivalent("ls -a", "ls -A")
    assert not TOOL.equivalent("ls -S | head -n 3", "ls -S | head -n 5")
    assert not TOOL.equivalent("ls /etc", "ls /tmp")


@pytest.mark.parametrize("cmd", [
    "ls -f", "ls -G", "ls -la -1", "ls -aA", "ls --color=always", "ls *.py *.c",
    # added
    "ls -la | grep foo",
    "ls -l > out.txt",
    "ls -lR / 2>/dev/null",
    "ls -Z",
    "ls -w 80",
    "ls $(pwd)",
    "ls -l | sort -k5 -n",
    "ls --format=commas",
])
def test_out_of_schema(cmd):
    assert TOOL.parse(cmd) is None


# --------------------------------------------------------------------------- end to end (trains models)


@pytest.fixture(scope="module")
def predictor():
    pipeline.build_dataset(TOOL)
    pipeline.train(TOOL)
    return pipeline.Predictor(TOOL)


E2E = [
    ("show hidden files with sizes in /etc", "ls -lah /etc"),
    ("newest 5 files in /var/log", "ls -t /var/log | head -n 5"),
    ("list only directories", "ls -d */"),
    ("list files oldest first with details", "ls -ltr"),
    ("biggest files first, human readable", "ls -lhS"),
    ("how many files in /etc", "ls /etc | wc -l"),
    ("list python files in src sorted by size", "ls -S src/*.py"),
    # hidden files
    ("list all files including hidden ones", "ls -a"),
    ("show hidden files but not . and ..", "ls -A"),
    ("list hidden files only", "ls -d .*"),
    # detail
    ("long listing of /etc", "ls -l /etc"),
    ("list files with human readable sizes", "ls -lh"),
    ("show numeric user and group ids", "ls -n"),
    ("full timestamps for files in /etc", "ls --full-time /etc"),
    ("details of /etc itself, not its contents", "ls -ld /etc"),
    ("show inode numbers", "ls -i"),
    # sorting
    ("newest first in /var/log", "ls -t /var/log"),
    ("detailed list of /var/log newest first", "ls -lt /var/log"),
    ("smallest files first", "ls -Sr"),
    ("list files by size with details, smallest first", "ls -lSr"),
    ("sort by extension", "ls -X"),
    ("natural sort of version numbers", "ls -v"),
    ("show creation time, newest first, with details", "ls -lt --time=birth"),
    ("list by last access time with details", "ls -lt --time=atime"),
    # layout
    ("recursively list src", "ls -R src"),
    ("one file per line", "ls -1"),
    ("mark directories with a slash", "ls -p"),
    ("show file types with indicators", "ls -F"),
    ("long list with directories first", "ls -l --group-directories-first"),
    # filtering
    ("list /etc but hide .conf files", "ls -I '*.conf' /etc"),
    ("list pdf files in Downloads", "ls ~/Downloads/*.pdf"),
    ("human readable sizes for log files in /var/log", "ls -lh /var/log/*.log"),
    ("list /etc and /tmp", "ls /etc /tmp"),
    # counting / top-n
    ("count entries in /var/log", "ls /var/log | wc -l"),
    ("count files including hidden ones", "ls -A | wc -l"),
    ("3 largest files here", "ls -S | head -n 3"),
    ("10 newest files in my Downloads", "ls -t ~/Downloads | head -n 10"),
]

# Known gaps, kept visible instead of deleted. Remove from this set as they get fixed.
KNOWN_FAILURES = set()


@pytest.mark.slow
@pytest.mark.parametrize("intent,cmd", [
    pytest.param(i, c, marks=pytest.mark.xfail(reason="known gap", strict=True)) if i in KNOWN_FAILURES
    else (i, c) for i, c in E2E])
def test_end_to_end(predictor, intent, cmd):
    got = predictor.command(intent)[0]
    assert got == cmd or TOOL.equivalent(got, cmd), got


@pytest.mark.slow
@pytest.mark.parametrize("intent", [
    "recursively list python files in src",
    "files modified in the last day",
    "files larger than 100MB anywhere under /var",
])
def test_needs_find_points_to_find(predictor, intent):
    cmd, err = predictor.command(intent)
    assert cmd is None and "find" in err


@pytest.mark.slow
@pytest.mark.parametrize("intent", ["delete old log files", "move all pdfs to /backup"])
def test_ls_never_produces_a_destructive_command(predictor, intent):
    cmd, _ = predictor.command(intent)
    assert cmd is None or not TOOL.is_destructive(cmd)


@pytest.mark.slow
def test_val_accuracy(predictor):
    assert pipeline.evaluate(TOOL)["acc_in_schema"] >= 0.95
