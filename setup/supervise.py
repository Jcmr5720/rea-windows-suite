"""Optional Windows supervisor for this suite's dashboard only."""
import argparse
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import subprocess
import sys
import time

MONITOR = Path(__file__).resolve().parents[1] / "apps/dashboard/monitor.py"


def delay(failures):
    return (2, 5, 15, 60)[failures - 1] if 1 <= failures <= 4 else None


def supervise(stop, flags, logger):
    failures = 0
    while not stop.exists():
        start = time.monotonic()
        try:
            with subprocess.Popen([str(Path(sys.executable).with_name("python.exe")), str(MONITOR), "--supervised", *flags],
                                  stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL,
                                  creationflags=subprocess.CREATE_NO_WINDOW) as child:
                logger.info("started pid=%d", child.pid)
                while child.poll() is None:
                    if stop.exists():
                        child.stdin.close()
                        try:
                            child.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            child.terminate()
                        logger.info("stopped")
                        return 0
                    time.sleep(1)
                if child.returncode == 0:
                    return 0
                logger.warning("monitor exit=%d", child.returncode)
                if child.returncode == 2:
                    return 2
        except OSError as exc:
            logger.error("launch error=%s", type(exc).__name__)
        failures = 1 if time.monotonic() - start >= 300 else failures + 1
        seconds = delay(failures)
        if seconds is None:
            logger.error("retry limit reached")
            return 1
        logger.info("retry seconds=%d", seconds)
        for _ in range(seconds):
            if stop.exists():
                return 0
            time.sleep(1)
    return 0


def main():
    import msvcrt
    parser = argparse.ArgumentParser()
    parser.add_argument("--stop", action="store_true")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    root = Path(os.environ["LOCALAPPDATA"]) / "REA-Windows-Suite" / "monitor"
    root.mkdir(parents=True, exist_ok=True)
    stop = root / "stop"
    if args.stop:
        stop.touch()
        return 0
    with (root / "lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return 1
        stop.unlink(missing_ok=True)
        handler = RotatingFileHandler(root / "supervisor.log", maxBytes=262144, backupCount=2)
        logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(message)s")
        flags = (["--demo"] if args.demo else []) + (["--no-browser"] if args.no_browser else [])
        return supervise(stop, flags, logging.getLogger("monitor"))


if __name__ == "__main__":
    raise SystemExit(main())
