"""aiman vs Qwen2.5-Coder-0.5B-Instruct (Q4_K_M, llama.cpp) on the same intents and the same machine.

Opt-in: runs only with `pytest -m bench`. Skips cleanly if llama.cpp or the model is missing.

  export AIMAN_QWEN_GGUF=~/models/qwen2.5-coder-0.5b-instruct-q4_k_m.gguf
  export AIMAN_LLAMA_SERVER=llama-server          # path to llama.cpp's server binary (default: on PATH)
  export AIMAN_BENCH_FILE=../aiman-bench/bench/find/real.jsonl   # optional external set
  export AIMAN_BENCH_LIMIT=50                     # optional: first N items per set (quick runs)
  pytest -m bench -s

Writes results/baseline.md and results/baseline.json. Asserts nothing about who wins:
it measures. llama-server is used for both cold and warm runs so the numbers don't
depend on llama-cli flags, which change between llama.cpp releases.
  cold = start server + load model + first answer      warm = answer with the model loaded
"""
import hashlib
import json
import os
import shutil
import socket
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from aiman.core import pipeline
from aiman.tools.find import TOOL

REPO = next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").exists())
RESULTS = Path(os.environ.get("AIMAN_RESULTS", REPO / "results"))
GGUF = os.environ.get("AIMAN_QWEN_GGUF", "")
SERVER = os.environ.get("AIMAN_LLAMA_SERVER", "llama-server")
LIMIT = int(os.environ.get("AIMAN_BENCH_LIMIT", "0")) or None
N_COLD = int(os.environ.get("AIMAN_BENCH_COLD_RUNS", "3"))
THREADS = os.environ.get("AIMAN_BENCH_THREADS", str(os.cpu_count() or 4))

SYSTEM = "Output only the GNU find command, nothing else."
SHOTS = [  # kept out of every evaluation set below
    ("list all shell scripts under /opt/tools", "find /opt/tools -type f -name '*.sh'"),
    ("delete empty directories under /srv/cache", "find /srv/cache -type d -empty -delete"),
]

pytestmark = pytest.mark.bench


@pytest.fixture(autouse=True, scope="module")
def _opt_in(request):
    if "bench" not in (request.config.getoption("markexpr") or ""):
        pytest.skip("benchmark: run with  pytest -m bench")


# --------------------------------------------------------------------------- data

def _load_sets():
    if not (pipeline.data_dir(TOOL) / "val.jsonl").exists():
        pipeline.build_dataset(TOOL)
    if not (pipeline.model_dir(TOOL) / "tagger.joblib").exists():
        pipeline.train(TOOL)
    shot_intents = {i.lower() for i, _ in SHOTS}
    val = [json.loads(l) for l in open(pipeline.data_dir(TOOL) / "val.jsonl")]
    sets = {"val (templated)": [
        {"id": f"val-{k}", "intent": r["instruction"], "references": [r["output"]], "in_schema": bool(r["slots"])}
        for k, r in enumerate(val) if r["instruction"].lower() not in shot_intents]}
    ext = os.environ.get("AIMAN_BENCH_FILE")
    if ext and Path(ext).exists():
        items = [json.loads(l) for l in open(ext) if l.strip()]
        for it in items:
            it.setdefault("in_schema", any(TOOL.parse(r) is not None for r in it["references"]))
        sets["external"] = [it for it in items if it["intent"].lower() not in shot_intents]
    return {k: v[:LIMIT] for k, v in sets.items()}


def _correct(pred, refs):
    return bool(pred) and any(pred.strip() == r.strip() or TOOL.equivalent(pred, r) for r in refs)


def _clean(text):
    """first line that looks like a find command, minus code fences / prompts."""
    for line in text.replace("```bash", "\n").replace("```sh", "\n").replace("```", "\n").splitlines():
        line = line.strip().lstrip("$ ").strip()
        if line == "find" or line.startswith("find "):
            return line
    return None


# --------------------------------------------------------------------------- aiman

def _aiman_cold_ms(intent):
    env = {**os.environ}
    t = time.perf_counter()
    subprocess.run([sys.executable, "-m", "aiman.cli", "find", "-n", intent], capture_output=True,
                   stdin=subprocess.DEVNULL, env=env, cwd=REPO, check=False)
    return (time.perf_counter() - t) * 1000


def _run_aiman(sets):
    p = pipeline.Predictor(TOOL)
    out = {}
    for name, items in sets.items():
        rows = []
        for it in items:
            t = time.perf_counter()
            cmd, _ = p.command(it["intent"])
            rows.append({"id": it["id"], "intent": it["intent"], "references": it["references"],
                         "pred": cmd, "ms": (time.perf_counter() - t) * 1000,
                         "ok": _correct(cmd, it["references"]), "in_schema": it["in_schema"]})
        out[name] = rows
    first = next(iter(sets.values()))
    cold = [_aiman_cold_ms(first[k % len(first)]["intent"]) for k in range(N_COLD)]
    size = sum(f.stat().st_size for f in pipeline.model_dir(TOOL).glob("*.joblib"))
    return out, cold, size


# --------------------------------------------------------------------------- qwen via llama-server

