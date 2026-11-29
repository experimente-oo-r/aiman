"""Tool-agnostic span tagger: token -> B-SLOT / O.

Windowed lexical features + logistic regression. Small, CPU-only, fast.
"""
import re

from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline


def _norm(w):
    return w.lower().strip("?,\"")


def _shape(w):
    s = re.sub(r"[A-Z]", "A", w)
    s = re.sub(r"[a-z]", "a", s)
    s = re.sub(r"\d", "9", s)
    return re.sub(r"(.)\1+", r"\1\1", s)


def features(toks, i):
    w = toks[i]
    lw = _norm(w)
    f = {
        "w": lw, "shape": _shape(w), "pre3": lw[:3], "suf3": lw[-3:], "suf2": lw[-2:],
        "is_digit": lw.isdigit(), "has_digit": any(c.isdigit() for c in lw),
        "starts_slash": lw.startswith("/") or lw.startswith("~"), "has_slash": "/" in lw,
        "starts_dot": lw.startswith("."), "has_dot": "." in lw[1:],
        "unit": bool(re.search(r"\d*(k|kb|m|mb|meg|megs|g|gb|gigabytes?|megabytes?|kilobytes?)$", lw)),
        "num_unit": bool(re.match(r"^\d+(k|kb|m|mb|g|gb)$", lw)),
        "pos": min(i, 5), "is_last": i == len(toks) - 1,
    }
    for d in (-3, -2, -1, 1, 2):
        j = i + d
        f[f"w{d}"] = _norm(toks[j]) if 0 <= j < len(toks) else ("<s>" if j < 0 else "</s>")
    f["bigram-1"] = f["w-1"] + "|" + lw
    f["bigram+1"] = lw + "|" + f["w1"]
    f["trigram-2"] = f["w-2"] + "|" + f["w-1"]
    return f


def train(rows):
    """rows: dicts with 'tokens' and 'tags' (rows without tags are skipped)."""
    X, y = [], []
    for r in rows:
        if not r.get("tags"):
            continue
        for i in range(len(r["tokens"])):
            X.append(features(r["tokens"], i))
            y.append(r["tags"][i])
    model = make_pipeline(DictVectorizer(sparse=True),
                          LogisticRegression(max_iter=2000, C=5.0, class_weight="balanced"))
    model.fit(X, y)
    return model


def predict_tags(model, toks):
    return list(model.predict([features(toks, i) for i in range(len(toks))])) if toks else []


def spans(model, text):
    """text -> {SLOT: [words...]}"""
    toks = text.split()
    out = {}
    for w, t in zip(toks, predict_tags(model, toks)):
        if t != "O":
            out.setdefault(t[2:], []).append(w.strip("?,\""))
    return out
