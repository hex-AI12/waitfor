# waitfor

A tiny, zero-dependency CLI that blocks until a condition is met. Great for dev scripts, CI pipelines, Docker entrypoints, and Makefiles.

```bash
# Wait for a web server to be ready
waitfor http://localhost:3000 && npm test

# Wait for a database port to open
waitfor tcp://localhost:5432 --timeout 60

# Wait for a file to appear (e.g. a ready flag)
waitfor file:///tmp/server.ready

# Wait for a lock file to disappear
waitfor file-absent:///tmp/deploy.lock

# Wait for a command to succeed
waitfor -- pg_isready -U postgres -d mydb
```

## Installation

```bash
pip install waitfor
# or
pipx install waitfor
```

## Supported conditions

| Target format | What it checks |
|---------------|----------------|
| `http://...` or `https://...` | URL returns an acceptable HTTP status code |
| `tcp://host:port` | TCP port accepts connections |
| `host:port` | Shorthand for TCP (e.g. `localhost:5432`) |
| `file:///path` | File or directory exists |
| `file-absent:///path` | File or directory does NOT exist |
| `-- command [args]` | Command exits with code 0 |

## Options

```
usage: waitfor [options] target
       waitfor [options] -- command [args...]

  --timeout, -t SECONDS      Total wait time before giving up (default: 30, 0=forever)
  --interval, -i SECONDS     Time between poll attempts (default: 1)
  --status, -s CODE [CODE]   Acceptable HTTP status codes (default: 200)
  --connect-timeout SECONDS  Per-attempt connection timeout (default: 5)
  --quiet, -q                Suppress all output (exit code only)
  --verbose, -v              Print each attempt on a new line
```

## Exit codes

| Code | Meaning |
|------|---------|
| `0`  | Condition met successfully |
| `1`  | Timed out before condition was met |
| `2`  | Bad arguments / unrecognized target |

## Examples

```bash
# Wait up to 2 minutes for Postgres, check every 2 seconds
waitfor tcp://localhost:5432 --timeout 120 --interval 2

# Accept 200 or 301 from a URL
waitfor https://myapp.com/health --status 200 301

# CI-friendly: no output, just exit code
waitfor http://localhost:8080 --quiet && echo "server ready"

# Wait forever (use with care)
waitfor tcp://redis:6379 --timeout 0

# Docker entrypoint pattern
waitfor -- pg_isready -U postgres && exec "$@"
```

## Pre-commit / Makefile integration

```makefile
# Makefile
test: dev-server-ready
    pytest

dev-server-ready:
    waitfor http://localhost:8000 --timeout 30
```

## License

MIT
