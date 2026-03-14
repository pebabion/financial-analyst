"""Manage a local Redis server for development.

Usage:
    python scripts/dev_redis.py start   # Start Redis server
    python scripts/dev_redis.py stop    # Stop Redis server
    python scripts/dev_redis.py status  # Check if Redis is running
"""

import shutil
import signal
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
REDIS_DIR = PROJECT_ROOT / "redisdata"
REDIS_URL_FILE = PROJECT_ROOT / ".redis_url"
REDIS_PID_FILE = REDIS_DIR / "redis.pid"
REDIS_PORT = 6380  # non-default to avoid conflicts


def _find_redis_server() -> str:
    path = shutil.which("redis-server")
    if not path:
        print("redis-server not found. Install with: brew install redis")
        sys.exit(1)
    return path


def start():
    REDIS_DIR.mkdir(exist_ok=True)

    if REDIS_PID_FILE.exists():
        pid = int(REDIS_PID_FILE.read_text().strip())
        try:
            import os

            os.kill(pid, 0)
            url = f"redis://localhost:{REDIS_PORT}/0"
            REDIS_URL_FILE.write_text(url)
            print(f"Redis already running (pid {pid})")
            print(url)
            return
        except OSError:
            REDIS_PID_FILE.unlink()

    redis_server = _find_redis_server()
    subprocess.Popen(
        [
            redis_server,
            "--port",
            str(REDIS_PORT),
            "--dir",
            str(REDIS_DIR),
            "--daemonize",
            "yes",
            "--pidfile",
            str(REDIS_PID_FILE),
            "--loglevel",
            "warning",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).wait()

    url = f"redis://localhost:{REDIS_PORT}/0"
    REDIS_URL_FILE.write_text(url)
    print(f"Redis started on port {REDIS_PORT}")
    print(url)


def stop():
    if REDIS_PID_FILE.exists():
        pid = int(REDIS_PID_FILE.read_text().strip())
        try:
            import os

            os.kill(pid, signal.SIGTERM)
            print("Redis stopped")
        except OSError:
            print("Redis was not running")
        REDIS_PID_FILE.unlink(missing_ok=True)
    else:
        print("Redis is not running")
    REDIS_URL_FILE.unlink(missing_ok=True)


def status():
    if not REDIS_PID_FILE.exists():
        print("Redis is not running")
        sys.exit(1)
    pid = int(REDIS_PID_FILE.read_text().strip())
    try:
        import os

        os.kill(pid, 0)
        print(f"Redis is running (pid {pid}, port {REDIS_PORT})")
    except OSError:
        print("Redis is not running (stale pid file)")
        REDIS_PID_FILE.unlink()
        sys.exit(1)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "start"
    commands = {"start": start, "stop": stop, "status": status}
    if cmd not in commands:
        print(f"Unknown command: {cmd}. Use: {', '.join(commands)}")
        sys.exit(1)
    commands[cmd]()
