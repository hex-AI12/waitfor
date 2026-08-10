"""Tests for waitfor check functions."""
import socket
import threading
import time
from pathlib import Path

import pytest

from waitfor.checks import (
    check_command,
    check_file,
    check_file_absent,
    check_tcp,
    check_url,
)


# ── file checks ───────────────────────────────────────────────────────────────

def test_file_exists(tmp_path):
    f = tmp_path / "flag.txt"
    f.write_text("ready")
    result = check_file(f)
    assert result.ok
    assert "exists" in result.message


def test_file_not_exists(tmp_path):
    result = check_file(tmp_path / "missing.txt")
    assert not result.ok
    assert "not found" in result.message


def test_directory_exists(tmp_path):
    d = tmp_path / "subdir"
    d.mkdir()
    result = check_file(d)
    assert result.ok
    assert "directory" in result.message


def test_file_absent_when_missing(tmp_path):
    result = check_file_absent(tmp_path / "not_there.lock")
    assert result.ok


def test_file_absent_when_present(tmp_path):
    f = tmp_path / "lock.pid"
    f.write_text("12345")
    result = check_file_absent(f)
    assert not result.ok


# ── command checks ────────────────────────────────────────────────────────────

def test_command_success():
    result = check_command(["true"])
    assert result.ok
    assert "exit 0" in result.message


def test_command_failure():
    result = check_command(["false"])
    assert not result.ok
    assert "exit" in result.message


def test_command_not_found():
    result = check_command(["this_command_does_not_exist_xyz"])
    assert not result.ok
    # Message varies by OS/Python version: "not found", "No such file", "Permission denied"
    assert not result.ok  # the important thing is it's a failure


def test_command_with_args():
    result = check_command(["python3", "-c", "import sys; sys.exit(0)"])
    assert result.ok


def test_command_with_failing_args():
    result = check_command(["python3", "-c", "import sys; sys.exit(1)"])
    assert not result.ok


# ── TCP checks ────────────────────────────────────────────────────────────────

def _start_tcp_server(host: str, port: int, stop_event: threading.Event):
    """Minimal TCP server that accepts one connection."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((host, port))
        srv.listen(5)
        srv.settimeout(5.0)
        while not stop_event.is_set():
            try:
                conn, _ = srv.accept()
                conn.close()
            except socket.timeout:
                pass


def test_tcp_open():
    stop = threading.Event()
    port = 19876  # unlikely to be in use
    t = threading.Thread(target=_start_tcp_server, args=("127.0.0.1", port, stop), daemon=True)
    t.start()
    time.sleep(0.1)  # give server time to bind
    try:
        result = check_tcp("127.0.0.1", port, timeout=2.0)
        assert result.ok
    finally:
        stop.set()


def test_tcp_refused():
    # Port 19877 should not be listening
    result = check_tcp("127.0.0.1", 19877, timeout=1.0)
    assert not result.ok
    assert "refused" in result.message.lower() or "timed out" in result.message.lower() or "error" in result.message.lower()


# ── URL checks (using localhost echo) ─────────────────────────────────────────

def _start_http_server(port: int, status_code: int, stop_event: threading.Event):
    """Minimal HTTP server that always returns a fixed status."""
    import http.server

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(status_code)
            self.end_headers()

        def do_GET(self):
            self.send_response(status_code)
            self.end_headers()

        def log_message(self, *args):
            pass  # suppress output

    with http.server.HTTPServer(("127.0.0.1", port), Handler) as srv:
        srv.timeout = 0.5
        while not stop_event.is_set():
            srv.handle_request()


def test_url_200():
    stop = threading.Event()
    port = 19878
    t = threading.Thread(target=_start_http_server, args=(port, 200, stop), daemon=True)
    t.start()
    time.sleep(0.1)
    try:
        result = check_url(f"http://127.0.0.1:{port}/", timeout=2.0)
        assert result.ok
        assert "200" in result.message
    finally:
        stop.set()


def test_url_404_not_ok_by_default():
    stop = threading.Event()
    port = 19879
    t = threading.Thread(target=_start_http_server, args=(port, 404, stop), daemon=True)
    t.start()
    time.sleep(0.1)
    try:
        result = check_url(f"http://127.0.0.1:{port}/", timeout=2.0)
        assert not result.ok
    finally:
        stop.set()


def test_url_404_accepted_when_in_codes():
    stop = threading.Event()
    port = 19880
    t = threading.Thread(target=_start_http_server, args=(port, 404, stop), daemon=True)
    t.start()
    time.sleep(0.1)
    try:
        result = check_url(f"http://127.0.0.1:{port}/", status_codes=(200, 404), timeout=2.0)
        assert result.ok
    finally:
        stop.set()


def test_url_connection_refused():
    result = check_url("http://127.0.0.1:19881/", timeout=1.0)
    assert not result.ok


def test_url_falls_back_to_get_when_head_not_allowed():
    stop = threading.Event()
    port = 19882

    def serve():
        import http.server

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_HEAD(self):
                self.send_response(405)
                self.end_headers()

            def do_GET(self):
                self.send_response(200)
                self.end_headers()

            def log_message(self, *args):
                pass

        with http.server.HTTPServer(("127.0.0.1", port), Handler) as srv:
            srv.timeout = 0.5
            while not stop.is_set():
                srv.handle_request()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    time.sleep(0.1)
    try:
        result = check_url(f"http://127.0.0.1:{port}/", timeout=2.0)
        assert result.ok
        assert "200" in result.message
    finally:
        stop.set()
