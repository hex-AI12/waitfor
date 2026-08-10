"""Condition check implementations for waitfor."""
from __future__ import annotations

import socket
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CheckResult:
    ok: bool
    message: str


def check_url(url: str, status_codes: tuple[int, ...] = (200,), timeout: float = 5.0) -> CheckResult:
    """Check if a URL returns one of the expected HTTP status codes.

    Prefer HEAD because it is lightweight, but fall back to GET when an
    otherwise healthy endpoint rejects HEAD. Many framework health routes only
    implement GET and return 405/501 for HEAD; treating that as a failed wait
    makes waitfor time out even though the service is ready.
    """

    def attempt(method: str) -> CheckResult:
        req = urllib.request.Request(url, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            code = resp.status
            if code in status_codes:
                return CheckResult(ok=True, message=f"HTTP {code}")
            return CheckResult(ok=False, message=f"HTTP {code} (expected one of {status_codes})")

    try:
        return attempt("HEAD")
    except urllib.error.HTTPError as e:
        if e.code in (405, 501):
            try:
                return attempt("GET")
            except urllib.error.HTTPError as get_error:
                code = get_error.code
                if code in status_codes:
                    return CheckResult(ok=True, message=f"HTTP {code}")
                return CheckResult(ok=False, message=f"HTTP {code}")
        code = e.code
        if code in status_codes:
            return CheckResult(ok=True, message=f"HTTP {code}")
        return CheckResult(ok=False, message=f"HTTP {code}")
    except urllib.error.URLError as e:
        return CheckResult(ok=False, message=f"URL error: {e.reason}")
    except TimeoutError:
        return CheckResult(ok=False, message="connection timed out")
    except OSError as e:
        return CheckResult(ok=False, message=str(e))


def check_tcp(host: str, port: int, timeout: float = 5.0) -> CheckResult:
    """Check if a TCP port is accepting connections."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return CheckResult(ok=True, message=f"TCP {host}:{port} open")
    except ConnectionRefusedError:
        return CheckResult(ok=False, message=f"TCP {host}:{port} refused")
    except TimeoutError:
        return CheckResult(ok=False, message=f"TCP {host}:{port} timed out")
    except OSError as e:
        return CheckResult(ok=False, message=str(e))


def check_file(path: Path) -> CheckResult:
    """Check if a file or directory exists."""
    if path.exists():
        kind = "directory" if path.is_dir() else "file"
        return CheckResult(ok=True, message=f"{kind} exists: {path}")
    return CheckResult(ok=False, message=f"not found: {path}")


def check_file_absent(path: Path) -> CheckResult:
    """Check if a file or directory does NOT exist."""
    if not path.exists():
        return CheckResult(ok=True, message=f"absent: {path}")
    kind = "directory" if path.is_dir() else "file"
    return CheckResult(ok=False, message=f"{kind} still exists: {path}")


def check_command(cmd: list[str], timeout: float = 10.0) -> CheckResult:
    """Check if a shell command exits with code 0."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
        )
        if result.returncode == 0:
            return CheckResult(ok=True, message=f"command succeeded (exit 0)")
        return CheckResult(
            ok=False,
            message=f"command failed (exit {result.returncode})",
        )
    except subprocess.TimeoutExpired:
        return CheckResult(ok=False, message=f"command timed out after {timeout}s")
    except FileNotFoundError as e:
        return CheckResult(ok=False, message=f"command not found: {e}")
    except OSError as e:
        return CheckResult(ok=False, message=str(e))
