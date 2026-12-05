---
name: aiman
description: Develop and maintain the aiman codebase (plain-English intent -> Linux command via per-tool slot-filling models). Use for adding a new command tool (grep, tar, du, ...), improving a tool's accuracy, debugging a wrong prediction, changing core (tagger, classifiers, pipeline, safety, registry, CLI), retraining/evaluating, and release bookkeeping (README table, ROADMAP, pyproject).
---

# aiman maintainer guide

aiman turns an intent ("delete .log files older than 30 days in /var/log") into one shell
command. No LLM: each tool = a BIO span tagger + one sentence classifier per categorical
slot (scikit-learn, ~5 MB) + a deterministic rule engine that writes the command.

## Map

```
aiman/cli.py            aiman <tool> [-n|-y] "intent" | build|train|eval|all <tool> | list
aiman/core/tool.py      Tool ABC: the plugin contract (read this first)
aiman/core/pipeline.py  build_dataset -> label -> train -> Predictor -> evaluate; paths under $AIMAN_HOME
aiman/core/tagger.py    windowed lexical features + LogisticRegression, token -> B-SLOT/O
aiman/core/classifiers.py  TF-IDF word+char -> LogisticRegression, one per targets() key
aiman/core/safety.py    print, low-confidence warning (CONF_MIN=0.55), destructive preview/refuse/confirm, run
aiman/core/registry.py  any package in aiman/tools/ exposing TOOL is a tool
aiman/tools/find/       reference implementation (copy its shape)
  __init__.py   FindTool: wires the modules + destructive_pattern, equivalent, preview, refuse
  templates.py  generators g_*(), weights in GENS, hand-written MANPAGE pairs, generate(seed)
  slots.py      parse(cmd)->slots|None, build(slots)->canonical cmd, tag(), targets()
  rules.py      lexicons/normalisers + assemble(text, spans, classes) -> (slots, err)
  fixture.py    temp dir tree + sandbox rewrite; validate() and run() for equivalence
  schema.json   documentation of span/class slots (not read by code, but ship it)
tests/          conftest sets AIMAN_HOME to a temp dir; test_<tool>.py trains for real
data/, models/  generated artifacts (data/<tool>/{train,val}.jsonl, models/<tool>/*.joblib)
```

## How data flows (what must stay consistent)

1. `generate()` -> `(intent, command)` pairs. 2. `validate(cmd)` drops syntax errors.
3. `label()`: `parse(cmd)`; if `build(parse(cmd))` is not `equivalent` to cmd, slots=None
   (row is **out of schema**: kept in val for `acc_all`, excluded from training).
4. `tag(intent, slots)` -> BIO tags; `targets(slots, intent)` -> classifier labels.
5. Inference: `tagger.spans` + `classifiers.predict` -> `assemble()` -> `build()`.

Invariants:
- `build(parse(c)) == c` for canonical commands. Generators should emit canonical form
  (same flag order as `build`) or rows get dropped / scored only via `equivalent`.
- Every span label used in `tag()` must be something `assemble()` reads from `spans`;
  every key from `targets()` must be read in `assemble()` (`c[...]`). A classifier whose
  labels never vary is silently skipped by `classifiers.train` -> `c[key]` raises KeyError
  at inference. Give each target at least 2 labels in the data, or use `c.get`.
- `assemble()` must return the same slot dict shape that `parse()` returns.
- `generate(seed)` must be deterministic (tested). find's templates.py uses a module
  `rng` + global `pairs` list reset inside `generate()`; keep that reset if you copy it.
- `validate`/`run` must never execute anything destructive on the real system: the
  fixture rewrites paths to a temp tree and turns rm/mv/chmod/-delete into echo/-print.

## Commands

Environment: the interpreter on PATH is `/home/user/workspace/tinyllm/.env/bin/python`
(aiman installed editable there). pytest may be missing: `pip install -e '.[dev]'`.

```bash
python -m aiman.cli all <tool>        # build + train + eval (find: ~35 s)
python -m aiman.cli eval <tool>       # eval only, prints 5 misses
python -m aiman.cli <tool> -n "..."   # predict, never run
python .claude/skills/aiman/scripts/diagnose.py <tool>          # dataset health, no training
python .claude/skills/aiman/scripts/diagnose.py <tool> --misses # + eval misses grouped by slot
python .claude/skills/aiman/scripts/new_tool.py <cmd>           # scaffold a tool
pytest -q                             # trains into a temp AIMAN_HOME, never touches data/ models/
```

Never run a prediction without `-n` while testing: the CLI executes the command.

## Workflows

### Add a new command (next on ROADMAP.md)
1. `python .claude/skills/aiman/scripts/new_tool.py <cmd>` — creates `aiman/tools/<cmd>/`
   with stub modules, `tests/test_<cmd>.py`, and the pyproject package-data entry.
2. Design slots first (schema.json): span slots = free values copied from the intent
   (paths, patterns, numbers); class slots = closed sets (flags, modes, actions).
   Keep the schema small; out-of-schema commands are fine, they just score as misses.
