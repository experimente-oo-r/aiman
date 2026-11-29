"""Tool-agnostic sentence classifiers: one model per categorical slot.

TF-IDF word 1-2grams + char 2-4grams -> logistic regression.
"""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline, make_union


def _make():
    feats = make_union(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                       TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True))
    return make_pipeline(feats, LogisticRegression(max_iter=3000, C=10))


def train(texts, labels):
    """texts: list[str]; labels: list[dict name->label]. Returns {name: model}."""
    models = {}
    for k in labels[0]:
        y = [d[k] for d in labels]
        if len(set(y)) < 2:
            continue
        models[k] = _make().fit(texts, y)
    return models


def predict(models, text):
    return {k: m.predict([text])[0] for k, m in models.items()}


def confidence(models, text):
    """Lowest top-class probability across classifiers -> (prob, classifier name)."""
    worst, which = 1.0, None
    for k, m in models.items():
        p = max(m.predict_proba([text])[0])
        if p < worst:
            worst, which = p, k
    return worst, which
