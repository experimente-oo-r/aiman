#!/usr/bin/env python3
"""Dataset health and miss analysis for an aiman tool.

  diagnose.py <tool>            generate + validate + label in memory (no files written, no training)
  diagnose.py <tool> --misses   also run the trained model on data/<tool>/val.jsonl and group misses
  diagnose.py <tool> -k 5       examples per bucket (default 3)
"""
import argparse
import collections
import json

from aiman.core import pipeline, registry


def dataset_report(tool, k):
    pairs = tool.generate(42)
    invalid, oos, mismatch, labelled = [], [], [], []
    for intent, cmd in pairs:
        ok, err = tool.validate(cmd)
        if not ok:
            invalid.append((intent, cmd, err))
            continue
        s = tool.parse(cmd)
        if s is None:
            oos.append((intent, cmd))
            continue
        rebuilt = tool.build(s)
        if not tool.equivalent(rebuilt, cmd):
            mismatch.append((intent, cmd, rebuilt))
            continue
        labelled.append((intent, s))

    print(f"pairs {len(pairs)}  invalid {len(invalid)}  out-of-schema {len(oos)}  "
          f"rebuild-mismatch {len(mismatch)}  trainable {len(labelled)}")
    for name, rows in (("invalid", invalid), ("out-of-schema", oos), ("rebuild-mismatch", mismatch)):
        for r in rows[:k]:
            print(f"  [{name}]", " || ".join(r))

    # span coverage: rows whose tags are all O (tagger learns nothing from them)
    untagged = [i for i, s in labelled if set(tool.tag(i, s)[1]) == {"O"}]
    print(f"rows with no tagged span: {len(untagged)}")

    # classifier label balance
    dist = collections.defaultdict(collections.Counter)
    for i, s in labelled:
        for key, lab in tool.targets(s, i).items():
            dist[key][lab] += 1
    print("classifier labels (rare = <10 examples):")
    for key, c in sorted(dist.items()):
        rare = [f"{l!r}:{n}" for l, n in c.items() if n < 10]
        note = "  CONSTANT -> classifier skipped" if len(c) < 2 else ""
        print(f"  {key:14} {len(c):3} labels{note}" + (f"  rare: {', '.join(rare[:6])}" if rare else ""))


def diff(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def miss_report(tool, k):
    rows = [json.loads(l) for l in open(pipeline.data_dir(tool) / "val.jsonl")]
    p = pipeline.Predictor(tool)
    buckets = collections.defaultdict(list)
    n = 0
    for r in rows:
        if not r["slots"]:
            continue
        n += 1
        pred, err = p.command(r["instruction"])
        if pred and (pred == r["output"] or tool.equivalent(pred, r["output"])):
            continue
        if err:
            key = f"error: {err}"
        else:
            ps = tool.parse(pred) or {}
            key = "slots differ: " + ",".join(diff(r["slots"], ps)) if ps else "pred out of schema"
        buckets[key].append((r["instruction"], r["output"], pred or err))
    total = sum(map(len, buckets.values()))
    print(f"\nval misses {total}/{n}")
    for key, items in sorted(buckets.items(), key=lambda x: -len(x[1])):
        print(f"  {len(items):3}  {key}")
        for i, g, pr in items[:k]:
            print(f"         {i!r}\n           gold {g}\n           pred {pr}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("tool")
    ap.add_argument("--misses", action="store_true")
    ap.add_argument("-k", type=int, default=3)
    a = ap.parse_args()
    tool = registry.load(a.tool)
    dataset_report(tool, a.k)
    if a.misses:
        miss_report(tool, a.k)


if __name__ == "__main__":
    main()
