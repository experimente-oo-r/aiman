"""Tests for the tar plugin (aiman/tools/tar).

Canonical form:
  tar -<c|x|t><z|j|J><v><k><p>f ARCHIVE [--zstd] [--remove-files] [--exclude=P]... [-C DIR]
      [--strip-components=N] [--wildcards '*.ext'] [FILE...] [| wc -l]
"""
import pytest

from aiman.core import pipeline
from aiman.tools.tar import TOOL

# --------------------------------------------------------------------------- data generation


def test_generate_is_deterministic():
    assert TOOL.generate(1) == TOOL.generate(1)


def test_generate_has_no_duplicate_intents():
    intents = [i.lower() for i, _ in TOOL.generate()]
    assert len(intents) == len(set(intents))


def test_generate_only_tar_commands():
    assert all(c.startswith("tar ") for _, c in TOOL.generate())


@pytest.mark.parametrize("cmd", [
    "tar -czf a.tar.gz /etc",
    "tar -xzf a.tgz -C /opt --strip-components=1",
    "tar -tJf a.tar.xz | wc -l",
    "tar -cf a.tar.zst --zstd src",
    "tar -czf etc-$(date +%F).tar.gz /etc",
])
def test_validate_accepts(cmd):
    assert TOOL.validate(cmd)[0]


@pytest.mark.parametrize("cmd", [
    "tar -qf a.tar",
    "tar -cjzf a.tar src",
    "tar -czf a.tgz",
    "tar --bogus -xf a.tar",
    "tar -f a.tar",
])
def test_validate_rejects(cmd):
    assert not TOOL.validate(cmd)[0]


def test_validate_never_touches_real_paths(tmp_path):
    victim = tmp_path / "keep.txt"
    victim.write_text("x")
    TOOL.validate(f"tar -czf {tmp_path}/out.tgz --remove-files {victim}")
    TOOL.validate(f"tar -xzf {tmp_path}/a.tgz -C {tmp_path}")
    assert victim.exists() and sorted(p.name for p in tmp_path.iterdir()) == ["keep.txt"]


# --------------------------------------------------------------------------- safety


@pytest.mark.parametrize("cmd", [
    "tar -czf a.tgz src",
    "tar -xzf a.tgz",
    "tar -xzf a.tgz -C /opt",
    "tar -tzf a.tgz | wc -l",
])
def test_not_destructive(cmd):
    assert not TOOL.is_destructive(cmd)


def test_remove_files_is_destructive_with_preview():
    cmd = "tar -czf logs.tar.gz --remove-files logs"
    assert TOOL.is_destructive(cmd)
    assert TOOL.refuse(cmd) is None
    assert TOOL.preview(cmd).startswith("find logs")


@pytest.mark.parametrize("cmd", [
    "tar -czf home.tar.gz --remove-files ~",
    "tar -czf etc.tar.gz --remove-files /etc",
    "tar -czf a.tar.gz --remove-files .",
    "tar -xzf a.tgz -C /",
])
def test_refused(cmd):
    assert TOOL.is_destructive(cmd)
    assert TOOL.refuse(cmd)


# --------------------------------------------------------------------------- parse / build

ROUNDTRIP = [
    "tar -czf backup.tar.gz /etc",
    "tar -czvf backup.tar.gz /etc /var/log",
    "tar -cjf a.tar.bz2 src",
    "tar -cJf a.tar.xz src",
    "tar -cf a.tar src",
    "tar -cf a.tar.zst --zstd src",
    "tar -czf etc-$(date +%F).tar.gz /etc",
    "tar -czf /backups/home.tar.gz ~",
    "tar -czf p.tar.gz --exclude=node_modules --exclude='*.log' project",
    "tar -czf logs.tar.gz --remove-files logs",
    "tar -xzf a.tar.gz",
    "tar -xzvf a.tar.gz -C /opt",
    "tar -xJkf a.tar.xz",
    "tar -xpf a.tar",
    "tar -xzf a.tgz -C /opt --strip-components=1",
    "tar -xzf a.tgz etc/hosts config.yml",
    "tar -xzf a.tgz --wildcards '*.conf'",
    "tar -xf a.tar.zst --zstd",
    "tar -tzf a.tgz",
    "tar -tzvf a.tgz",
    "tar -tjf a.tbz2 | wc -l",
    "tar -tzf a.tgz --wildcards '*.py'",
]


@pytest.mark.parametrize("cmd", ROUNDTRIP)
def test_parse_build_roundtrip(cmd):
    assert TOOL.build(TOOL.parse(cmd)) == cmd


def test_roundtrip_every_generated_command():
    bad = [c for _, c in TOOL.generate()
           if (s := TOOL.parse(c)) is None or not TOOL.equivalent(TOOL.build(s), c)]
    assert not bad, bad[:5]


