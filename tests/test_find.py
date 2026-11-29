import pytest

from aiman.core import pipeline
from aiman.tools.find import TOOL

# --------------------------------------------------------------------------- data generation


def test_generate_is_deterministic():
    assert TOOL.generate(1) == TOOL.generate(1)


def test_generate_has_no_duplicate_intents():
    intents = [i.lower() for i, _ in TOOL.generate()]
    assert len(intents) == len(set(intents))


def test_validate_flags_bad_syntax():
    assert TOOL.validate("find . -type f -name '*.py'")[0]
    assert not TOOL.validate("find . -bogus")[0]


@pytest.mark.parametrize("cmd", [
    "find . -name '*.c' -print -name",          # missing argument
    "find . \\( -name a",                        # unbalanced parenthesis
    "find . -size",                              # missing size
    "find . -perm +644",                         # removed syntax
])
def test_validate_rejects(cmd):
    assert not TOOL.validate(cmd)[0]


# --------------------------------------------------------------------------- parse / build

ROUNDTRIP = [
    "find /var/log -type f -name '*.log' -mtime +30 -delete",
    "find . -name node_modules -prune -o -type f -name '*.md' -print",
    "find /etc -type f -name '*.conf' -exec grep -l 'localhost' {} +",
    "find ~ -type d -empty | wc -l",
    "find . -type f",
    "find /tmp -type d -empty -delete",
    "find src -type f -name '*.py' -mtime -7",
    "find /var -type f -size +100M",
    "find /var -type f -size +10M -size -100M",
    "find ~ -type f \\( -name '*.png' -o -name '*.jpg' \\)",
    "find /home -type f ! -user root",
    "find /etc -maxdepth 1 -type f -name '*.conf'",
    "find . -mindepth 1 -maxdepth 1 -type d",
    "find /usr/bin -type f -perm -4000",
    "find . -type f ! -perm /111",
    "find /srv/www -type f -perm -o+w",
    "find -L src -type f -name '*.js'",
    "find / -xdev -type f -size +100M",
    "find . -daystart -type f -mtime 0",
    "find /var/log -type f -name '*.log' -mtime +7 -exec gzip {} \\;",
    "find /tmp -type f -name '*.mp4' -exec mv -t /backup {} +",
    "find . -type f -name '*.c' -exec cp {} /backup \\;",
    "find /srv/www -type f -exec chmod 644 {} +",
    "find /opt -type f -exec chown deploy {} +",
    "find src -type f -printf '%s %p\\n' | sort -rn | head -n 5",
    "find . -type f -printf '%T@ %p\\n' | sort -rn | head -n 10",
    "find . -name 'core' -print -quit",
    "find ~ -type f -size +100M -fprint /tmp/big.txt",
    "find . -type f -name '*.tmp' -print0 | xargs -0 rm -f",
    "find src \\( -name dist -o -name .cache \\) -prune -o -type f -print",
    "find /etc -iname '*conf*'",
    "find . -type f -executable",
    "find /var/log -type f -name '*.log' -ok rm {} \\;",
]


@pytest.mark.parametrize("cmd", ROUNDTRIP)
def test_parse_build_roundtrip(cmd):
    assert TOOL.build(TOOL.parse(cmd)) == cmd


def test_roundtrip_every_generated_command():
    bad = [c for _, c in TOOL.generate()
           if (s := TOOL.parse(c)) is not None and not TOOL.equivalent(TOOL.build(s), c)]
    assert not bad, bad[:5]


@pytest.mark.parametrize("cmd", [
    "find . -newer main.c",
    "find . -regextype posix-extended -regex '.*/[0-9]+'",
    "find /usr/lib -xtype l",
    "find . -samefile data.bin",
    "find . -type f -links +1",
    "find /home -nouser",
    "find / \\( -perm -4000 -fprintf /root/suid.txt '%#m %u %p\\n' \\) , \\( -size +100M -fprint /root/big.txt \\)",
])
def test_out_of_schema_parses_to_none(cmd):
    assert TOOL.parse(cmd) is None


