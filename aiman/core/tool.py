"""The plugin contract every command in aiman/tools/<cmd>/ implements.

A tool supplies the command-specific parts; core supplies training, inference,
evaluation and the safety prompt. Add a command by subclassing Tool.
"""
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple

Slots = dict


class Tool(ABC):
    name: str = ""                 # e.g. "find"; also the CLI word: aiman find "..."
    destructive_pattern = None     # compiled regex; matches commands that change or remove things

    # ---- dataset
    @abstractmethod
    def generate(self, seed: int = 42) -> List[Tuple[str, str]]:
        """Return unique (intent, command) pairs."""

    @abstractmethod
    def validate(self, cmd: str) -> Tuple[bool, str]:
        """Syntax-check a command safely (sandbox). Returns (ok, error)."""

    # ---- slots
    @abstractmethod
    def parse(self, cmd: str) -> Optional[Slots]:
        """Command -> slots, or None if outside the schema."""

    @abstractmethod
    def build(self, slots: Slots) -> str:
        """Slots -> canonical command (the rule engine)."""

    @abstractmethod
    def tag(self, intent: str, slots: Slots) -> Tuple[List[str], List[str]]:
        """Intent + gold slots -> (tokens, BIO tags) for the span tagger."""

    @abstractmethod
    def targets(self, slots: Slots, intent: str) -> Dict[str, str]:
        """Gold slots -> {classifier name: label} for the sentence classifiers."""

    @abstractmethod
    def assemble(self, intent: str, spans: Dict[str, List[str]],
                 classes: Dict[str, str]) -> Tuple[Slots, Optional[str]]:
        """Predicted spans + classes -> slots (or an error message)."""

    # ---- evaluation / safety
    def equivalent(self, a: str, b: str) -> bool:
        """True if two commands do the same thing. Default: identical strings."""
        return a == b

    def preview(self, cmd: str) -> Optional[str]:
        """A read-only command listing what a destructive cmd would touch."""
        return None

    def refuse(self, cmd: str) -> Optional[str]:
        """Reason to refuse running cmd at all, or None."""
        return None

    def is_destructive(self, cmd: str) -> bool:
        return bool(self.destructive_pattern and self.destructive_pattern.search(cmd))
