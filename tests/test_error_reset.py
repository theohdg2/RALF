"""Tests du réarmement et du journal série."""
import contextlib
import io
import runpy
import sys
import types
import unittest
from unittest.mock import patch

from test_intelligence import BASE, FakeClock, load_module


class ErrorResetTests(unittest.TestCase):
    def test_reset_triggers_during_a_fresh_continuous_hold(self):
        with patch.dict(sys.modules):
            _, _, _, _, engine_module = load_module([60])
            utils = sys.modules["utils"]
            for name in ("get_brightness", "get_height", "initialize_ultrasonic_sensor",
                         "initialized_leds_state", "waiting_leds_state"):
                setattr(utils, name, lambda: None)
            clock = FakeClock()

            def button_pressed(_):
                self.assertLess(clock.t, 8)
                return any(start <= clock.t < end for start, end in
                           ((0, 2.2), (2.5, 3.5), (3.7, 4.9), (5, 7.3)))

            utils.is_button_pressed = button_pressed
            sys.modules["settings"] = types.SimpleNamespace(start_button=object(),
                                                            ERROR_RESET_HOLD_S=2)
            sys.modules["intelligence"] = engine_module
            reset = runpy.run_path(str(BASE / "code.py"))["wait_for_error_reset"]
        reset.__globals__["time"] = clock
        reset()
        self.assertGreaterEqual(clock.t, 7)
        self.assertLess(clock.t, 7.08)
        self.assertTrue(button_pressed(object()))

    def test_incoherent_jump_prints_variation_and_samples(self):
        with patch.dict(sys.modules):
            engine, log, _, _, _ = load_module(
                [60, 60, 60, 50, 50], overrides={"MAX_INVALID_READINGS": 1})
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertFalse(engine.run_intelligence())
        self.assertIn("-16.67 %", output.getvalue())
        self.assertIn("60 -> 50 cm", output.getvalue())
        self.assertIn("[(60, 60.0), (50, 60.0), (50, 60.0)]", output.getvalue())
        self.assertIn(("error_leds", None), log)


    def test_development_mode_persists_across_missions_and_toggles_back(self):
        with patch.dict(sys.modules):
            engine, _, _, _, engine_module = load_module([60])
            utils = sys.modules["utils"]
            for name in ("get_brightness", "get_height", "initialize_ultrasonic_sensor",
                         "initialized_leds_state", "waiting_leds_state"):
                setattr(utils, name, lambda: None)
            utils.is_button_pressed = lambda _: True
            sys.modules["settings"] = types.SimpleNamespace(start_button=object(),
                                                            distance_sensor=None,
                                                            brightness_sensor=None,
                                                            DEVELOPMENT_MODE_HOLD_S=2)
            sys.modules["intelligence"] = engine_module
            loop = runpy.run_path(str(BASE / "code.py"))["loop"]

        clock = FakeClock()
        scope = loop.__globals__
        scope["time"] = clock
        scope["is_button_pressed"] = lambda _: clock.t < 4
        self.assertTrue(scope["is_long_start_press"](2))
        self.assertGreaterEqual(clock.t, 2)
        self.assertLess(clock.t, 2.03)
        self.assertTrue(scope["is_button_pressed"](object()))

        clock.t = 3.8
        self.assertFalse(scope["is_long_start_press"](2))

        calls = []
        gestures = iter((True, False, False, True, False))
        scope = loop.__globals__
        scope["AvailableMusics"] = types.SimpleNamespace(
            BT_CONNECTED=["connected"], BT_DISCONNECTED=["disconnected"])
        scope["play_music"] = lambda tune: calls.append(("music", tune))
        scope["Intelligence"] = lambda *_: engine
        scope["show_ready_state"] = lambda mode: calls.append(("ready", mode))
        scope["handle_start_action"] = lambda _, mode: calls.append(("mission", mode)) or True
        scope["is_button_pressed"] = lambda _: next(button_states)
        button_states = iter((True, True, True, False, True, False, True, False,
                              True, True, False, True, False))
        scope["is_long_start_press"] = lambda _: next(gestures)

        with self.assertRaises(StopIteration):
            loop()
        self.assertEqual(calls, [
            ("ready", False), ("ready", True), ("music", ["connected"]),
            ("mission", True), ("ready", True),
            ("mission", True), ("ready", True),
            ("ready", False), ("music", ["disconnected"]),
            ("mission", False), ("ready", False),
        ])

    def test_in_mission_reporting_reuses_sensor_readings(self):
        with patch.dict(sys.modules):
            engine, _, sensor, clock, _ = load_module(range(60, -1, -1))
        reported = []
        self.assertTrue(engine.run_intelligence(
            sample_reporter=lambda *details: reported.append((clock.t, details))))
        self.assertGreater(len(reported), 1)
        self.assertEqual(reported[0][1][:4], (1, 58, 59, 19))
        self.assertEqual(reported[0][1][7], 60)
        optical = next(details for _, details in reported if details[11] is not None)
        self.assertAlmostEqual(optical[11], 42)
        self.assertAlmostEqual(optical[12], -18)
        self.assertTrue(all(b[0] - a[0] >= 0.125
                            for a, b in zip(reported, reported[1:])))
        self.assertEqual(sensor.heights, list(range(60, sensor.heights[-1] - 1, -1)))