def test_equivalent_accepts_reordering_and_rejects_changes():
    assert TOOL.equivalent("find . -name '*.py' -type f", "find . -type f -name '*.py'")
    assert not TOOL.equivalent("find . -type f -name '*.py'", "find . -type f -name '*.js'")
    assert not TOOL.equivalent("find . -type f -size +10M", "find . -type f -size -10M")


# --------------------------------------------------------------------------- safety


def test_safety_rules():
    assert TOOL.is_destructive("find /tmp -name '*.tmp' -delete")
    assert not TOOL.is_destructive("find /tmp -name '*.tmp'")
    assert TOOL.refuse("find / -name '*.log' -delete")
    assert TOOL.refuse("find /tmp -delete")
    assert TOOL.refuse("find /tmp -name '*.tmp' -delete") is None
    assert TOOL.preview("find /tmp -name '*.tmp' -exec rm {} +") == "find /tmp -name '*.tmp' -print"


@pytest.mark.parametrize("cmd,destructive", [
    ("find . -type f -exec chmod 644 {} +", True),
    ("find . -type f -exec chown deploy {} +", True),
    ("find . -type f -name '*.tmp' -print0 | xargs -0 rm -f", True),
    ("find . -name '*.tmp' -ok rm {} \\;", True),
    ("find /var/log -name '*.log' -exec gzip {} \\;", True),
    ("find . -type f -exec grep -l 'x' {} +", False),
    ("find . -type f -exec ls -lh {} +", False),
    ("find . -type f | wc -l", False),
])
def test_is_destructive(cmd, destructive):
    assert TOOL.is_destructive(cmd) is destructive


@pytest.mark.parametrize("cmd,preview", [
    ("find . -type f -name '*.tmp' -print0 | xargs -0 rm -f", "find . -type f -name '*.tmp' -print"),
    ("find /var/log -type f -name '*.log' -mtime +7 -delete", "find /var/log -type f -name '*.log' -mtime +7 -print"),
    ("find . -name '*.bak' -ok rm {} \\;", "find . -name '*.bak' -print"),
])
def test_preview(cmd, preview):
    assert TOOL.preview(cmd) == preview


def test_refuse_follows_symlink_root():
    assert TOOL.refuse("find -L / -name '*.log' -delete")


# --------------------------------------------------------------------------- end to end (trains models)


@pytest.fixture(scope="module")
def predictor():
    pipeline.build_dataset(TOOL)
    pipeline.train(TOOL)
    return pipeline.Predictor(TOOL)