@pytest.mark.parametrize("spelling,canonical", [
    ("tar czf a.tgz src", "tar -czf a.tgz src"),
    ("tar -zcvf a.tgz src", "tar -czvf a.tgz src"),
    ("tar -c -z -f a.tgz src", "tar -czf a.tgz src"),
    ("tar --create --gzip --file=a.tgz src", "tar -czf a.tgz src"),
    ("tar --create --gzip --file a.tgz src", "tar -czf a.tgz src"),
    ("tar -caf a.tar.xz src", "tar -cJf a.tar.xz src"),
    ("tar -xf a.tar.gz", "tar -xzf a.tar.gz"),
    ("tar xvf a.tar.bz2", "tar -xjvf a.tar.bz2"),
    ("tar -xzf a.tgz --directory=/opt", "tar -xzf a.tgz -C /opt"),
    ("tar -xzf a.tgz --strip-components 2", "tar -xzf a.tgz --strip-components=2"),
    ("tar -czf a.tgz --exclude '*.log' src/", "tar -czf a.tgz --exclude='*.log' src"),
    ("tar --list --file=a.tar", "tar -tf a.tar"),
])
def test_parse_normalises_spellings(spelling, canonical):
    assert TOOL.build(TOOL.parse(spelling)) == canonical
    assert TOOL.equivalent(spelling, canonical)


def test_equivalent_rejects_changes():
    assert not TOOL.equivalent("tar -czf a.tgz src", "tar -cjf a.tgz src")
    assert not TOOL.equivalent("tar -xzf a.tgz", "tar -xzf a.tgz -C /opt")
    assert not TOOL.equivalent("tar -tzf a.tgz", "tar -tzvf a.tgz")
    assert not TOOL.equivalent("tar -cf a.tar src", "tar -cf b.tar src")


@pytest.mark.parametrize("cmd", [
    "tar -rf a.tar x",                     # append
    "tar -uf a.tar x",                     # update
    "tar --delete -f a.tar x",
    "tar -cf - src",                       # archive to stdout
    "tar -czf a.tgz -C /var/www html",     # create with -C
    "tar -xzf a.tgz '*.conf'",             # glob without --wildcards
    "tar -tzf a.tgz | grep conf",
    "tar -czf a.tgz src --checkpoint=100",
    "tar -czf a.tgz --remove-files",       # no sources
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
    # create
    ("compress /var/log into logs.tar.gz", "tar -czf logs.tar.gz /var/log"),
    ("make a tarball of src excluding node_modules", "tar -czf src.tar.gz --exclude=node_modules src"),
    ("back up /etc to /backups with today's date", "tar -czf /backups/etc-$(date +%F).tar.gz /etc"),
    ("create an uncompressed tar of photos", "tar -cf photos.tar photos"),
    ("archive the logs folder with zstd", "tar -cf logs.tar.zst --zstd logs"),
    ("tar up my home directory into /mnt/usb/home.tar.gz verbosely", "tar -czvf /mnt/usb/home.tar.gz ~"),
    ("zip up ~/Documents and delete the originals", "tar -czf Documents.tar.gz --remove-files ~/Documents"),
    ("gzip the build directory", "tar -czf build.tar.gz build"),
    ("create backup.tar.bz2 from /home/alice and /etc", "tar -cjf backup.tar.bz2 /home/alice /etc"),
    ("compress the current folder excluding .git and log files",
     "tar -czf archive.tar.gz --exclude=.git --exclude='*.log' ."),
    ("make an xz archive of src", "tar -cJf src.tar.xz src"),
    # extract
    ("extract backup.tar.gz", "tar -xzf backup.tar.gz"),
    ("untar site.tgz into /var/www", "tar -xzf site.tgz -C /var/www"),
    ("extract only README.md from project.tar.gz", "tar -xzf project.tar.gz README.md"),
    ("unpack app.tar.gz to /opt dropping the top-level folder", "tar -xzf app.tar.gz -C /opt --strip-components=1"),
    ("extract dump.tar.xz without overwriting existing files", "tar -xJkf dump.tar.xz"),
    ("extract the python files from code.tar.gz", "tar -xzf code.tar.gz --wildcards '*.py'"),
    ("decompress archive.tbz2 into ~/projects", "tar -xjf archive.tbz2 -C ~/projects"),
    ("extract backup.tar preserving permissions", "tar -xpf backup.tar"),
    # list
    ("list what's in release.tar.xz", "tar -tJf release.tar.xz"),
    ("how many files are in data.tar.bz2", "tar -tjf data.tar.bz2 | wc -l"),
    ("show the contents of backup.tar with details", "tar -tvf backup.tar"),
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
def test_extract_without_archive_is_an_error(predictor):
    cmd, err = predictor.command("extract the archive")
    assert cmd is None and "archive" in err


@pytest.mark.slow
def test_val_accuracy(predictor):
    assert pipeline.evaluate(TOOL)["acc_in_schema"] >= 0.95
