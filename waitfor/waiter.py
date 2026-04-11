"""Core polling loop for waitfor."""
from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from typing import Callable

from .checks import CheckResult


@dataclass
class WaitConfig:
    timeout: float          # total seconds before giving up (0 = forever)
    interval: float         # seconds between polls
    quiet: bool             # suppress per-attempt output
    verbose: bool           # show full attempt messages


def wait_until(
    check_fn: Callable[[], CheckResult],
    label: str,
    config: WaitConfig,
) -> bool:
    """
    Poll check_fn until it returns ok=True or timeout is reached.

    Returns True on success, False on timeout.
    """
    deadline = time.monotonic() + config.timeout if config.timeout > 0 else None
    attempt = 0
    start = time.monotonic()

    while True:
        attempt += 1
        result = check_fn()
        elapsed = time.monotonic() - start

        if result.ok:
            if not config.quiet:
                _print_status(
                    "✓", label, result.message,
                    elapsed=elapsed, attempt=attempt, color="\033[32m"
                )
            return True

        if deadline is not None and time.monotonic() >= deadline:
            if not config.quiet:
                _print_status(
                    "✗", label, f"timed out after {elapsed:.1f}s ({attempt} attempts): {result.message}",
                    elapsed=elapsed, attempt=attempt, color="\033[31m"
                )
            return False

        if not config.quiet and config.verbose:
            _print_status(
                "…", label, result.message,
                elapsed=elapsed, attempt=attempt, color="\033[33m",
                end="\n"
            )
        elif not config.quiet:
            # Compact: overwrite same line
            msg = f"\033[33m…\033[0m {label}: {result.message} [{elapsed:.1f}s]"
            print(f"\r{msg:<78}", end="", flush=True)

        time.sleep(config.interval)


def _print_status(
    icon: str,
    label: str,
    message: str,
    elapsed: float,
    attempt: int,
    color: str,
    end: str = "\n",
) -> None:
    reset = "\033[0m"
    # Clear any overwrite line first
    print(f"\r{' ' * 80}\r", end="")
    print(f"{color}{icon}{reset} {label}: {message} [{elapsed:.1f}s, {attempt} attempt{'s' if attempt != 1 else ''}]", end=end, flush=True)
