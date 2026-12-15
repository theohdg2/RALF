"""Tests de la logique de mission avec des doublures de capteurs et d’actionneurs."""
import contextlib
import io
import importlib.util
import pathlib
import runpy
import sys
import types
import unittest
from unittest.mock import patch

BASE = pathlib.Path(__file__).resolve().parents[1]


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t

    def sleep(self, duration):
        self.t += duration


class FakeSensor:
    def __init__(self, distance=None):
        self.distance = distance

    def get_value(self):
        if self.distance is None:
            return 0
        return round(self.distance.brightness / 100 * 65535)


class FakeDistance:
    def __init__(self, series, brightness_fn=None):
        self.readings = iter(series)
        self.brightness_fn = brightness_fn or (lambda h: 60)
        self.brightness = 60
        self.heights = []

    def get_distance(self):
        h = next(self.readings, -1)
        self.heights.append(h)
        self.brightness = self.brightness_fn(h)
        return h


def load_module(readings, brightness_fn=None, *, overrides=None):
    settings = types.SimpleNamespace(
        START_PROPAGATION_HEIGHT=20, END_PROPAGATION_HEIGHT=10,
        STOP_PROPAGATION_HEIGHT=5, SECURITY_LEEWAY=1,
        MOTOR_POWER_BEFORE_RELEASE=37, MOTOR_POWER_DURING_RELEASE=61,
        MOTOR_POWER_AFTER_RELEASE=23,
        BRIGHTNESS_WHITE_MAX_PERCENT=15, MAX_INVALID_READINGS=8,
        DISTANCE_SAMPLES=3, MAX_HEIGHT_CHANGE_CM_PER_READING=2,
        MAX_MEDIAN_JUMP_CM=4, BRIGHTNESS_CONFIRM_SAMPLES=2,
        BRIGHTNESS_DETECTION_WINDOW=1, TRAPDOOR_OPEN_ANGLE=135, TRAPDOOR_CLOSED_ANGLE=90,
        SENSOR_READ_INTERVAL_S=0.05, MAX_RUN_TIME_S=100,
    )
    for key, val in (overrides or {}).items():
        setattr(settings, key, val)

    logger = []
    clock = FakeClock()
    height = FakeDistance(readings, brightness_fn)
    brightness = FakeSensor(height)
    fake_utils = types.ModuleType("utils")
    fake_utils.settings = settings
    fake_utils.DFRobot_URM09 = FakeDistance
    fake_utils.Sensor = FakeSensor
    fake_utils.AvailableMusics = types.SimpleNamespace(BIRTHDAY=["note"], INIT_ERROR=["error"])
    fake_utils.error_leds_state = lambda: logger.append(("error_leds", None))
    fake_utils.set_mission_leds = lambda *rgb: logger.append(("phase_leds", rgb))
    fake_utils.forward = lambda speed: logger.append(("motor", speed))
    fake_utils.stop = lambda: logger.append(("stop", 0))
    fake_utils.play_music = lambda tune: logger.append(("music", tune))
    fake_utils.set_trapdoor_position = lambda angle: (logger.append(("trap", angle)), True)[1]
    sys.modules["utils"] = fake_utils
    spec = importlib.util.spec_from_file_location("ralf_intelligence_testing", BASE / "intelligence.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.time = clock
    engine = module.Intelligence(height, brightness)
    return engine, logger, height, clock, module


class IntelligenceTests(unittest.TestCase):
    def test_idle_and_mission_use_direct_ldr_scaling(self):
        with patch.dict(sys.modules):
            engine, _, _, _, _ = load_module([60])
            sys.modules["settings"] = types.SimpleNamespace(
                AvailableMusics=object, DFRobot_URM09=FakeDistance,
                brightness_sensor=engine.brightness_sensor, motor=object(),
                trapdoor=object(), wumons_leds=object(), wumons_music_player=object(),
            )
            sys.modules["wumons"] = types.SimpleNamespace(Sensor=FakeSensor, i2c=None)
            get_brightness = runpy.run_path(str(BASE / "utils.py"))["get_brightness"]

        for value in (0, 100, 3000, 48000, 65535):
            with self.subTest(value=value):
                engine.brightness_sensor.get_value = lambda: value
                expected = value * 100 / 65535
                self.assertEqual(get_brightness(), expected)
                self.assertEqual(engine._read_brightness(), expected)

    def test_starts_in_approach_before_reading_height(self):
        engine, log, sensor, _, module = load_module(range(60, -1, -1))
        forward = module.forward
        first_motor_readings = []

        def observe_forward(power):
            if not first_motor_readings:
                first_motor_readings.append(sensor.heights[:])
            forward(power)

        module.forward = observe_forward
        self.assertTrue(engine.run_intelligence())
        self.assertEqual(first_motor_readings, [[]])
        self.assertEqual([power for action, power in log if action == "motor"], [37, 61, 23])

    def test_cable_offset_applies_to_mission_readings(self):
        overrides = {"START_PROPAGATION_HEIGHT": 180, "END_PROPAGATION_HEIGHT": 100,
                     "STOP_PROPAGATION_HEIGHT": 30, "SENSOR_BELOW_CABLE_CM": 16}
        engine, _, _, _, _ = load_module([164] * 30, overrides=overrides)
        self.assertEqual(engine.height_on_cable(164), 180)
        self.assertIsNone(engine.height_on_cable(-1))

        engine, _, _, _, _ = load_module(range(174, -1, -1), overrides=overrides)
        reports = []
        self.assertTrue(engine.run_intelligence(sample_reporter=lambda *details: reports.append(details)))
        self.assertEqual(reports[0][:4], (1, 188, 189, 179))

    def test_invalid_height_still_stops_the_motor(self):
        engine, log, _, _, _ = load_module([-1] * 8)
        self.assertFalse(engine.run_intelligence())
        self.assertEqual([power for action, power in log if action == "motor"], [37])
        self.assertIn(("error_leds", None), log)
        self.assertIn(("stop", 0), log)

    def test_three_steps_distance_fallback(self):
        engine, log, height, _, _ = load_module(range(60, -1, -1))
        self.assertTrue(engine.run_intelligence())
        self.assertEqual([v for k, v in log if k == "motor"], [37, 61, 23])
        self.assertEqual([v for k, v in log if k == "trap"], [135, 90, 90])
        self.assertEqual(
            [entry for entry in log if entry[0] in ("phase_leds", "trap")],
            [
                ("phase_leds", (255, 255, 0)),
                ("trap", 135),
                ("phase_leds", (180, 0, 255)),
                ("trap", 90),
                ("phase_leds", (255, 255, 255)),
                ("trap", 90),
            ],
        )
        self.assertGreaterEqual(len([1 for k, _ in log if k == "stop"]), 2)
        self.assertTrue(any(v <= 5 for v in height.heights if isinstance(v, int)))
        self.assertLess(height.heights[-1], 10)

    def test_white_only_and_dual_validation_at_all_markers(self):
        for marker_brightness in (400 * 100 / 4095, 2350 * 100 / 4095):
            with self.subTest(marker_brightness=marker_brightness):
                steps = [round(60 - i * 0.1, 1) for i in range(580)]

                def brightness(height):
                    if any(target - 1.2 <= height <= target + 0.1 for target in (20, 10, 5)):
                        return marker_brightness
                    return 60

                engine, _, _, _, _ = load_module(steps, brightness_fn=brightness)
                transitions = []
                self.assertTrue(engine.run_intelligence(
                    transition_reporter=lambda *details: transitions.append(details)))
                self.assertEqual([event[0] for event in transitions], [1, 2, 3])
                is_white = marker_brightness <= 15
                self.assertEqual([event[1] for event in transitions], [
                    "ultrasons et luminosite" if is_white
                    else "secours ultrasons : validation optique absente"
                ] * 3)
                self.assertTrue(all(event[2] <= 0 for event in transitions))
                if is_white:
                    self.assertTrue(all(event[3] >= 0 for event in transitions))

    def test_optical_confirmation_alone_waits_for_ultrasonic_threshold(self):
        steps = [round(60 - i * 0.1, 1) for i in range(580)]

        def brightness(height):
            if 19.8 <= height <= 20.4:
                return 8
            return 60

        engine, _, _, _, _ = load_module(steps, brightness_fn=brightness)
        transitions = []
        self.assertTrue(engine.run_intelligence(
            transition_reporter=lambda *details: transitions.append(details)))
        self.assertEqual(transitions[0][1], "secours ultrasons : validation optique absente")
        self.assertLess(transitions[0][2], 0)

    def test_single_white_reading_does_not_confirm_a_marker(self):
        engine, _, _, _, _ = load_module(
            [23, 22, 21, 20, 19, 19, 18, 17] + list(range(16, 0, -1)))
        signals = iter([60] * 5 + [8] + [60] * 20)
        engine._read_brightness = lambda: next(signals)
        transitions = []
        self.assertTrue(engine.run_intelligence(
            transition_reporter=lambda *details: transitions.append(details)))
        self.assertEqual(transitions[0][1], "secours ultrasons : validation optique absente")

    def test_incoherent_jump_does_not_reuse_white_at_next_marker(self):
        engine, log, _, _, _ = load_module(
            [23, 22, 21, 20, 19, 19, 19] + [10] * 30,
            brightness_fn=lambda height: 8 if height <= 19 else 60)
        transitions = []
        self.assertFalse(engine.run_intelligence(
            transition_reporter=lambda *details: transitions.append(details)))
        self.assertEqual([event[:2] for event in transitions], [(1, "ultrasons et luminosite")])
        self.assertIn(("error_leds", None), log)

    def test_persistent_white_signal_requires_a_stable_dark_return(self):
        steps = [round(60 - i * 0.1, 1) for i in range(580)]
        for dark_return, expected in ((None, False), ((17, 18), True), ((17, 17), False)):
            with self.subTest(dark_return=dark_return):
                def brightness(height):
                    if dark_return and dark_return[0] <= height <= dark_return[1]:
                        return 25
                    return 8 if height <= 20 else 60

                engine, _, _, _, _ = load_module(steps, brightness_fn=brightness)
                transitions = []
                self.assertTrue(engine.run_intelligence(
                    transition_reporter=lambda *details: transitions.append(details)))
                self.assertEqual([event[1] for event in transitions], [
                    "ultrasons et luminosite",
                    ("ultrasons et luminosite" if expected
                     else "secours ultrasons : validation optique absente"),
                    "secours ultrasons : validation optique absente",
                ])

    def test_dual_validation_rejects_non_overlapping_threshold_and_window(self):
        with self.assertRaisesRegex(ValueError, "SECURITY_LEEWAY"):
            load_module([60], overrides={"SECURITY_LEEWAY": 2})

    def test_overlapping_stop_window_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "STOP_BRIGHTNESS_DETECTION_WINDOW"):
            load_module([60], overrides={"STOP_BRIGHTNESS_DETECTION_WINDOW": 4})

    def test_invalid_sensor_samples_force_emergency(self):
        readings = [60, 59, 58] + [-1] * 10
        engine, log, _, _, _ = load_module(readings)
        self.assertFalse(engine.run_intelligence())
        self.assertNotIn(("trap", 135), log)
        self.assertIn(("error_leds", None), log)
        self.assertEqual(log[-1], ("trap", 90))

    def test_configuration_error_identifies_value_and_rule(self):
        for overrides, expected in (
            ({"SENSOR_READ_INTERVAL_S": 0}, "SENSOR_READ_INTERVAL_S = 0, nombre attendu"),
            ({"STOP_PROPAGATION_HEIGHT": "cinq"}, "STOP_PROPAGATION_HEIGHT = 'cinq'"),
            ({"BRIGHTNESS_DETECTION_WINDOW": 3}, "END_PROPAGATION_HEIGHT (10) - STOP_PROPAGATION_HEIGHT (5)"),
            ({"MAX_MEDIAN_JUMP_CM": 1}, "MAX_MEDIAN_JUMP_CM = 1"),
            ({"BRIGHTNESS_WHITE_MAX_PERCENT": 96}, "BRIGHTNESS_WHITE_MAX_PERCENT = 96"),
        ):
            with self.subTest(overrides=overrides), self.assertRaises(ValueError) as error:
                load_module([60], overrides=overrides)
            self.assertIn(expected, str(error.exception))

    def test_invalid_power_refused_before_motor(self):
        for value in [-1, 0, 101, True, "50"]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    load_module([60] * 20, overrides={"MOTOR_POWER_AFTER_RELEASE": value})

    def test_open_angle_boundaries_accepted(self):
        for angle in (90, 180):
            with self.subTest(angle=angle):
                engine, _, _, _, _ = load_module([60], overrides={"TRAPDOOR_OPEN_ANGLE": angle})
                self.assertEqual(engine.trapdoor_open_angle, angle)

    def test_invalid_open_angles_refused_before_motor(self):
        for angle in (0, 89, 181, float("nan"), True, "135"):
            with self.subTest(angle=angle), self.assertRaises(ValueError):
                load_module([60], overrides={"TRAPDOOR_OPEN_ANGLE": angle})

    def test_bad_height_order_refused(self):
        with self.assertRaises(ValueError):
            load_module([60] * 20, overrides={"STOP_PROPAGATION_HEIGHT": 12})

    def test_timeout_stops_motor(self):
        engine, log, _, _, _ = load_module([60]*150, overrides={"MAX_RUN_TIME_S": 0.5})
        self.assertFalse(engine.run_intelligence())
        self.assertEqual(log[-1], ("trap", 90))
        self.assertIn(("error_leds", None), log)


if __name__ == "__main__":
    unittest.main(verbosity=2)
