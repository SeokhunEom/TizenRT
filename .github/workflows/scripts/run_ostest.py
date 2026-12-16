#!/usr/bin/env python3
"""Run OSTest on a fresh QEMU guest and verify the selected cases ran."""
import re
import sys
from pathlib import Path

import pexpect

from run_kernel_tc import UartLog


# user_main can exit successfully even when a test was omitted or skipped.
# Keep the required cases independent of the build's effective configuration.
CASES = {
    "all": {
        "vfork()", "getopt", "setvbuf", "/dev/null", "AIO", "task_restart",
        "waitpid", "mutex", "recursive mutex", "pthread-specific data",
        "cancel", "robust", "semaphore", "timed semaphore", "Named semaphore",
        "pthread_exit()", "pthread_rwlock", "pthread_rwlock_cancel",
        "pthread_cleanup", "timed wait", "timed message queue", "sigprocmask",
        "message queue", "signal handler", "nested signal handler",
        "POSIX timer", "round-robin scheduler", "barrier", "setjmp",
        "priority inheritance", "scheduler lock",
    },
    "cond": {"condition variable"},
}
END = rb"ostest_main: Exiting with status (-?\d+)\r*\n"
FATAL = rb"Assertion failed|qemu: fatal:|HardFault|PANIC"
FAILURE = re.compile(
    r"\b(ERROR|FAIL|FAILED|Skipping|Skipped)\b|\bnerrors=[1-9]|Thread order unexpected|"
    r"\bErrors[ \t]+(?:[1-9]|0[ \t]+[1-9])"
)


def check_output(profile, output, status):
    lines = output.translate(None, b"\r\0").decode(errors="replace").splitlines()
    if status != 0:
        return False, f"OSTest exited with status {status}"
    for line in lines:
        # waitpid and cancel explicitly report expected ECHILD/ESRCH as PASS.
        if FAILURE.search(line) or ("PASS" not in line and re.search(r"\b[Ff]ailed\b", line)):
            return False, f"OSTest diagnostic: {line.strip()}"
    if "user_main: Exiting" not in lines:
        return False, "Missing user_main exit"
    missing = sorted(case for case in CASES[profile] if f"user_main: {case} test" not in lines)
    if missing:
        return False, "Missing OSTest cases: " + ", ".join(missing)
    if profile == "cond":
        if not any(re.fullmatch(r"cond_test: Loops\s+[1-9]\d*\s+[1-9]\d*", line) for line in lines):
            return False, "Condition variable threads did not both run"
        if not any(re.fullmatch(r"cond_test: Errors\s+0\s+0", line) for line in lines):
            return False, "Missing zero-error condition variable report"
    else:
        child = r"vfork_test: Child \d+ ran and exited before the parent resumed"
        if not any(re.fullmatch(child, line) for line in lines):
            return False, "Missing vfork child completion"
        if "aio_test: Test completed successfully" not in lines:
            return False, "Missing AIO completion"
    return True, f"PASS {len(CASES[profile])}, exit status 0"


def run(qemu, kernel, log, profile):
    # Advance timers using guest instructions to avoid host scheduling jitter.
    args = ["-icount", "shift=6,sleep=off", "-M", "lm3s6965evb", "-kernel",
            kernel, "-nographic", "-monitor", "none", "-net", "none"]
    with pexpect.spawn(qemu, args, echo=False) as guest:
        guest.logfile_read = log
        stage = "TASH prompt"
        try:
            guest.expect_exact(b"TASH>>", timeout=60)
            guest.send(b"ostest\r")
            stage = "OSTest completion"
            if guest.expect([END, FATAL], timeout=1200) == 1:
                guest.expect([pexpect.EOF, pexpect.TIMEOUT], timeout=5)
                return False, "Guest assertion or fatal error during OSTest"
            return check_output(profile, guest.before, int(guest.match.group(1)))
        except pexpect.EOF:
            return False, f"QEMU exited before {stage}"
        except pexpect.TIMEOUT:
            return False, f"Timed out waiting for {stage}"


def main(qemu, kernel, output, profile):
    directory = Path(output)
    with (directory / "ostest-uart.log").open("wb") as log:
        success, result = run(qemu, kernel, UartLog(log), profile)
    print(result)
    (directory / "ostest.txt").write_text(result + "\n")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
