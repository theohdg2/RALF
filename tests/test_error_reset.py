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

        self.assertEqual(len(starts), 2)
        self.assertAlmostEqual(starts[0], 3)
        self.assertAlmostEqual(starts[1], 6.1)

    def test_physical_press_starts_real_optical_controller_without_ultrasound(self):
        class EndOfTest(Exception):
            pass

        with patch.dict(sys.modules):
            engine, log, _, clock, engine_module = load_module(
                [61] * 5 + ([8] * 210 + [61] * 5) * 2)
            utils = sys.modules["utils"]
            for name in ("get_brightness", "initialized_leds_state", "waiting_leds_state"):
                setattr(utils, name, lambda: None)
            button = object()

            def pressed(_):
                if clock.t > 5.7:
                    raise EndOfTest
                return 0.02 <= clock.t < 0.08

            utils.is_button_pressed = pressed
            sys.modules["settings"] = types.SimpleNamespace(
                start_button=button, brightness_sensor=engine.brightness_sensor,
                DEVELOPMENT_MODE_HOLD_S=2)
            sys.modules["intelligence"] = engine_module
            loop = runpy.run_path(str(BASE / "code.py"))["loop"]

        beep_finished_at = []
        motor_started_at = []
        forward = engine_module.forward

        def play_beep(tune):
            self.assertEqual(tune, ["beep"])
            clock.sleep(0.125)
            beep_finished_at.append(clock.t)

        def record_forward(power):
            motor_started_at.append(clock.t)
            forward(power)

        engine_module.forward = record_forward
        loop.__globals__["play_music"] = play_beep
        loop.__globals__["Intelligence"] = lambda *_: engine
        loop.__globals__["time"] = clock
        with self.assertRaises(EndOfTest):
            loop()
        self.assertEqual([value for kind, value in log if kind == "motor"], [70, 70, 70])
        self.assertIn(("trap", 127.5), log)
        self.assertEqual(len(beep_finished_at), 1)
        self.assertAlmostEqual(motor_started_at[0] - beep_finished_at[0], 3)
