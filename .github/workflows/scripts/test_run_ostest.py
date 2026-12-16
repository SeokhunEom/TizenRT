"""Regression checks for OSTest UART verdicts."""
import unittest

from run_ostest import CASES, check_output


class OSTestOutput(unittest.TestCase):
    def setUp(self):
        self.full = b"".join(f"user_main: {case} test\r\r\n".encode() for case in CASES["all"])
        self.full += (
            b"vfork_test: Child 8 ran and exited before the parent resumed\r\n"
            b"aio_test: Test completed successfully\r\n"
            b"waitpid_last: PASS: PID 12 waitpid failed with ECHILD.\r\n"
            b"cancel_test: PASS pthread_join failed with status=ESRCH\r\n"
            b"user_main: Exiting\r\n"
        )

    def test_requires_success_and_coverage(self):
        self.assertTrue(check_output("all", self.full, 0)[0])
        self.assertFalse(check_output("all", self.full, 1)[0])
        for marker in (b"vfork_test: Child", b"aio_test:", b"user_main: Exiting", b"setjmp test"):
            with self.subTest(marker=marker):
                self.assertFalse(check_output("all", self.full.replace(marker, b""), 0)[0])

    def test_zero_exit_does_not_hide_errors_or_skips(self):
        for line in (b"ERROR", b"FAIL", b"Skipping, Test logic incompatible", b"Skipped",
                     b"rr_test: Roundrobin Failed", b"nerrors=2", b"Moved Errors\t0\t1"):
            with self.subTest(line=line):
                self.assertFalse(check_output("all", line + b"\r\n" + self.full, 0)[0])

    def test_condition_variable_counters(self):
        output = (b"user_main: condition variable test\r\ncond_test: Loops\t32\t32\r\n"
                  b"cond_test: Errors\t0\t0\r\nuser_main: Exiting\r\n")
        self.assertTrue(check_output("cond", output, 0)[0])
        self.assertFalse(check_output("cond", output.replace(b"32", b"0"), 0)[0])
        self.assertFalse(check_output("cond", output.replace(b"0\t0", b"1\t0"), 0)[0])
        self.assertFalse(check_output("cond", output.replace(b"Errors", b""), 0)[0])