3. `slots.py`: write `parse`/`build` and get round-trip tests green before any data.
4. `templates.py`: vocab lists + `g_*` generators + `GENS` weights; aim for several
   thousand unique pairs with varied phrasing (verbs, word order, casing noise).
5. `fixture.py`: sandbox that can syntax-check commands safely. For commands with no
   dry-run (`kill`, `systemctl`, `apt`), validate by parsing (`--help`-free) only and make
   `run()` compare normalised token bags instead of executing.
6. `rules.py`: lexicons, normalisers, `assemble`. Add fallbacks for spans the tagger misses.
7. Safety in `__init__.py`: `destructive_pattern`, `preview` (read-only listing of what
   would change), `refuse` (e.g. targets `/`, no filters). Destructive commands always
   need a typed `yes`; `-y` is ignored for them by core.
8. `diagnose.py <cmd>` until invalid/out-of-schema/rebuild-mismatch are understood,
   then `aiman all <cmd>`, then `pytest`. Target >= 0.95 `acc_in_schema` (find: 0.971).
9. Release: README tool table row (status, val accuracy, model MB from `train` output),
   ROADMAP "done", bump `version` in pyproject.toml.

### Improve accuracy / fix a wrong prediction
1. `diagnose.py <tool> --misses` groups misses by which slot differs.
2. Decide the layer:
   - span missing/wrong (e.g. `-name` dropped) -> tagger never saw this phrasing or
     `tag()` failed to mark the gold value: check the row's `tags` in data/<tool>/train.jsonl.
     Fix `tag()` matching or add phrasings to templates.
   - class wrong (action/type/flag) -> add/rebalance generator weights in `GENS`.
   - spans+classes right but command wrong -> bug in `assemble()`/normalisers in rules.py.
   - row unlabelled (slots null) -> `parse` doesn't cover it or generator isn't canonical.
3. Add the failing intent as an end-to-end case in tests/test_<tool>.py, re-run `all`.
Prefer fixing data/tagging over adding regex special cases to `assemble`.

### Change core
Core is shared by every tool: keep it tool-agnostic (no find-specific words). After a
change, rerun `all` for every tool in `aiman list` and compare accuracy to the README.

## Known issues (verify before relying on them)
- README says data/ and models/ are git-ignored but `.gitignore` has no such entries;
  they show as untracked. Don't commit them (≈8 MB).
- Eval misses for possessives ("bob's files" -> `-user bob`) and "named like *x*":
  assemble's USER regex / name_kind classifier.
- `fixture.fixture()` leaks a temp dir per process (fine, but don't rely on cleanup).
- find baseline (diagnose, 2026-11-29): 4673 pairs, 0 invalid, 475 out-of-schema (by design:
  -newer, -regex, -path ...), 4198 trainable; several `action`/`perm` labels have <10
  examples. diagnose.py takes ~25 s because validate() shells out once per pair.
- ls baseline (2026-11-29): 4774 pairs, all in schema, 99.2% val, 3.6 MB, `all ls` ~75 s.
  Its templates build commands via `slots.build(slot_dict)` (canonical by construction) and
  `equivalent` is slot equality only (fixture output can't tell `ls` from `ls -L`).
  Remaining misses: a bare `/` path is never tagged, because "marking folders with /"
  (the -p phrase) contains the same token; tagging it cost 1.3 points.
- find's `join_intent` uses `str.capitalize()`, which lowercases paths (`~/Downloads` ->
  `~/downloads`) in ~15% of intents. Fixed in ls (cost 3 points there); find still has it.
- Tools may import each other's lexicons (ls reuses find's EXT_LEX and EXTS).
- grep baseline (2026-11-29): 5120 pairs, all in schema, 97.7% val, 6.9 MB, `all grep` ~80 s;
  hand-written E2E 42/43. Multi-word patterns: core `tagger.spans` drops token positions, so
  grep's `rules._groups` re-locates tagged words in the text (contiguous = one pattern, a comma
  or gap starts a new one, a quoted group is taken whole from the raw text). Known gap:
  "in the php files in <dir>" is glob vs `-r --include` depending on the dir (GLOB_DIRS).
- The shell's `grep` may be ugrep (an alias/function); grep's fixture calls /usr/bin/grep.
- After scaffolding a tool, `pip install -e .` again: the registry didn't see the new package
  until the editable install was refreshed.
- new_tool.py appends the package-data line at the end of pyproject.toml, which assumes
  `[tool.setuptools.package-data]` is still the last table.
- tar baseline (2026-12-03): 5482 pairs, all in schema, 99.3% val, 2.9 MB, `all tar` ~60 s;
  hand-written E2E 22/22. Create without a named archive derives `<basename>.tar.<ext>` (rules +
  slots.derive); compression comes from the archive extension when there is one, the classifier
  only decides it for derived names. Plain extraction is deliberately NOT destructive (core's
  preview would refuse to run when nothing would be overwritten); only `--remove-files` and `-C /`
  are. Remaining misses: extension globs phrased as "YAML files" / "gzip archives" on list/extract.
- tests/test_ls.py has 5 fast failures (validate `--block-size=xyz`, `--time=atime` round-trip,
  out-of-schema `>`, `2>/dev/null`, `$(pwd)`) that predate tar.