def _prompt(intent):
    msgs = [f"<|im_start|>system\n{SYSTEM}<|im_end|>"]
    for q, a in SHOTS:
        msgs += [f"<|im_start|>user\n{q}<|im_end|>", f"<|im_start|>assistant\n{a}<|im_end|>"]
    msgs += [f"<|im_start|>user\n{intent}<|im_end|>", "<|im_start|>assistant\n"]
    return "\n".join(msgs)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _post(port, path, body, timeout=120):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


class LlamaServer:
    def __init__(self):
        self.port = _free_port()
        self.proc = None

    def start(self, timeout=180):
        self.proc = subprocess.Popen(
            [SERVER, "-m", GGUF, "--port", str(self.port), "--host", "127.0.0.1", "-c", "2048",
             "-t", THREADS, "--log-disable"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.time() + timeout
        while time.time() < end:
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server exited with code {self.proc.returncode}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if r.status == 200:
                        return
            except (urllib.error.URLError, ConnectionError, TimeoutError):
                pass
            time.sleep(0.05)
        raise RuntimeError("llama-server did not become ready")

    def ask(self, intent):
        r = _post(self.port, "/completion", {"prompt": _prompt(intent), "n_predict": 96, "temperature": 0,
                                             "top_k": 1, "stop": ["<|im_end|>", "\n\n"], "cache_prompt": True})
        return r.get("content", "")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()


def _run_qwen(sets):
    first = next(iter(sets.values()))
    cold = []
    for k in range(N_COLD):
        srv = LlamaServer()
        t = time.perf_counter()
        try:
            srv.start()
            srv.ask(first[k % len(first)]["intent"])
            cold.append((time.perf_counter() - t) * 1000)
        finally:
            srv.stop()
    srv = LlamaServer()
    srv.start()
    out = {}
    try:
        srv.ask(SHOTS[0][0])  # warm the prompt cache once
        for name, items in sets.items():
            rows = []
            for it in items:
                t = time.perf_counter()
                raw = srv.ask(it["intent"])
                ms = (time.perf_counter() - t) * 1000
                cmd = _clean(raw)
                rows.append({"id": it["id"], "intent": it["intent"], "references": it["references"],
                             "raw": raw, "pred": cmd, "ms": ms,
                             "ok": _correct(cmd, it["references"]), "in_schema": it["in_schema"]})
            out[name] = rows
    finally:
        srv.stop()
    return out, cold, os.path.getsize(GGUF)


# --------------------------------------------------------------------------- report

def _acc(rows, in_schema_only):
    rs = [r for r in rows if r["in_schema"]] if in_schema_only else rows
    return (sum(r["ok"] for r in rs), len(rs))


def _p(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))] if xs else float("nan")


def _sha256(path, limit=None):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _report(systems):
    RESULTS.mkdir(parents=True, exist_ok=True)
    names = list(next(iter(systems.values()))["sets"])
    lines = ["# aiman find vs Qwen2.5-Coder-0.5B (Q4_K_M)", "",
             f"Machine: {os.uname().machine}, {os.cpu_count()} CPUs, {THREADS} threads for llama.cpp. "
             f"Cold runs: {N_COLD}. Latency is per intent.", "",
             "| Metric | " + " | ".join(systems) + " |", "|---" * (len(systems) + 1) + "|"]
    row = lambda label, f: lines.append(f"| {label} | " + " | ".join(f(s) for s in systems.values()) + " |")  # noqa: E731
    row("Size on disk", lambda s: f"{s['size'] / 1e6:.1f} MB")
    row("Cold start + answer, median", lambda s: f"{statistics.median(s['cold']):.0f} ms")
    allw = lambda s: [r["ms"] for rs in s["sets"].values() for r in rs]  # noqa: E731
    row("Warm answer, median", lambda s: f"{statistics.median(allw(s)):.1f} ms")
    row("Warm answer, p95", lambda s: f"{_p(allw(s), 0.95):.1f} ms")
    for n in names:
        for label, only in (("in-schema", True), ("all items", False)):
            def cell(s, n=n, only=only):
                k, t = _acc(s["sets"][n], only)
                return f"{k / t:.1%} ({k}/{t})" if t else "n/a"
            row(f"Accuracy, {n}, {label}", cell)
    lines += ["", f"Model: `{os.path.basename(GGUF)}` sha256 `{systems['Qwen 0.5B Q4']['sha256'][:16]}…`. "
              f"Prompt: system line + 2 shots, greedy decoding.", ""]
    (RESULTS / "baseline.md").write_text("\n".join(lines))
    (RESULTS / "baseline.json").write_text(json.dumps(systems, indent=1, default=str))
    print("\n" + "\n".join(lines))


# --------------------------------------------------------------------------- the benchmark

def test_aiman_vs_qwen():
    if not GGUF or not Path(GGUF).exists():
        pytest.skip("set AIMAN_QWEN_GGUF to the Q4_K_M .gguf file")
    if not shutil.which(SERVER) and not Path(SERVER).exists():
        pytest.skip(f"llama.cpp server not found ({SERVER}); set AIMAN_LLAMA_SERVER")
    sets = _load_sets()
    a_sets, a_cold, a_size = _run_aiman(sets)
    q_sets, q_cold, q_size = _run_qwen(sets)
    systems = {
        "aiman": {"sets": a_sets, "cold": a_cold, "size": a_size},
        "Qwen 0.5B Q4": {"sets": q_sets, "cold": q_cold, "size": q_size, "sha256": _sha256(GGUF)},
    }
    _report(systems)
    assert (RESULTS / "baseline.md").exists()
