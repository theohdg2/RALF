"""Tests sur PC par simulation des lectures et actionneurs (aucun matériel requis)."""
import contextlib
import io
import importlib.util
import pathlib
import sys
import types
import unittest

BASE = pathlib.Path(__file__).resolve().parents[1]


def adc_from_brightness(percent):
    return round(percent * 65535 / 100)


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
        return adc_from_brightness(self.distance.brightness)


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


def load_module(readings, brightness_fn=None, *, mode="CONTRAST_OR_DISTANCE", overrides=None):
    settings = types.SimpleNamespace(
        START_PROPAGATION_HEIGHT=20, END_PROPAGATION_HEIGHT=10,
        STOP_PROPAGATION_HEIGHT=5, SECURITY_LEEWAY=1,
        MOTOR_POWER_BEFORE_RELEASE=37, MOTOR_POWER_DURING_RELEASE=61,
        MOTOR_POWER_AFTER_RELEASE=23,
        TAPE_ORDER="contrast", BRIGHTNESS_DROP_DETECTION=30, STOP_BRIGHTNESS_CHANGE_PERCENT=20,
        STOP_DETECTION_MODE=mode, MAX_INVALID_READINGS=8,
        DISTANCE_SAMPLES=3, MAX_HEIGHT_CHANGE_CM_PER_READING=2,
        MAX_MEDIAN_JUMP_CM=4, BRIGHTNESS_SAMPLES=20,
        BRIGHTNESS_CONFIRM_SAMPLES=2, MIN_BRIGHTNESS_SAMPLES=5,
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
    def test_distance_comparison_keeps_observing_after_the_first_action(self):
        readings = [round(30 - index * 0.1, 1) for index in range(270)]

        def brightness(height):
            if 19.7 <= height <= 20.5:
                return 90
            if 19.1 <= height <= 19.3:
                return 20
            return 60

        engine, log, _, _, _ = load_module(readings, brightness_fn=brightness, overrides={
            "TAPE_ORDER": "black_white", "SECURITY_LEEWAY": 0.5,
            "START_TRIGGER_MODE": "light", "END_TRIGGER_MODE": "dual",
        })
        reports = []
        transitions = []
        self.assertTrue(engine.run_intelligence(
            comparison_driver="distance", comparison_reporter=reports.append,
            transition_reporter=lambda *details: transitions.append(details)))
        first, second, _ = reports[0]["markers"]
        self.assertGreater(first["observed_ms"], first["action_ms"])
        self.assertEqual(first["observed_ms"], first["dual_ms"])
        self.assertFalse(first["dual_at_action"])
        self.assertIsNone(second["observed_ms"])
        self.assertEqual([entry[1] for entry in transitions], ["ultrasons uniquement"] * 3)
        self.assertEqual([power for action, power in log if action == "motor"], [37, 61, 23])
        self.assertEqual(engine.start_trigger_mode, "light")
        self.assertEqual(engine.end_trigger_mode, "dual")

    def test_light_comparison_finishes_even_if_passive_distance_fails(self):
        engine, log, _, _, _ = load_module(
            [-1] * 100, overrides={"TAPE_ORDER": "black_white", "MAX_RUN_TIME_S": 4})
        light = iter(([60] * 8 + [90] * 3 + [20] * 3) * 3)
        engine.brightness_sensor.get_value = lambda: adc_from_brightness(next(light, 60))
        reports = []
        samples = []
        self.assertTrue(engine.run_intelligence(
            comparison_driver="light", comparison_reporter=reports.append,
            sample_reporter=lambda *row: samples.append(row)))
        self.assertTrue(samples)
        self.assertTrue(all(marker["observed_ms"] is None for marker in reports[0]["markers"]))
        self.assertTrue(all(marker["action_ms"] is not None for marker in reports[0]["markers"]))
        self.assertNotIn(("error_leds", None), log)

    def test_comparison_distinguishes_early_detection_from_dual_at_action(self):
        readings = [round(30 - index * 0.1, 1) for index in range(270)]

        def brightness(height):
            if 20.0 <= height <= 20.6:
                return 90
            if 19.1 <= height <= 19.8:
                return 20
            return 60

        engine, _, _, _, _ = load_module(readings, brightness_fn=brightness, overrides={
            "TAPE_ORDER": "black_white", "SECURITY_LEEWAY": 0.5,
        })
        reports = []
        self.assertTrue(engine.run_intelligence(
            comparison_driver="distance", comparison_reporter=reports.append))
        first = reports[0]["markers"][0]
        self.assertLess(first["observed_ms"], first["action_ms"])
        self.assertEqual(first["dual_ms"], first["action_ms"])
        self.assertTrue(first["dual_at_action"])

    def test_start_height_check_can_be_disabled_without_disabling_sensor_safety(self):
        engine, log, sensor, _, _ = load_module(
            [-1] * 8, overrides={"START_HEIGHT_CHECK": 0, "ARMING_END_OFFSET_CM": 5})
        starts = []

        def report_start(phase):
            starts.append(phase)
            self.assertEqual(sensor.heights, [])

        self.assertFalse(engine.run_intelligence(start_reporter=report_start))
        self.assertEqual(starts, ["before_release"])
        self.assertEqual([power for action, power in log if action == "motor"], [37])
        self.assertIn(("error_leds", None), log)
        self.assertIn(("stop", 0), log)

    def test_zero_arming_offset_starts_approach_immediately_after_validation(self):
        engine, log, _, _, _ = load_module(
            range(60, -1, -1), overrides={"MOTOR_POWER_ARMING": 19, "ARMING_END_OFFSET_CM": 0})
        starts = []
        self.assertTrue(engine.run_intelligence(start_reporter=starts.append))
        self.assertEqual(starts, ["before_release"])
        self.assertEqual([power for action, power in log if action == "motor"], [37, 61, 23])

    def test_arming_power_precedes_approach_after_height_validation(self):
        engine, log, _, _, _ = load_module(
            range(60, -1, -1), overrides={"MOTOR_POWER_ARMING": 19, "ARMING_END_OFFSET_CM": 5})
        starts, transitions = [], []
        self.assertTrue(engine.run_intelligence(
            start_reporter=starts.append,
            transition_reporter=lambda *details: transitions.append(details)))
        self.assertEqual(starts, ["arming"])
        self.assertEqual(transitions[0][:3], (0, "hauteur de fin d'armement", 0))
        self.assertEqual([power for action, power in log if action == "motor"], [19, 37, 61, 23])

    def test_cable_offset_applies_to_start_and_reported_thresholds(self):
        overrides = {"START_PROPAGATION_HEIGHT": 180, "END_PROPAGATION_HEIGHT": 100,
                     "STOP_PROPAGATION_HEIGHT": 30, "SENSOR_BELOW_CABLE_CM": 16}
        engine, log, _, _, _ = load_module([164] * 30, overrides=overrides)
        self.assertEqual(engine.height_on_cable(164), 180)
        self.assertIsNone(engine.height_on_cable(-1))
        refusals = []
        self.assertIsNone(engine.run_intelligence(
            start_refusal_reporter=lambda minimum, last: refusals.append((minimum, last))))
        self.assertEqual(refusals, [(180 + engine.brightness_detection_window, 180)])
        self.assertFalse(any(action == "motor" for action, _ in log))

        engine, _, _, _, _ = load_module(range(174, -1, -1), overrides=overrides)
        reports = []
        self.assertTrue(engine.run_intelligence(sample_reporter=lambda *details: reports.append(details)))
        self.assertEqual(reports[0][:4], (1, 187, 188, 179))
        changed = dict(engine.mission_settings(), sensor_below_cable_cm=14)
        self.assertIsNone(engine.update_mission_settings(changed))
        self.assertEqual(engine.height_on_cable(164), 178)
        self.assertEqual(engine.start_propagation_height, 180)

    def test_start_stays_disarmed_below_first_marker_despite_spikes(self):
        for readings in ([157] * 25, [157, 190, 190, -1] * 7):
            with self.subTest(readings=readings[:4]):
                engine, log, _, _, _ = load_module(
                    readings, overrides={"START_PROPAGATION_HEIGHT": 180})
                self.assertIsNone(engine.run_intelligence())
                self.assertFalse(any(action == "motor" for action, _ in log))
                self.assertNotIn(("error_leds", None), log)

    def test_start_waits_for_three_coherent_above_marker_readings(self):
        readings = [157, 193, 157, 192, 191, 190]
        engine, _, sensor, _, module = load_module(
            readings, overrides={"START_PROPAGATION_HEIGHT": 180})
        starts = []

        def forward(_):
            starts.append(sensor.heights[:])
            raise RuntimeError("End of test after validated start")

        module.forward = forward
        self.assertFalse(engine.run_intelligence())
        self.assertEqual(starts, [readings])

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

    def test_white_then_black_triggers_each_action_before_distance_fallback(self):
        steps = [round(60 - i * 0.1, 1) for i in range(580)]

        def brightness(h):
            for target in (20, 10, 5):
                if target + 0.4 <= h <= target + 0.8:
                    return 20
                if target <= h < target + 0.4:
                    return 90
            return 60

        engine, _, height, _, _ = load_module(steps, brightness_fn=brightness,
                                           overrides={"TAPE_ORDER": "white_black"})
        transitions = []
        for action in ("start", "end", "stop"):
            setattr(engine, "_run_" + action + "_actions",
                    lambda: transitions.append(height.heights[-1]))
        self.assertTrue(engine.run_intelligence())
        self.assertEqual(transitions, [20.2, 10.2, 5.2])

    def test_isolated_or_reversed_contrast_reaches_distance_fallback(self):
        steps = [round(60 - i * 0.1, 1) for i in range(580)]
        for first, second in ((60, 90), (20, 60), (90, 20)):
            with self.subTest(first=first, second=second):
                def brightness(h):
                    if 5.5 <= h <= 5.8:
                        return first
                    if 5.1 <= h < 5.5:
                        return second
                    return 60

                engine, _, height, _, _ = load_module(steps, brightness_fn=brightness,
                                                   overrides={"TAPE_ORDER": "white_black"})
                self.assertTrue(engine.run_intelligence())
                self.assertLessEqual(height.heights[-1], 5)

    def test_ldr_conversion_at_adc_limits_and_tape_readings(self):
        engine, _, _, _, _ = load_module([])
        for raw, expected in ((0, 0), (65535, 100), (1600, 2.44), (48000, 73.24)):
            with self.subTest(raw=raw):
                engine.brightness_sensor.get_value = lambda: raw
                self.assertAlmostEqual(engine._read_brightness(), expected, places=2)

    def test_tape_sequence_accepts_either_configured_order_at_all_markers(self):
        for order, colors in (("white_black", (20, 90)), ("black_white", (90, 20))):
            with self.subTest(order=order):
                for configured, expected in ((order, True), (
                        "black_white" if order == "white_black" else "white_black", False)):
                    engine, _, height, _, _ = load_module(
                        [-1],
                        overrides={"TAPE_ORDER": configured, "START_TRIGGER_MODE": "light",
                                   "END_TRIGGER_MODE": "light", "STOP_TRIGGER_MODE": "light",
                                   "MAX_RUN_TIME_S": 4})
                    light = iter(([60] * 8 + [colors[0]] * 3 + [colors[1]] * 3) * 3)
                    engine.brightness_sensor.get_value = lambda: adc_from_brightness(next(light, 60))
                    transitions = []
                    samples = []
                    self.assertEqual(engine.run_intelligence(
                        sample_reporter=lambda *details: samples.append(details),
                        transition_reporter=lambda *details: transitions.append(details)), expected)
                    self.assertEqual([details[1] for details in transitions],
                                     ["luminosite uniquement"] * (3 if expected else 0))
                    self.assertTrue(all(details[2] is None for details in transitions))
                    self.assertTrue(samples)
                    self.assertTrue(all(details[1:7] == (None,) * 6 for details in samples))
                    self.assertEqual(height.heights, [])

    def test_black_tape_on_low_signal_steel_confirms_on_return_to_steel(self):
        engine, _, _, _, _ = load_module([-1], overrides={
            "TAPE_ORDER": "black_white", "START_TRIGGER_MODE": "light",
            "END_TRIGGER_MODE": "light", "STOP_TRIGGER_MODE": "light", "MAX_RUN_TIME_S": 4,
        })
        # 48 000 sur 65 535 correspond environ à 3 000 sur 4 095.
        readings = iter(([6554] * 8 + [48000] * 3 + [6554] * 3) * 3)
        engine.brightness_sensor.get_value = lambda: next(readings, 6554)
        transitions = []
        self.assertTrue(engine.run_intelligence(
            transition_reporter=lambda marker, *_: transitions.append(marker)))
        self.assertEqual(transitions, [1, 2, 3])

    def test_white_only_confirms_without_calibration_and_rearms_after_high_readings(self):
        engine, _, height, _, _ = load_module([], overrides={
            "TAPE_ORDER": "white_only", "START_TRIGGER_MODE": "light",
            "END_TRIGGER_MODE": "light", "STOP_TRIGGER_MODE": "light",
        })
        values = (
            [6, 6] + [6] * 8 + [21, 6, 17, 17, 6]  # repère 1 encore visible
            + [21, 21, 6, 6]                        # repère 2
            + [55, 55, 6, 6]                        # repère 3
        )
        readings = iter(values)
        indices = []
        transitions = []

        def raw_read():
            indices.append(len(indices) + 1)
            return adc_from_brightness(next(readings, 60))

        engine.brightness_sensor.get_value = raw_read
        self.assertTrue(engine.run_intelligence(
            transition_reporter=lambda marker, *_: transitions.append((marker, indices[-1]))))
        self.assertEqual(transitions, [(1, 2), (2, 19), (3, 23)])
        self.assertFalse(height.heights)

    def test_white_only_observer_checks_the_window_without_a_reference(self):
        engine, _, _, _, module = load_module([], overrides={"TAPE_ORDER": "white_only"})
        observer = module.SensorComparison("distance", engine)
        observer.observe(25, 5, 0, engine)
        observer.observe(25, 5, 10, engine)
        observer.observe(19, 15, 20, engine)
        observer.observe(19, 15, 30, engine)
        first = observer.markers[0]
        self.assertIsNone(first.reference)
        self.assertEqual(first.optical_ms, 30)
        self.assertEqual(first.dual_ms, 30)
        for elapsed in (40, 50):
            observer.observe(9, 5, elapsed, engine)
        self.assertIsNone(observer.markers[1].optical_ms)
        for brightness, elapsed in ((61, 60), (61, 70), (5, 80), (5, 90)):
            observer.observe(9, brightness, elapsed, engine)
        self.assertEqual(observer.markers[1].optical_ms, 90)

    def test_white_only_clearance_keeps_ultrasonic_actions_available(self):
        readings = [round(30 - index * 0.1, 1) for index in range(270)]
        engine, _, _, _, _ = load_module(
            readings, brightness_fn=lambda h: 6 if h <= 20.5 else 61,
            overrides={"TAPE_ORDER": "white_only", "STOP_TRIGGER_MODE": "dual"})
        transitions = []
        self.assertTrue(engine.run_intelligence(
            transition_reporter=lambda marker, source, *_: transitions.append((marker, source))))
        self.assertEqual(transitions, [
            (1, "luminosite uniquement"),
            (2, "ultrasons uniquement"),
            (3, "secours ultrasons : validation optique absente"),
        ])

    def test_old_mission_payload_may_omit_white_threshold(self):
        engine, _, _, _, _ = load_module([], overrides={"BRIGHTNESS_WHITE_MAX_PERCENT": 12})
        values = engine.mission_settings()
        del values["brightness_white_max_percent"]
        del values["start_height_check"]
        values["tape_order"] = "white_only"
        self.assertIsNone(engine.update_mission_settings(values))
        self.assertEqual(engine.brightness_white_max_percent, 12)
        values["brightness_white_max_percent"] = 96
        self.assertIn("BRIGHTNESS_WHITE_MAX_PERCENT", engine.update_mission_settings(values))
        self.assertEqual(engine.brightness_white_max_percent, 12)

    def test_dual_mode_waits_for_both_conditions_or_falls_back_after_window(self):
        for contrast in (True, False):
            with self.subTest(contrast=contrast):
                steps = [round(60 - i * 0.1, 1) for i in range(580)]
                engine, log, height, _, _ = load_module(
                    steps, brightness_fn=lambda h: 90 if contrast and h <= 5.9 else 60,
                    overrides={"STOP_TRIGGER_MODE": "dual"})
                transitions = []
                self.assertTrue(engine.run_intelligence(
                    transition_reporter=lambda *details: transitions.append(details)))
                if contrast:
                    self.assertEqual(transitions[-1][:3], (3, "ultrasons et luminosite", 0))
                    self.assertEqual(height.heights[-1], 4.9)
                else:
                    self.assertEqual(transitions[-1][:2],
                                     (3, "secours ultrasons : validation optique absente"))
                    self.assertLess(transitions[-1][2], -1)
                    self.assertNotIn(("error_leds", None), log)

    def test_dual_mode_rejects_non_overlapping_threshold_and_window(self):
        with self.assertRaisesRegex(ValueError, "SECURITY_LEEWAY"):
            load_module([60], overrides={"START_TRIGGER_MODE": "dual", "SECURITY_LEEWAY": 2})

    def test_light_only_stop_ignores_height_and_reports_optical_margin(self):
        steps = [round(60 - i * 0.1, 1) for i in range(580)]
        engine, log, height, _, _ = load_module(steps, overrides={"STOP_TRIGGER_MODE": "light"})
        final_light = iter([60] * 8 + [90] * 3)
        height_at_final = []

        def transition(marker, *details):
            transitions.append((marker, *details))
            if marker == 2:
                height_at_final.append(height.heights[-1])

        engine.brightness_sensor.get_value = lambda: adc_from_brightness(
            next(final_light, 90) if ("motor", 23) in log else 60)
        transitions = []
        self.assertTrue(engine.run_intelligence(transition_reporter=transition))
        self.assertEqual(transitions[-1][:2], (3, "luminosite uniquement"))
        self.assertEqual(height.heights[-1], height_at_final[0])
        self.assertIsNone(transitions[-1][2])
        self.assertGreater(transitions[-1][3], 0)

    def test_missing_optical_marker_aborts_without_advancing_phase(self):
        engine, log, _, _, _ = load_module(
            range(60, -1, -1), overrides={"START_TRIGGER_MODE": "light", "MAX_RUN_TIME_S": 1})
        transitions = []
        self.assertFalse(engine.run_intelligence(
            transition_reporter=lambda *details: transitions.append(details)))
        self.assertEqual(transitions, [])
        self.assertEqual([power for action, power in log if action == "motor"], [37])
        self.assertIn(("error_leds", None), log)

    def test_reports_trigger_source_for_final_marker(self):
        for bright_height, source in (
            (0, "ultrasons uniquement"),
            (5.9, "luminosite uniquement"),
            (5.0, "ultrasons et luminosite"),
        ):
            with self.subTest(source=source):
                steps = [round(60 - i * 0.1, 1) for i in range(580)]
                engine, _, _, _, _ = load_module(
                    steps, brightness_fn=lambda h: 90 if h <= bright_height else 60)
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertTrue(engine.run_intelligence())
                self.assertIn("Declenchement du repere 3 : " + source, output.getvalue())

    def test_wider_stop_window_freezes_reference_before_old_window(self):
        steps = [round(60 - i * 0.1, 1) for i in range(580)]
        engine, _, height, _, _ = load_module(
            steps, brightness_fn=lambda h: 90 if 6.5 <= h <= 6.9 else 60,
            overrides={"STOP_BRIGHTNESS_DETECTION_WINDOW": 2})
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertTrue(engine.run_intelligence())
        self.assertIn("Declenchement du repere 3 : luminosite uniquement", output.getvalue())
        self.assertEqual(height.heights[-1], 6.8)

    def test_overlapping_stop_window_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "STOP_BRIGHTNESS_DETECTION_WINDOW"):
            load_module([60], overrides={"STOP_BRIGHTNESS_DETECTION_WINDOW": 4})

    def test_no_contrast_mode_stops_at_height(self):
        steps = [round(60 - i * 0.1, 1) for i in range(600)]
        engine, log, height, _, _ = load_module(steps, mode="DISTANCE_ONLY")
        self.assertTrue(engine.run_intelligence())
        self.assertLessEqual(height.heights[-1], 5)
        self.assertIn(("motor", 23), log)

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

    def test_invalid_stop_mode_refused(self):
        with self.assertRaises(ValueError):
            load_module([60] * 20, mode="COLOR_SENSOR")

    def test_timeout_stops_motor(self):
        engine, log, _, _, _ = load_module([60]*150, overrides={"MAX_RUN_TIME_S": 0.5})
        self.assertFalse(engine.run_intelligence())
        self.assertEqual(log[-1], ("trap", 90))
        self.assertIn(("error_leds", None), log)


if __name__ == "__main__":
    unittest.main(verbosity=2)
