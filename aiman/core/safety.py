"""Show, preview, confirm, run -- shared by every tool."""
import subprocess
import sys

CONF_MIN = 0.55


def _c():
    if sys.stdout.isatty():
        return {"y": "\033[33m", "r": "\033[31m", "b": "\033[1m", "0": "\033[0m"}
    return {"y": "", "r": "", "b": "", "0": ""}


def _ask(prompt):
    try:
        return input(prompt).strip().lower()
    except EOFError:
        return ""


def run(predictor, intent, dry=False, yes=False):
    C, tool = _c(), predictor.tool
    cmd, err = predictor.command(intent)
    if not cmd:
        print(f"{C['r']}aiman: can't map that intent ({err}). Try rephrasing or see `man {tool.name}`.{C['0']}")
        return 1
    conf, weak = predictor.confidence(intent)
    print(f"{C['b']}{cmd}{C['0']}")
    if conf < CONF_MIN:
        print(f"{C['y']}! low confidence ({conf:.2f}) on '{weak}' -- check the command{C['0']}")
    if dry:
        return 0

    if tool.is_destructive(cmd):
        reason = tool.refuse(cmd)
        if reason:
            print(f"{C['r']}refused: {reason}. Edit and run it yourself.{C['0']}")
            return 3
        pv = tool.preview(cmd)
        if pv:
            out = subprocess.run(["bash", "-c", pv], capture_output=True, text=True).stdout
            items = [l for l in out.splitlines() if l]
            print(f"{C['y']}destructive -- would affect {len(items)} item(s):{C['0']}")
            for i in items[:10]:
                print("   ", i)
            if len(items) > 10:
                print(f"    ... and {len(items) - 10} more")
            if not items:
                print("nothing matched; not running.")
                return 0
        if yes:
            print(f"{C['r']}-y ignored for destructive commands.{C['0']}")
        ok = _ask("type 'yes' to run: ") == "yes"
    elif yes:
        ok = True
    else:
        a = _ask("run it? [Y/n] " if conf >= CONF_MIN else "run it? [y/N] ")
        ok = a in ("y", "yes") or (a == "" and conf >= CONF_MIN)

    if not ok:
        print("cancelled.")
        return 0
    return subprocess.call(["bash", "-c", cmd])