E2E = [
    ("delete .log files older than 30 days in /var/log", "find /var/log -type f -name '*.log' -mtime +30 -delete"),
    ("count jpg files in my home folder", "find ~ -type f -name '*.jpg' | wc -l"),
    ("list files larger than 500MB in /var", "find /var -type f -size +500M"),
    # name / type
    ("find all python files in src", "find src -type f -name '*.py'"),
    ("show directories in /etc", "find /etc -type d"),
    ("list symlinks in /usr/bin", "find /usr/bin -type l"),
    ("find the file named Makefile in src", "find src -name 'Makefile'"),
    ("files with backup in the name in /home", "find /home -name '*backup*'"),
    ("case-insensitive search for report in /srv/www", "find /srv/www -iname '*report*'"),
    ("files that are not log files in /var/log", "find /var/log -type f ! -name '*.log'"),
    ("png and jpg files in my home folder", "find ~ -type f \\( -name '*.png' -o -name '*.jpg' \\)"),
    # empty / size
    ("find empty files in /tmp", "find /tmp -type f -empty"),
    ("files bigger than 1GB on the whole system", "find / -type f -size +1G"),
    ("log files under 10KB in /var/log", "find /var/log -type f -name '*.log' -size -10k"),
    ("files between 10MB and 100MB in /var", "find /var -type f -size +10M -size -100M"),
    # time
    ("files modified in the last hour in /tmp", "find /tmp -type f -mmin -60"),
    ("pdf files older than 90 days in my home folder", "find ~ -type f -name '*.pdf' -mtime +90"),
    # ownership / permissions
    ("files owned by root in /home", "find /home -user root"),
    ("files not owned by root in /home", "find /home -type f ! -user root"),
    ("files in group docker under /opt", "find /opt -group docker"),
    ("world-writable files in /srv/www", "find /srv/www -type f -perm -o+w"),
    ("setuid files in /usr/bin", "find /usr/bin -type f -perm -4000"),
    ("files with permissions 777 in /var", "find /var -type f -perm 777"),
    ("executable files in /opt", "find /opt -type f -executable"),
    # depth / exclude
    ("txt files in /etc only at the top level", "find /etc -maxdepth 1 -type f -name '*.txt'"),
    ("json files at most 2 levels deep in /opt", "find /opt -maxdepth 2 -type f -name '*.json'"),
    ("list md files in src excluding node_modules",
     "find src -name node_modules -prune -o -type f -name '*.md' -print"),
    ("find js files here but skip dist", "find . -name dist -prune -o -type f -name '*.js' -print"),
    # actions
    ("remove empty folders under /var/log", "find /var/log -type d -empty -delete"),
    ("delete tmp files in /tmp", "find /tmp -type f -name '*.tmp' -delete"),
    ("count python files in src", "find src -type f -name '*.py' | wc -l"),
    ("how many directories are in /etc", "find /etc -type d | wc -l"),
    ("which yaml files in /etc contain password",
     "find /etc -type f -name '*.yaml' -exec grep -l 'password' {} +"),
    ("the 5 largest files in /var/log", "find /var/log -type f -printf '%s %p\\n' | sort -rn | head -n 5"),
    ("the 10 most recently modified files in src",
     "find src -type f -printf '%T@ %p\\n' | sort -rn | head -n 10"),
    ("compress log files older than 7 days in /var/log",
     "find /var/log -type f -name '*.log' -mtime +7 -exec gzip {} \\;"),
    ("move all mp4 files in /tmp to /backup", "find /tmp -type f -name '*.mp4' -exec mv -t /backup {} +"),
    ("chmod 644 on all files in /srv/www", "find /srv/www -type f -exec chmod 644 {} +"),
    ("change owner of all files in /opt to deploy", "find /opt -type f -exec chown deploy {} +"),
    ("long listing of csv files in /srv/www", "find /srv/www -type f -name '*.csv' -ls"),
    ("find the first nginx.conf in /etc", "find /etc -name 'nginx.conf' -print -quit"),
    ("total size of all iso files in /home",
     "find /home -type f -name '*.iso' -print0 | du -ch --files0-from=- | tail -n 1"),
]

# Known gaps, kept visible instead of deleted. Remove from this set as they get fixed.
KNOWN_FAILURES = {
    "list symlinks in /usr/bin",                 # predicts -type f: "symlinks" without "all"/"show" is rare in training
    "png and jpg files in my home folder",        # drops the second extension: "png and jpg" vs ".png and .jpg"
    "log files under 10KB in /var/log",           # misses "under" as a size bound without "smaller than"
}


@pytest.mark.slow
@pytest.mark.parametrize("intent,cmd", [
    pytest.param(i, c, marks=pytest.mark.xfail(reason="known gap", strict=True)) if i in KNOWN_FAILURES
    else (i, c) for i, c in E2E])
def test_end_to_end(predictor, intent, cmd):
    got = predictor.command(intent)[0]
    assert got == cmd or TOOL.equivalent(got, cmd), got


@pytest.mark.slow
def test_unmappable_intent_does_not_crash(predictor):
    cmd, err = predictor.command("move all pdf files somewhere")
    assert cmd is None or cmd.startswith("find ")


@pytest.mark.slow
def test_val_accuracy(predictor):
    assert pipeline.evaluate(TOOL)["acc_in_schema"] >= 0.95
