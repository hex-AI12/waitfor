"""Tests for the CLI layer."""
from pathlib import Path

import pytest

from waitfor.cli import main


def test_no_args_returns_2():
    rc = main([])
    assert rc == 2


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    out, _ = capsys.readouterr()
    assert "waitfor" in out


def test_file_exists_target(tmp_path):
    f = tmp_path / "ready.flag"
    f.write_text("yes")
    rc = main([f"file://{f}", "--timeout", "5", "--quiet"])
    assert rc == 0


def test_file_missing_timeout(tmp_path):
    rc = main([f"file://{tmp_path}/missing.flag", "--timeout", "0.1", "--quiet"])
    assert rc == 1


def test_file_absent_target(tmp_path):
    rc = main([f"file-absent://{tmp_path}/not_there.lock", "--timeout", "5", "--quiet"])
    assert rc == 0


def test_file_url_preserves_encoded_path_chars(tmp_path):
    nested = tmp_path / "has # marker"
    nested.mkdir()
    f = nested / "ready flag.txt"
    f.write_text("yes")
    rc = main([f.as_uri(), "--timeout", "5", "--quiet"])
    assert rc == 0


def test_file_url_rejects_remote_hosts():
    rc = main(["file://example.com/tmp/ready.flag", "--quiet"])
    assert rc == 2


def test_cmd_mode_success():
    # waitfor --timeout 5 --quiet -- true
    rc = main(["--timeout", "5", "--quiet", "--", "true"])
    assert rc == 0


def test_cmd_mode_failure():
    # waitfor --timeout 0.2 --quiet -- false
    rc = main(["--timeout", "0.2", "--quiet", "--", "false"])
    assert rc == 1


def test_unknown_scheme_returns_2():
    rc = main(["ftp://localhost:21", "--quiet"])
    assert rc == 2


def test_bare_hostport_invalid_port():
    # Should fall through to "unrecognized" error
    rc = main(["localhost:notaport", "--quiet"])
    assert rc == 2


def test_http_target_refused():
    rc = main(["http://127.0.0.1:19890/", "--timeout", "0.1", "--quiet"])
    assert rc == 1
