"""Tests for the grep plugin (aiman/tools/grep).

Canonical form (see aiman/tools/grep/slots.py):
  * short flags in one bundle, order  r i n v w x  l|L|c|o|q  H|h  s  I  E|F|P
  * then -m N, then -A|-B|-C N, then --include / --exclude-dir, then the 'pattern', then paths
  * a directory is always searched with -r and a path is always written (. when none given)
  * several plain patterns become one -E alternation; named patterns use fixed regexes
"""
import pytest

from aiman.core import pipeline
from aiman.tools.grep import TOOL

# --------------------------------------------------------------------------- data generation


def test_generate_is_deterministic():
    assert TOOL.generate(1) == TOOL.generate(1)


def test_generate_has_no_duplicate_intents():
    intents = [i.lower() for i, _ in TOOL.generate()]
    assert len(intents) == len(set(intents))


def test_generate_only_grep_commands_all_in_schema():
    pairs = TOOL.generate()
    assert all(c.startswith("grep ") for _, c in pairs)
    assert all(TOOL.parse(c) is not None for _, c in pairs)


def test_validate():
    assert TOOL.validate("grep -rn 'TODO' /etc")[0]
    assert TOOL.validate("grep -c 'x' /does/not/exist")[0]       # missing file is not a syntax error


@pytest.mark.parametrize("cmd", ["grep --bogus x f", "grep -E '(' f", "grep -A x y f", "grep -EF x f"])
def test_validate_rejects(cmd):
    assert not TOOL.validate(cmd)[0]


# --------------------------------------------------------------------------- safety


@pytest.mark.parametrize("cmd", ["grep -r 'x' /", "grep -v '^$' f", "grep -rl 'password' /etc"])
def test_read_only(cmd):
    assert not TOOL.is_destructive(cmd)
    assert TOOL.refuse(cmd) is None


# --------------------------------------------------------------------------- parse / build

ROUNDTRIP = [
    "grep -rn 'TODO' .",
    "grep -i 'error' /var/log/syslog",
    "grep -E 'error|warning' app.log",
    "grep -rl 'password' /etc",
    "grep -rL 'license' src",
    "grep -c '^$' notes.txt",
    "grep -v '^#' config.yaml",
    "grep -oE '[0-9]{1,3}(\\.[0-9]{1,3}){3}' access.log",
    "grep -n -A 3 'Traceback' app.log",
    "grep -B 2 'panic' kern.log",
    "grep -r -C 5 'FATAL' /var/log",
    "grep -rn --include='*.py' 'import os' src",
    "grep -r --include='*.js' --exclude-dir=node_modules 'console.log' .",
    "grep 'ERROR' /var/log/*.log",
    "grep 'TODO' *.py",
    "grep -wF 'a.b' file.txt",
    "grep '^import' main.py",
    "grep ';$' server.js",
    "grep -x 'done' log.txt",
    "grep -m 5 'fail' build.log",
    "grep -e '-v' notes.txt",
    "grep -qs 'root' /etc/passwd",
    "grep -P '\\d{3}-\\d{4}' contacts.txt",
    "grep -E 'err(or)?' app.log",
    "grep -rhsI 'x' .",
    "grep -H 'x' a.txt",
    "grep 'connection refused' /var/log/syslog",
    "grep 'sshd' /var/log/auth.log /var/log/syslog",
    "grep \"it's\" a.txt",
]


@pytest.mark.parametrize("cmd", ROUNDTRIP)
def test_parse_build_roundtrip(cmd):
    assert TOOL.build(TOOL.parse(cmd)) == cmd


def test_roundtrip_every_generated_command():
    bad = [c for _, c in TOOL.generate()
           if (s := TOOL.parse(c)) is not None and not TOOL.equivalent(TOOL.build(s), c)]
    assert not bad, bad[:5]


