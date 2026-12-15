import importlib.util
import sys
import tomllib
import types
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]


class FakeClock:
    def __init__(self):
        self.t = 0

    def monotonic(self):
        return self.t

    def sleep(self, duration):
        self.t += duration


def load_module(readings, *, overrides=None):
    config = tomllib.loads((BASE / "settings.toml").read_text(encoding="utf-8"))
    config.update(overrides or {})
    log = []
    clock = FakeClock()
    readings = iter(readings)
    sensor = types.SimpleNamespace(get_value=lambda: next(readings, 8) * 65535 / 100)
    utils = types.ModuleType("utils")
    sys.modules["settings"] = types.SimpleNamespace(**config, brightness_sensor=sensor)
    utils.AvailableMusics = types.SimpleNamespace(BIRTHDAY=["birthday"], MISSION_START_BEEP=["beep"])
    utils.brightness_percent = lambda value: value * 100 / 65535
    utils.forward = lambda pwm: log.append(("motor", pwm))
    utils.stop = lambda: log.append(("stop", 0))
    utils.set_trapdoor_position = lambda angle, **_: (log.append(("trap", angle)), True)[1]
    utils.play_music = lambda tune: log.append(("music", tune))
    utils.error_leds_state = lambda: log.append(("error_leds", None))
    utils.set_mission_leds = lambda *_: None
    sys.modules["utils"] = utils
    spec = importlib.util.spec_from_file_location("ralf_test_engine", BASE / "intelligence.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.time = clock
    return module.Intelligence(sensor), log, sensor, clock, module


class IntelligenceTests(unittest.TestCase):
    def make_engine(self, readings, **overrides):
        with patch.dict(sys.modules):
            return load_module(readings, overrides=overrides)

    def test_only_three_dark_bands_trigger_in_order(self):
        readings = [8, 28] * 5 + [61] * 4 + [8] + [61] * 220 + [8] * 5
        readings += [61] * 220 + [8] * 5 + [61] * 5
        engine, log, _, clock, module = self.make_engine(readings)
        trap_times = []
        stop_times = []
        position_trap = module.set_trapdoor_position
        stop_motor = module.stop

        def move_trap(angle):
            trap_times.append(clock.t)
            return position_trap(angle)

        def stop():
            stop_times.append(clock.t)
            stop_motor()

        with patch.object(module, "set_trapdoor_position", move_trap), patch.object(module, "stop", stop):
            self.assertTrue(engine.run_intelligence())
        opened_at, closed_at, _ = trap_times
        self.assertGreaterEqual(opened_at, 0.095)
        self.assertGreaterEqual(closed_at - opened_at, 1)
        self.assertGreaterEqual(stop_times[0] - closed_at, 1)
        self.assertEqual([value for kind, value in log if kind == "motor"], [70, 70, 70])
        self.assertEqual([value for kind, value in log if kind == "trap"], [127.5, 90, 90])

    def test_premature_band_that_passes_does_not_trigger_later(self):
        readings = [61] * 5 + [8] * 5 + [61] * 5 + [8] * 250
        readings += [61] * 5 + [8] * 205 + [61] * 5
        engine, _, _, clock, module = self.make_engine(readings)
        trap_times = []
        position_trap = module.set_trapdoor_position

        def move_trap(angle):
            trap_times.append(clock.t)
            return position_trap(angle)

        with patch.object(module, "set_trapdoor_position", move_trap):
            self.assertTrue(engine.run_intelligence())
        self.assertGreaterEqual(trap_times[1], 1.3)

    def test_mission_can_finish_after_300_seconds(self):
        readings = [8] * 301 + [61] * 5 + ([8] * 5 + [61] * 5) * 2
        engine, log, _, clock, _ = self.make_engine(readings, SENSOR_READ_INTERVAL_S=1)
        self.assertTrue(engine.run_intelligence())
        self.assertGreater(clock.t, 300)
        self.assertEqual(log[-2:], [("stop", 0), ("trap", 90)])

    def test_failed_opening_stops_the_motor_and_attempts_to_close(self):
        engine, log, _, _, module = self.make_engine([61] * 5)
        position_trap = module.set_trapdoor_position

        def move_trap(angle):
            if angle == engine.trapdoor_open_angle:
                return False
            return position_trap(angle)

        with patch.object(module, "set_trapdoor_position", move_trap):
            self.assertFalse(engine.run_intelligence())
        self.assertIn(("error_leds", None), log)
        self.assertEqual([value for kind, value in log if kind == "motor"], [70])
        self.assertEqual(log[-2:], [("stop", 0), ("trap", 90)])

    def test_invalid_configuration_is_rejected(self):
        for key, value in (("TRAPDOOR_OPEN_ANGLE", 181), ("MIN_PHASE_INTERVAL_S", -1),
                           ("MOTOR_POWER_DURING_RELEASE", 0), ("BRIGHTNESS_CONFIRM_SAMPLES", 0)):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                self.make_engine([], **{key: value})
