"""Find tools: each package aiman/tools/<cmd>/ exposes TOOL = <Tool instance>."""
import importlib
import pkgutil

import aiman.tools


def available():
    return sorted(m.name for m in pkgutil.iter_modules(aiman.tools.__path__) if m.ispkg)


def load(name):
    if name not in available():
        raise SystemExit(f"aiman: no tool '{name}'. Available: {', '.join(available()) or 'none'}")
    return importlib.import_module(f"aiman.tools.{name}").TOOL
