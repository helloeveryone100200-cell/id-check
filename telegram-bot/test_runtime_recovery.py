import os
import sys
import unittest
from unittest.mock import patch

os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN_FOR_RUNTIME_RECOVERY_TEST")
sys.path.insert(0, os.path.dirname(__file__))
import main as bot


class RuntimeRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.original_main = bot.main
        self.original_token = bot.TOKEN
        self.original_delays = bot._RESTART_DELAYS_SECONDS
        self.original_notify = bot._notify_admins_of_repeated_failure
        self.original_shutdown = bot._shutdown_requested
        self.original_started = bot._application_started
        self.original_started_at = bot._application_started_at
        self.original_active_application = bot._active_application
        bot.TOKEN = "123456:TEST_TOKEN_FOR_RUNTIME_RECOVERY_TEST"
        bot._RESTART_DELAYS_SECONDS = (0,)
        bot._notify_admins_of_repeated_failure = lambda _count: None

    def tearDown(self):
        bot.main = self.original_main
        bot.TOKEN = self.original_token
        bot._RESTART_DELAYS_SECONDS = self.original_delays
        bot._notify_admins_of_repeated_failure = self.original_notify
        bot._shutdown_requested = self.original_shutdown
        bot._application_started = self.original_started
        bot._application_started_at = self.original_started_at
        bot._active_application = self.original_active_application

    def test_unexpected_polling_failure_retries_then_honors_shutdown(self):
        calls = []

        def fake_main():
            calls.append(True)
            if len(calls) == 1:
                raise RuntimeError("simulated polling failure")
            bot._shutdown_requested = True
            return False

        bot.main = fake_main
        self.assertEqual(bot.run_with_recovery(), 0)
        self.assertEqual(len(calls), 2)

    def test_recovery_stops_after_five_consecutive_failures(self):
        calls = []

        def always_fail():
            calls.append(True)
            raise RuntimeError("simulated startup failure")

        bot.main = always_fail
        with self.assertRaisesRegex(RuntimeError, "simulated startup failure"):
            bot.run_with_recovery()
        self.assertEqual(len(calls), bot._MAX_CONSECUTIVE_FAILURES)

    def test_rapid_crashes_after_startup_still_reach_recovery_limit(self):
        calls = []

        def starts_then_fails():
            calls.append(True)
            bot._application_started = True
            bot._application_started_at = bot.time_module.monotonic()
            raise RuntimeError("simulated rapid post-start crash")

        bot.main = starts_then_fails
        with self.assertRaisesRegex(RuntimeError, "simulated rapid post-start crash"):
            bot.run_with_recovery()
        self.assertEqual(len(calls), bot._MAX_CONSECUTIVE_FAILURES)

    def test_shutdown_signal_is_logged_and_stops_active_application(self):
        class FakeApplication:
            def __init__(self):
                self.stop_calls = 0

            def stop_running(self):
                self.stop_calls += 1

        app = FakeApplication()
        bot._active_application = app
        bot._shutdown_requested = False
        try:
            bot._handle_shutdown_signal(bot.signal.SIGTERM, None)
            self.assertTrue(bot._shutdown_requested)
            self.assertEqual(app.stop_calls, 1)
        finally:
            bot._active_application = None


if __name__ == "__main__":
    unittest.main()
