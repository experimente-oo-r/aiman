import pytest

from aiman.core import pipeline
from aiman.tools.find import TOOL


def test_generate_is_deterministic():
    assert TOOL.generate(1) == TOOL.generate(1)


def test_validate_flags_bad_syntax():
    assert TOOL.validate("find . -type f -name '*.py'")[0]
    assert not TOOL.validate("find . -bogus")[0]


@pytest.mark.parametrize("cmd", [
    "find /var/log -type f -name '*.log' -mtime +30 -delete",
    "find . -name node_modules -prune -o -type f -name '*.md' -print",
    "find /etc -type f -name '*.conf' -exec grep -l 'localhost' {} +",
    "find ~ -type d -empty | wc -l",
])
def test_parse_build_roundtrip(cmd):
    assert TOOL.build(TOOL.parse(cmd)) == cmd


def test_safety_rules():
    assert TOOL.is_destructive("find /tmp -name '*.tmp' -delete")
    assert not TOOL.is_destructive("find /tmp -name '*.tmp'")
    assert TOOL.refuse("find / -name '*.log' -delete")
    assert TOOL.refuse("find /tmp -delete")
    assert TOOL.refuse("find /tmp -name '*.tmp' -delete") is None
    assert TOOL.preview("find /tmp -name '*.tmp' -exec rm {} +") == "find /tmp -name '*.tmp' -print"


@pytest.fixture(scope="module")
def predictor():
    pipeline.build_dataset(TOOL)
    pipeline.train(TOOL)
    return pipeline.Predictor(TOOL)


@pytest.mark.parametrize("intent,cmd", [
    ("delete .log files older than 30 days in /var/log", "find /var/log -type f -name '*.log' -mtime +30 -delete"),
    ("count jpg files in my home folder", "find ~ -type f -name '*.jpg' | wc -l"),
    ("list files larger than 500MB in /var", "find /var -type f -size +500M"),
])
def test_end_to_end(predictor, intent, cmd):
    assert predictor.command(intent)[0] == cmd


def test_val_accuracy(predictor):
    assert pipeline.evaluate(TOOL)["acc_in_schema"] >= 0.95
