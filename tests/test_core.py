from aiman.core import registry, tagger
from aiman.core.tool import Tool


def test_registry_lists_find():
    assert "find" in registry.available()
    assert isinstance(registry.load("find"), Tool)


def test_tagger_features_window():
    f = tagger.features(["delete", "100MB", "files"], 1)
    assert f["num_unit"] and f["w-1"] == "delete" and f["w1"] == "files"
