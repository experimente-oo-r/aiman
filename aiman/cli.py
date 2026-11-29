"""aiman command line.

  aiman find "delete .tmp files older than 7 days in /tmp"   # show, confirm, run
  aiman find -n "..."                                         # print only
  aiman build <tool> | train <tool> | eval <tool> | all <tool>
  aiman list
"""
import json
import sys

from aiman.core import pipeline, registry, safety

ADMIN = ("build", "train", "eval", "all", "list")


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip())
        return 0
    cmd = argv.pop(0)

    if cmd == "list":
        print("\n".join(registry.available()))
        return 0
    if cmd in ADMIN:
        if not argv:
            print(f"usage: aiman {cmd} <tool>")
            return 2
        tool = registry.load(argv[0])
        if cmd in ("build", "all"):
            print("dataset:", json.dumps(pipeline.build_dataset(tool)))
        if cmd in ("train", "all"):
            print("train:  ", json.dumps(pipeline.train(tool)))
        if cmd in ("eval", "all"):
            print("eval:   ", json.dumps(pipeline.evaluate(tool, show=5 if cmd == "eval" else 0), indent=1))
        return 0

    tool = registry.load(cmd)
    dry = yes = False
    while argv and argv[0] in ("-n", "--dry-run", "-y", "--yes"):
        flag = argv.pop(0)
        dry |= flag in ("-n", "--dry-run")
        yes |= flag in ("-y", "--yes")
    intent = " ".join(argv).strip()
    if not intent:
        print(f'usage: aiman {cmd} [-n|-y] "<intent>"')
        return 2
    return safety.run(pipeline.Predictor(tool), intent, dry=dry, yes=yes)


if __name__ == "__main__":
    sys.exit(main())
