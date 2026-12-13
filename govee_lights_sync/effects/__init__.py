"""The effects engine. No Music Assistant dependencies, so it is tested on its own."""

from .colors import NAMED_COLORS, PRESETS
from .engine import EffectEngine, EffectSettings
from .layout import DEFAULT_LAYOUT, LAYOUTS
from .signals import SignalTracker
from .styles import DEFAULT_STYLE, STYLES

__all__ = [
    "DEFAULT_LAYOUT",
    "DEFAULT_STYLE",
    "LAYOUTS",
    "NAMED_COLORS",
    "PRESETS",
    "STYLES",
    "EffectEngine",
    "EffectSettings",
    "SignalTracker",
]
