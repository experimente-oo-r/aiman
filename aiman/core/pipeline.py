"""Tool-agnostic pipeline: dataset -> slot labels -> train -> evaluate -> predict.

Files live under $AIMAN_HOME. Default: the repo root when run from a source checkout,
otherwise $XDG_DATA_HOME/aiman (usually ~/.local/share/aiman) for pip installs.
  data/<tool>/{train,val}.jsonl      models/<tool>/{tagger,classifiers}.joblib
"""
import json
import os
import random
from pathlib import Path

import joblib

from aiman.core import classifiers, tagger

def _default_home():
    repo = Path(__file__).resolve().parents[2]
    if (repo / "pyproject.toml").exists():          # running from a source checkout
        return repo
    xdg = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return Path(xdg) / "aiman"


HOME = Path(os.environ.get("AIMAN_HOME") or _default_home())


def data_dir(tool):
    return HOME / "data" / tool.name


def model_dir(tool):
    return HOME / "models" / tool.name


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


def _read(path):
    return [json.loads(l) for l in open(path)]


# ---------------------------------------------------------------- 1. dataset
def build_dataset(tool, seed=42, val_frac=0.05):
    pairs = tool.generate(seed)
    rows, bad = [], []
    for intent, cmd in pairs:
        ok, err = tool.validate(cmd)
        (rows if ok else bad).append({"instruction": intent, "output": cmd, **({} if ok else {"error": err})})
    rows = [label(tool, r) for r in rows]
    random.Random(seed).shuffle(rows)
    n_val = max(1, int(len(rows) * val_frac))
    _write(data_dir(tool) / "val.jsonl", rows[:n_val])
    _write(data_dir(tool) / "train.jsonl", rows[n_val:])
    in_schema = sum(1 for r in rows if r["slots"])
    stats = {"pairs": len(pairs), "valid": len(rows), "invalid": len(bad), "in_schema": in_schema,
             "train": len(rows) - n_val, "val": n_val}
    if bad:
        stats["first_invalid"] = bad[0]
    return stats


def label(tool, row):
    """Attach slots + BIO tags; rows whose rebuild isn't equivalent are left unlabelled."""
    s = tool.parse(row["output"])
    if s is not None and not tool.equivalent(tool.build(s), row["output"]):
        s = None
    toks, tags = tool.tag(row["instruction"], s) if s else (row["instruction"].split(), None)
    return {**row, "slots": s, "tokens": toks, "tags": tags}


# ---------------------------------------------------------------- 2. train
def train(tool):
    if not (data_dir(tool) / "train.jsonl").exists():
        build_dataset(tool)
    rows = [r for r in _read(data_dir(tool) / "train.jsonl") if r["slots"]]
    tg = tagger.train(rows)
    clf = classifiers.train([r["instruction"] for r in rows],
                            [tool.targets(r["slots"], r["instruction"]) for r in rows])
    md = model_dir(tool)
    md.mkdir(parents=True, exist_ok=True)
    joblib.dump(tg, md / "tagger.joblib", compress=3)
    joblib.dump(clf, md / "classifiers.joblib", compress=3)
    size = sum(p.stat().st_size for p in md.glob("*.joblib"))
    return {"rows": len(rows), "classifiers": len(clf), "model_mb": round(size / 1e6, 2)}


# ---------------------------------------------------------------- 3. predict
class Predictor:
    def __init__(self, tool):
        md = model_dir(tool)
        if not (md / "tagger.joblib").exists():
            raise SystemExit(f"aiman: no models for '{tool.name}'. Run: aiman all {tool.name}")
        self.tool = tool
        self.tagger = joblib.load(md / "tagger.joblib")
        self.clf = joblib.load(md / "classifiers.joblib")

    def slots(self, text):
        return self.tool.assemble(text, tagger.spans(self.tagger, text), classifiers.predict(self.clf, text))

    def command(self, text):
        s, err = self.slots(text)
        return (None, err) if err else (self.tool.build(s), None)

    def confidence(self, text):
        return classifiers.confidence(self.clf, text)


# ---------------------------------------------------------------- 4. evaluate
def evaluate(tool, split="val", show=0):
    rows = _read(data_dir(tool) / f"{split}.jsonl")
    p = Predictor(tool)
    in_schema = [r for r in rows if r["slots"]]
    ok, misses = 0, []
    for r in in_schema:
        cmd, err = p.command(r["instruction"])
        if cmd and (cmd == r["output"] or tool.equivalent(cmd, r["output"])):
            ok += 1
        else:
            misses.append({"intent": r["instruction"], "gold": r["output"], "pred": cmd or err})
    res = {"split": split, "in_schema": len(in_schema), "correct": ok,
           "acc_in_schema": round(ok / max(1, len(in_schema)), 4),
           "acc_all": round(ok / max(1, len(rows)), 4)}
    if show:
        res["misses"] = misses[:show]
    return res
