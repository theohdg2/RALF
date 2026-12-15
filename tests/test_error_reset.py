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


    def test_normal_press_starts_once_until_button_is_released(self):
        with patch.dict(sys.modules):
            engine, _, _, _, engine_module = load_module([60])
            utils = sys.modules["utils"]
            for name in ("get_brightness", "get_height", "initialize_ultrasonic_sensor",
                         "initialized_leds_state", "waiting_leds_state"):
                setattr(utils, name, lambda: None)
            button_states = iter((True, True, True, False, True))
            utils.is_button_pressed = lambda _: next(button_states)
            sys.modules["settings"] = types.SimpleNamespace(
                start_button=object(), distance_sensor=None, brightness_sensor=None)
            sys.modules["intelligence"] = engine_module
            loop = runpy.run_path(str(BASE / "code.py"))["loop"]

        clock = FakeClock()
        starts = []

        def run_mission():
            starts.append(clock.t)
            return len(starts) == 1

        engine.run_intelligence = run_mission
        loop.__globals__["Intelligence"] = lambda *_: engine
        loop.__globals__["time"] = clock
        loop()

        self.assertEqual(starts, [0.0, 0.1])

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
        self.assertAlmostEqual(optical[11], 15)
        self.assertAlmostEqual(optical[12], -45)
        self.assertEqual(optical[15], "white")
        self.assertTrue(all(b[0] - a[0] >= 0.125
                            for a, b in zip(reported, reported[1:])))
        self.assertEqual(sensor.heights, list(range(60, sensor.heights[-1] - 1, -1)))
