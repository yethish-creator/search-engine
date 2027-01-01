"""Coloured logging, shared by the search tools.

    from src.utils.logging_utils import log, setup_logging, rgb, heat

    setup_logging()          # level: $SEARCH_LOG_LEVEL, else INFO
    log.info("hello")

Logs go to stderr, so stdout stays clean for results and --json piping.

Colour is on when stderr is a terminal. Set NO_COLOR=1 to turn it off,
or FORCE_COLOR=1 to keep it when output is redirected.
"""

import logging
import os
import sys


def _use_color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return sys.stderr.isatty()


USE_COLOR = _use_color()
if USE_COLOR and os.name == "nt":
    os.system("")  # turns on ANSI escape handling in legacy Windows consoles

RESET, DIM = "\033[0m", "\033[2m"
GREY = (150, 150, 150)
GREEN, YELLOW, RED = (80, 220, 100), (250, 210, 60), (240, 70, 70)

# One colour per level, cool -> hot.
LEVEL_COLORS = {
    logging.DEBUG: (120, 140, 170),     # blue-grey
    logging.INFO: (80, 220, 100),       # green
    logging.WARNING: (255, 165, 40),    # orange
    logging.ERROR: (240, 70, 70),       # red
    logging.CRITICAL: (230, 60, 200),   # magenta
}


def rgb(text: str, color: tuple[int, int, int]) -> str:
    """Wrap `text` in a 24-bit colour escape (no-op when colour is off)."""
    if not USE_COLOR:
        return text
    return f"\033[38;2;{color[0]};{color[1]};{color[2]}m{text}{RESET}"


def heat(text: str, value: float, good: float, bad: float) -> str:
    """Colour `text` on a green -> yellow -> red gradient. `value == good` is green,
    `value == bad` is red, and values in between blend. Works in either direction,
    so 'more links is good' and 'less time is good' both fit."""
    t = (value - good) / (bad - good) if bad != good else 0.0
    t = min(1.0, max(0.0, t))
    lo, hi, k = (GREEN, YELLOW, t * 2) if t < 0.5 else (YELLOW, RED, t * 2 - 1)
    return rgb(text, tuple(round(a + (b - a) * k) for a, b in zip(lo, hi)))


class ColorFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        stamp = f"{self.formatTime(record, '%H:%M:%S')}.{int(record.msecs):03d}"
        if USE_COLOR:
            stamp = f"{DIM}{stamp}{RESET}"
        level = rgb(f"{record.levelname:<7}", LEVEL_COLORS.get(record.levelno, GREY))
        line = f"{stamp} {level} {record.getMessage()}"
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


log = logging.getLogger("search")


def setup_logging(level: str | int | None = None) -> None:
    """Attach the coloured stderr handler. Safe to call more than once."""
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(ColorFormatter())
    log.handlers[:] = [handler]
    log.setLevel((level or os.environ.get("SEARCH_LOG_LEVEL", "INFO")).upper())
    log.propagate = False