@pytest.mark.parametrize("spelling,canonical", [
    ("grep -n -r TODO .", "grep -rn 'TODO' ."),
    ("grep --recursive --line-number TODO .", "grep -rn 'TODO' ."),
    ("grep -r TODO", "grep -r 'TODO' ."),
    ("grep -e error -e warning app.log", "grep -E 'error|warning' app.log"),
    ("grep 'error\\|warning' app.log", "grep -E 'error|warning' app.log"),
    ("grep -E '^done$' f", "grep -xE 'done' f"),
    ("grep -A3 x f", "grep -A 3 'x' f"),
    ("grep --context=3 x f", "grep -C 3 'x' f"),
    ("grep -3 x f", "grep -C 3 'x' f"),
    ("grep --max-count=5 x f", "grep -m 5 'x' f"),
    ("grep --ignore-case --count x f", "grep -ic 'x' f"),
    ("grep -r --include=*.py x src/", "grep -r --include='*.py' 'x' src"),
    ("grep \"x\" f", "grep 'x' f"),
])
def test_parse_normalises_spellings(spelling, canonical):
    assert TOOL.build(TOOL.parse(spelling)) == canonical
    assert TOOL.equivalent(spelling, canonical)


def test_equivalent_rejects_changes():
    assert not TOOL.equivalent("grep -i 'x' f", "grep 'x' f")
    assert not TOOL.equivalent("grep -l 'x' f", "grep -L 'x' f")
    assert not TOOL.equivalent("grep -A 2 'x' f", "grep -A 3 'x' f")
    assert not TOOL.equivalent("grep 'x' f", "grep 'X' f")
    assert not TOOL.equivalent("grep 'x' *.py", "grep -r --include='*.py' 'x' .")


@pytest.mark.parametrize("cmd", [
    "grep foo",                         # stdin
    "ps aux | grep nginx",
    "grep -r x . > out.txt",
    "grep -A 2 -B 3 x f",
    "grep -lc x f",
    "grep -R x .",
    "grep --color=always x f",
    "grep -z x f",
    "grep x *.py *.c",
    "grep --include='*.py' x f",        # --include without -r does nothing
    "grep -f patterns.txt f",
    "grep $(cat p) f",
])
def test_out_of_schema(cmd):
    assert TOOL.parse(cmd) is None


# --------------------------------------------------------------------------- end to end (trains models)


@pytest.fixture(scope="module")
def predictor():
    pipeline.build_dataset(TOOL)
    pipeline.train(TOOL)
    return pipeline.Predictor(TOOL)


