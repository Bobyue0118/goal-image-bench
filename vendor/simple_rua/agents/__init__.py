"""Native CLI registry and the public adapter contract."""
from .base import Harness, Launch, ModelRequest, Opening
from .agy import Antigravity
from .claude import Claude
from .codex import Codex
from .dsh import DeepSeek
from .kimi import Kimi
from .opencode import OpenCode
from .qwen import Qwen

HARNESSES = {cls.name: cls for cls in (Codex, Claude, DeepSeek, Kimi, Qwen, Antigravity, OpenCode)}

__all__ = ("Harness", "Launch", "ModelRequest", "Opening", "HARNESSES",
           "Codex", "Claude", "DeepSeek", "Kimi", "Qwen", "Antigravity", "OpenCode")
