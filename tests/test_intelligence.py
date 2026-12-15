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
    utils.settings = types.SimpleNamespace(**config, brightness_sensor=sensor)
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
        engine, log, _, clock, _ = self.make_engine(readings)
        transitions = []
        self.assertTrue(engine.run_intelligence(
            transition_reporter=lambda marker, source, margin: transitions.append((marker, clock.t))))
        self.assertEqual([marker for marker, _ in transitions], [1, 2, 3])
        self.assertGreaterEqual(transitions[0][1], 0.095)
        for previous, current in zip(transitions, transitions[1:]):
            self.assertGreaterEqual(current[1] - previous[1], 1)
        self.assertEqual([value for kind, value in log if kind == "motor"], [70, 70, 70])
        self.assertEqual([value for kind, value in log if kind == "trap"], [127.5, 90, 90])

    def test_premature_band_that_passes_does_not_trigger_later(self):
        readings = [61] * 5 + [8] * 5 + [61] * 5 + [8] * 250
        engine, log, _, _, _ = self.make_engine(readings, MAX_RUN_TIME_S=1.2)
        transitions = []
        self.assertFalse(engine.run_intelligence(transition_reporter=lambda marker, *_: transitions.append(marker)))
        self.assertEqual(transitions, [1])
        self.assertIn(("error_leds", None), log)
        self.assertEqual(log[-1], ("trap", 90))

    def test_stop_interrupts_the_phase_delay(self):
        engine, log, _, clock, _ = self.make_engine([61] * 100)
        self.assertFalse(engine.run_intelligence(should_stop=lambda: clock.t >= 0.1))
        self.assertLess(clock.t, 1)
        self.assertEqual(log[-2:], [("stop", 0), ("trap", 90)])

    def test_invalid_configuration_is_rejected(self):
        for key, value in (("TRAPDOOR_OPEN_ANGLE", 181), ("MIN_PHASE_INTERVAL_S", -1),
                           ("MOTOR_POWER_DURING_RELEASE", 0), ("BRIGHTNESS_CONFIRM_SAMPLES", 0)):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                self.make_engine([], **{key: value})