# hand-written, not from the templates
E2E = [
    # basics, recursion
    ("search for TODO in src", "grep -r 'TODO' src"),
    ("find TODO recursively with line numbers", "grep -rn 'TODO' ."),
    ("search the codebase for getUser", "grep -r 'getUser' ."),
    ("search for localhost in the config directory", "grep -r 'localhost' /etc"),
    ("look for sshd in /var/log/auth.log and /var/log/syslog", "grep 'sshd' /var/log/auth.log /var/log/syslog"),
    ("search Dockerfile for FROM", "grep 'FROM' Dockerfile"),
    ('find "connection refused" in /var/log/syslog', "grep 'connection refused' /var/log/syslog"),
    # flags
    ("case insensitive search for error in /var/log/syslog", "grep -i 'error' /var/log/syslog"),
    ("search for warning case-insensitively with line numbers in build.log", "grep -in 'warning' build.log"),
    ("show lines without debug in app.log", "grep -v 'debug' app.log"),
    ("find the whole word main in main.py", "grep -w 'main' main.py"),
    ("grep password in /etc ignoring case and suppressing errors", "grep -ris 'password' /etc"),
    ("find deprecated in my home directory skipping binary files", "grep -rI 'deprecated' ~"),
    # output modes
    ("which files in /etc mention nginx", "grep -rl 'nginx' /etc"),
    ("list files that don't contain license in src", "grep -rL 'license' src"),
    ("count lines with ERROR in app.log", "grep -c 'ERROR' app.log"),
    ("how many lines in access.log contain 404", "grep -c '404' access.log"),
    ("count lines not containing INFO in app.log", "grep -vc 'INFO' app.log"),
    ("does /etc/passwd contain bob", "grep -q 'bob' /etc/passwd"),
    ('show only matching parts of "user[0-9]{3}" regex in users.csv', "grep -oE 'user[0-9]{3}' users.csv"),
    # patterns
    ("lines with error or warning in app.log", "grep -E 'error|warning' app.log"),
    ("search for TODO or FIXME in src with line numbers", "grep -rnE 'TODO|FIXME' src"),
    ('grep for the literal string "[ERROR]" in app.log', "grep -F '[ERROR]' app.log"),
    ("search for literal $HOME in ~/.bashrc", "grep -F '$HOME' ~/.bashrc"),
    ("search for the regex 'v[0-9]+\\.[0-9]+' in README.md", "grep -E 'v[0-9]+\\.[0-9]+' README.md"),
    ("lines starting with import in main.py", "grep '^import' main.py"),
    ("lines ending with ; in server.js", "grep ';$' server.js"),
    ("lines exactly equal to OK in status.txt", "grep -x 'OK' status.txt"),
    # named patterns
    ("extract email addresses from users.csv",
     "grep -oE '[[:alnum:]._%+-]+@[[:alnum:].-]+\\.[[:alpha:]]+' users.csv"),
    ("extract all ip addresses from access.log", "grep -oE '[0-9]{1,3}(\\.[0-9]{1,3}){3}' access.log"),
    ("find urls in README.md", "grep -E 'https?://[^[:space:]]+' README.md"),
    ("show config.yaml without comments", "grep -v '^#' config.yaml"),
    ("print non-empty lines of notes.txt", "grep -v '^$' notes.txt"),
    ("count blank lines in README.md", "grep -c '^$' README.md"),
    # context, limits
    ("show 3 lines of context around Traceback in error.log", "grep -C 3 'Traceback' error.log"),
    ("show 2 lines after each match of panic in kern.log", "grep -A 2 'panic' kern.log"),
    ("show 5 lines before each FATAL in app.log", "grep -B 5 'FATAL' app.log"),
    ("first 5 matches of fail in build.log", "grep -m 5 'fail' build.log"),
    # file filters
    ('search python files for "import os"', "grep -r --include='*.py' 'import os' ."),
    ("find FIXME in go files with line numbers", "grep -rn --include='*.go' 'FIXME' ."),
    ("find console.log in js files under src excluding node_modules",
     "grep -r --include='*.js' --exclude-dir=node_modules 'console.log' src"),
    ("search ERROR in the log files in /var/log", "grep 'ERROR' /var/log/*.log"),
    ("grep deprecated in the php files in /srv/www", "grep 'deprecated' /srv/www/*.php"),
]

# Known gaps, kept visible instead of deleted. Remove from this set as they get fixed.
KNOWN_FAILURES = {
    "grep deprecated in the php files in /srv/www",   # glob vs -r --include for dirs outside GLOB_DIRS
}


@pytest.mark.slow
@pytest.mark.parametrize("intent,cmd", [
    pytest.param(i, c, marks=pytest.mark.xfail(reason="known gap", strict=True)) if i in KNOWN_FAILURES
    else (i, c) for i, c in E2E])
def test_end_to_end(predictor, intent, cmd):
    got = predictor.command(intent)[0]
    assert got == cmd or TOOL.equivalent(got, cmd), got


@pytest.mark.slow
@pytest.mark.parametrize("intent", ["delete lines with error from app.log", "remove TODO from main.py"])
def test_grep_never_produces_a_destructive_command(predictor, intent):
    cmd, _ = predictor.command(intent)
    assert cmd is None or (not TOOL.is_destructive(cmd) and cmd.startswith("grep "))


@pytest.mark.slow
def test_val_accuracy(predictor):
    assert pipeline.evaluate(TOOL)["acc_in_schema"] >= 0.95
