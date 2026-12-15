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
            BT_CONNECTED=["connected"], BT_DISCONNECTED=["disconnected"], MISSION_START_BEEP=["beep"])
        scope["play_music"] = lambda tune: calls.append(("music", tune))
        scope["Intelligence"] = lambda *_: engine
        scope["show_ready_state"] = lambda mode: calls.append(("ready", mode))
        scope["handle_start_action"] = lambda _, mode, _uart: calls.append(("mission", mode)) or True
        scope["is_button_pressed"] = lambda _: next(button_states)
        button_states = iter((True, True, True, False, True, False, True, False,
                              True, True, False, True, False))
        scope["is_long_start_press"] = lambda *_: next(gestures)

        with self.assertRaises(StopIteration):
            loop()
        self.assertEqual(calls, [
            ("ready", False), ("ready", True), ("music", ["connected"]),
            ("music", ["beep"]), ("mission", True), ("ready", True),
            ("music", ["beep"]), ("mission", True), ("ready", True),
            ("ready", False), ("music", ["disconnected"]),
            ("music", ["beep"]), ("mission", False), ("ready", False),
        ])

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
