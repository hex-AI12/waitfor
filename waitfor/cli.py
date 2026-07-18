"""CLI entry point for waitfor."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from urllib.parse import urlparse

from . import __version__
from .checks import check_command, check_file, check_file_absent, check_tcp, check_url
from .waiter import WaitConfig, wait_until


def non_negative_seconds(value: str) -> float:
    try:
        seconds = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a number of seconds") from exc
    if seconds < 0:
        raise argparse.ArgumentTypeError("must be greater than or equal to 0")
    return seconds


def positive_seconds(value: str) -> float:
    seconds = non_negative_seconds(value)
    if seconds == 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return seconds


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="waitfor",
        description=(
            "Block until a condition is met: URL is up, port is open, "
            "file exists, or command succeeds."
        ),
        epilog="""
examples:
  waitfor http://localhost:3000
  waitfor tcp://localhost:5432
  waitfor file:///tmp/ready.flag
  waitfor file-absent:///tmp/lock.pid
  waitfor cmd -- pg_isready -U postgres
  waitfor http://api:8080/health --status 200 401 --timeout 60
  waitfor tcp://redis:6379 --timeout 30 --interval 0.5
""",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    p.add_argument(
        "target",
        nargs="?",
        help=(
            "What to wait for. Supports: "
            "http[s]://..., tcp://host:port, "
            "file:///path, file-absent:///path"
        ),
    )
    p.add_argument(
        "rest",
        nargs="*",
        help="For 'cmd' mode: command and args after '--'",
    )

    p.add_argument(
        "--timeout", "-t",
        type=non_negative_seconds,
        default=30.0,
        metavar="SECONDS",
        help="Total time to wait before giving up (default: 30s, 0=forever)",
    )
    p.add_argument(
        "--interval", "-i",
        type=positive_seconds,
        default=1.0,
        metavar="SECONDS",
        help="Time between poll attempts (default: 1s)",
    )
    p.add_argument(
        "--status", "-s",
        type=int,
        nargs="+",
        default=[200],
        metavar="CODE",
        help="Acceptable HTTP status codes (default: 200)",
    )
    p.add_argument(
        "--connect-timeout",
        type=positive_seconds,
        default=5.0,
        metavar="SECONDS",
        help="Per-attempt connection timeout (default: 5s)",
    )
    p.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="Suppress all output (exit code only)",
    )
    p.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print each attempt on a new line instead of overwriting",
    )
    p.add_argument(
        "--version", "-V",
        action="version",
        version=f"waitfor {__version__}",
    )

    return p


def _parse_tcp(target: str) -> tuple[str, int]:
    """Parse tcp://host:port into (host, port)."""
    parsed = urlparse(target)
    host = parsed.hostname or "localhost"
    port = parsed.port
    if port is None:
        raise ValueError(f"TCP target requires a port: {target!r}")
    return host, port


def main(argv: list[str] | None = None) -> int:
    # Pre-process: if -- appears in argv, split into flags and command
    # e.g. ["--timeout", "5", "--", "pg_isready", "-U", "postgres"]
    # → flags: ["--timeout", "5"], cmd: ["pg_isready", "-U", "postgres"]
    _cmd_override: list[str] | None = None
    if argv is None:
        argv = sys.argv[1:]
    if "--" in argv:
        sep_idx = argv.index("--")
        _cmd_override = argv[sep_idx + 1:]
        argv = argv[:sep_idx]  # strip -- and everything after

    parser = build_parser()
    args = parser.parse_args(argv)

    config = WaitConfig(
        timeout=args.timeout,
        interval=args.interval,
        quiet=args.quiet,
        verbose=args.verbose,
    )

    # ── Dispatch on target scheme ────────────────────────────────────────────

    if _cmd_override is not None:
        # cmd mode: waitfor [options] -- command [args...]
        cmd = _cmd_override
        if not cmd:
            print("Error: no command specified after '--'", file=sys.stderr)
            return 2
        label = f"cmd: {' '.join(cmd)}"
        check_fn = lambda: check_command(cmd, timeout=args.connect_timeout)
        success = wait_until(check_fn, label, config)
        return 0 if success else 1

    rest = args.rest
    if args.target in (None, "cmd") and rest:
        cmd = rest
        label = f"cmd: {' '.join(cmd)}"
        check_fn = lambda: check_command(cmd, timeout=args.connect_timeout)
        success = wait_until(check_fn, label, config)
        return 0 if success else 1

    if not args.target:
        parser.print_help()
        return 2

    target = args.target

    if target.startswith("http://") or target.startswith("https://"):
        label = f"HTTP {target}"
        accepted = tuple(args.status)
        check_fn = lambda: check_url(target, status_codes=accepted, timeout=args.connect_timeout)
        success = wait_until(check_fn, label, config)
        return 0 if success else 1

    if target.startswith("tcp://"):
        try:
            host, port = _parse_tcp(target)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 2
        label = f"TCP {host}:{port}"
        check_fn = lambda: check_tcp(host, port, timeout=args.connect_timeout)
        success = wait_until(check_fn, label, config)
        return 0 if success else 1

    if target.startswith("file:///") or target.startswith("file://"):
        path_str = target.replace("file://", "").replace("file:///", "/")
        path = Path(path_str) if path_str.startswith("/") else Path("/" + path_str)
        label = f"file: {path}"
        check_fn = lambda: check_file(path)
        success = wait_until(check_fn, label, config)
        return 0 if success else 1

    if target.startswith("file-absent:///") or target.startswith("file-absent://"):
        path_str = target.replace("file-absent://", "").replace("file-absent:///", "/")
        path = Path(path_str) if path_str.startswith("/") else Path("/" + path_str)
        label = f"file-absent: {path}"
        check_fn = lambda: check_file_absent(path)
        success = wait_until(check_fn, label, config)
        return 0 if success else 1

    # Bare host:port shorthand (e.g. "localhost:5432")
    if ":" in target and not target.startswith("/") and not "/" in target.split(":")[1]:
        parts = target.rsplit(":", 1)
        try:
            host = parts[0]
            port = int(parts[1])
            label = f"TCP {host}:{port}"
            check_fn = lambda: check_tcp(host, port, timeout=args.connect_timeout)
            success = wait_until(check_fn, label, config)
            return 0 if success else 1
        except ValueError:
            pass

    print(f"Error: unrecognized target format: {target!r}", file=sys.stderr)
    print("Supported: http[s]://..., tcp://host:port, host:port, file:///path, file-absent:///path", file=sys.stderr)
    print("For commands: waitfor -- <command> [args...]", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
