"""Tests du protocole UART et de l'arrêt pendant une mission."""
import importlib.util
import json
import runpy
import sys
import tomllib
import types
import unittest
from unittest.mock import mock_open, patch

from test_intelligence import BASE, FakeClock, load_module


class FakeUART:
    def __init__(self):
        self.input = b""
        self.output = []

    def queue(self, *commands):
        self.input += "".join(json.dumps(command) + "\n" for command in commands).encode()

    def read(self, _size):
        data, self.input = self.input, b""
        return data

    def write(self, data):
        self.output.append(json.loads(data))
        return len(data)


class TelemetryTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("test_uart_protocol", BASE / "telemetry.py")
        self.telemetry = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.telemetry)
        self.uart = FakeUART()
        self.telemetry._uart = self.uart

    def command(self, action, ident, **fields):
        return dict(type="command", action=action, id=ident, **fields)

    def test_motor_test_checks_power_deduplication_and_command_priority(self):
        requests = []
        self.telemetry.configure(lambda mode: None, lambda: None, None,
                                 on_motor_test=requests.append)
        pulse = self.command("motor_test", "pulse", power=60)
        self.uart.queue(
            self.command("motor_test", "negative", power=-1),
            self.command("motor_test", "too-high", power=101),
            self.command("motor_test", "fractional", power=2.5),
            pulse, pulse,
        )
        self.telemetry.poll()
        self.assertEqual(requests, [60])
        self.assertEqual([frame["ok"] for frame in self.uart.output], [False, False, False, True, True])
        self.uart.queue(self.command("motor_test", "before-zero", power=80),
                        self.command("motor_test", "zero", power=0))
        self.telemetry.poll()
        self.assertEqual(requests, [60, 0])
        self.uart.queue(self.command("motor_test", "before-start", power=70),
                        self.command("start", "mission"))
        self.telemetry.poll()
        self.uart.queue(self.command("motor_test", "during", power=50))
        self.telemetry.poll()
        self.uart.queue(self.command("motor_test", "before-stop", power=40),
                        self.command("stop", "emergency"))
        self.telemetry.poll()
        self.assertEqual(requests, [60, 0])
        self.assertTrue(self.telemetry.emergency_latched)
        self.assertTrue(self.telemetry.send_status())
        self.assertTrue(self.uart.output[-1]["motor_test_available"])

    def test_motor_test_cuts_locally_after_one_pulse_without_network_traffic(self):
        clock = FakeClock()
        commands = []
        with patch.dict(sys.modules):
            engine, _, _, _, engine_module = load_module([60])
            utils = sys.modules["utils"]
            for name in ("get_brightness", "get_height", "initialize_ultrasonic_sensor",
                         "initialized_leds_state", "waiting_leds_state", "is_button_pressed"):
                setattr(utils, name, lambda *_: None)
            utils.forward = lambda pwm: commands.append((clock.t, pwm))
            utils.stop = lambda: commands.append((clock.t, 0))
            sys.modules["settings"] = types.SimpleNamespace(
                start_button=object(), distance_sensor=None, brightness_sensor=None,
                telemetry_pins=lambda: (None, None))
            sys.modules["intelligence"] = engine_module
            sys.modules["telemetry"] = self.telemetry
            loop = runpy.run_path(str(BASE / "code.py"))["loop"]

        class ReturnedToIdle(Exception):
            pass

        def finish_test(*_):
            raise ReturnedToIdle

        loop.__globals__.update(Intelligence=lambda *_: engine, time=clock, monitor_idle_state=finish_test)
        self.uart.queue(self.command("motor_test", "pulse", power=67))
        with self.assertRaises(ReturnedToIdle):
            loop()
        self.assertEqual(commands, [(0, 67), (0.5, 0)])
        self.assertFalse(self.telemetry._motor_test_active)

    def test_comparison_start_is_explicit_and_never_uses_normal_start(self):
        starts = []
        self.telemetry.configure(lambda mode: starts.append(("normal", mode)), None, None,
                                 on_comparison_start=lambda mode, sensor: starts.append((mode, sensor)))
        self.uart.queue(self.command("start", "invalid", comparison="both"),
                        self.command("start", "valid", comparison="distance"))
        self.telemetry.poll()
        self.assertEqual(starts, [("dev", "distance")])
        self.assertEqual([ack["ok"] for ack in self.uart.output], [False, True])
        self.assertTrue(self.telemetry.send_status())
        self.assertIs(self.uart.output[-1]["comparison_available"], True)

    def test_config_export_preserves_pico_settings_and_uses_applied_values(self):
        source = (BASE / "settings.toml").read_bytes()
        original = tomllib.loads(source.decode("utf-8"))
        self.telemetry.set_mission_settings({
            "start_propagation_height": 178,
            "start_height_check": False,
            "tape_order": "white_only",
            "brightness_white_max_percent": 12,
        })
        self.uart.queue({"type": "config_request", "id": "test-export"})
        with patch.object(self.telemetry, "open", mock_open(read_data=source), create=True):
            for _ in range(90):
                self.telemetry.poll()

        *chunks, end = self.uart.output
        self.assertEqual(end, {"type": "config_export", "id": "test-export",
                               "index": len(chunks), "done": True})
        self.assertEqual([frame["index"] for frame in chunks], list(range(len(chunks))))
        self.assertTrue(all(frame["id"] == "test-export" for frame in chunks))
        exported = tomllib.loads("".join(frame["text"] for frame in chunks))
        expected = dict(original, START_PROPAGATION_HEIGHT=178,
                        START_HEIGHT_CHECK=0, TAPE_ORDER="white_only",
                        BRIGHTNESS_WHITE_MAX_PERCENT=12)
        self.assertEqual(exported, expected)
        self.assertIs(type(exported["START_HEIGHT_CHECK"]), int)

    def test_config_export_is_refused_during_a_mission(self):
        self.telemetry.set_mission_settings({"start_propagation_height": 178})
        self.telemetry.set_mission_active(True)
        self.uart.queue({"type": "config_request", "id": "busy"})
        with patch.object(self.telemetry, "open", create=True) as open_file:
            self.telemetry.poll()
        open_file.assert_not_called()
        self.assertIn("mission", self.uart.output[0]["error"])

    def test_classic_export_keeps_shared_settings_and_omits_telemetry_options(self):
        source = (BASE / "settings.toml").read_text(encoding="utf-8")
        applied = {
            "start_propagation_height": 178,
            "security_leeway": 1,
            "brightness_detection_window": 2,
            "tape_order": "white_black",
            "start_height_check": True,
            "motor_power_arming": 40,
            "brightness_white_max_percent": 13,
        }
        exported = tomllib.loads(self.telemetry._export_settings_text(source, applied, "classic"))
        original = tomllib.loads(source)
        expected = {key: original[key] for _, keys in self.telemetry._CLASSIC_SETTINGS
                    for key in keys}
        expected.update(START_PROPAGATION_HEIGHT=178, BRIGHTNESS_DETECTION_WINDOW=2,
                        BRIGHTNESS_WHITE_MAX_PERCENT=13)
        self.assertEqual(exported, expected)
        self.assertNotIn("TELEMETRY_RX_GP", exported)
        self.assertNotIn("TAPE_ORDER", exported)
        self.assertNotIn("START_TRIGGER_MODE", exported)
        self.assertNotIn("MOTOR_POWER_ARMING", exported)
        self.assertNotIn("BRIGHTNESS_RISE_DETECTION", exported)
        self.assertNotIn("BRIGHTNESS_SAMPLES", exported)

    def test_production_mission_transmits_settings_and_archive_samples(self):
        self.telemetry.mode = "prod"
        settings = {"motor_power_arming": 40, "arming_end_offset_cm": 5}
        self.assertTrue(self.telemetry.send_mission_event("start", settings=settings, phase="arming"))
        self.assertTrue(self.telemetry.send_telemetry(
            95, 10, "arming", False, {"median_cm": 95}, archive_only=True))
        self.assertTrue(self.telemetry.send_mission_event("end", result="ok"))
        start, sample, end = self.uart.output
        self.assertEqual((start["event"], start["settings"]), ("start", settings))
        self.assertEqual((sample["type"], sample["phase"], sample["diagnostics"]["median_cm"]),
                         ("mission_sample", "arming", 95))
        self.assertEqual((end["event"], end["result"]), ("end", "ok"))

    def test_production_status_is_sent_without_sensor_data_and_rate_limited(self):
        self.telemetry.mode = "prod"
        self.assertTrue(self.telemetry.send_status())
        self.assertFalse(self.telemetry.send_status())
        self.assertEqual(self.uart.output, [{
            "type": "status", "mode": "prod", "mission_active": False, "emergency": False,
        }])

    def test_recovers_after_oversized_line_with_circuitpython_buffer(self):
        class CircuitPythonBuffer(bytearray):
            def clear(self):
                raise AttributeError("clear")

        self.telemetry.bytearray = CircuitPythonBuffer
        self.telemetry._rx = CircuitPythonBuffer()
        self.telemetry.configure(None, None, lambda _: True)
        self.uart.input = b"x" * 1025
        self.telemetry.poll()
        self.uart.input = b"\n"
        self.uart.queue(self.command("mode", "after-overflow", mode="prod"))
        self.telemetry.poll()
        self.assertEqual(self.telemetry.mode, "prod")
        self.assertEqual([ack["id"] for ack in self.uart.output], ["after-overflow"])

    def test_esp_connection_logs_do_not_interfere_with_pico_commands(self):
        self.telemetry.configure(None, None, lambda _: True)
        self.uart.input = b"[Wi-Fi] Tentative de connexion a eduroam.\r\n"
        self.uart.input += json.dumps(self.command("mode", "after-log", mode="prod")).encode() + b"\r\n"
        self.uart.input += b"[WSS] Connecte au Worker.\r\n"
        self.telemetry.poll()
        self.assertEqual(self.telemetry.mode, "prod")
        self.assertEqual([ack["id"] for ack in self.uart.output], ["after-log"])

    def test_mode_start_and_stop_priority(self):
        calls = []
        self.telemetry.configure(lambda mode: calls.append(("start", mode)),
                                 lambda: calls.append(("stop",)),
                                 lambda mode: calls.append(("mode", mode)))
        self.uart.queue(self.command("mode", "a", mode="prod"), self.command("start", "b"))
        self.telemetry.poll()
        self.assertEqual(calls, [("mode", "prod"), ("start", "prod")])
        self.assertTrue(self.telemetry.mission_active)

        self.uart.queue(self.command("mode", "c", mode="dev"), self.command("stop", "d"))
        self.telemetry.poll()
        self.assertEqual(calls[-1], ("stop",))
        self.assertFalse(self.telemetry.mission_active)
        self.assertTrue(self.telemetry.emergency_latched)
        self.assertEqual([ack["id"] for ack in self.uart.output], ["a", "b", "d", "c"])
        self.assertFalse(self.uart.output[-1]["ok"])

    def test_rearm_allows_a_new_start_but_preserves_duplicate_protection(self):
        starts = []
        self.telemetry.configure(lambda mode: starts.append(mode), lambda: True, None)
        stop = self.command("stop", "stop")
        self.uart.queue(stop, self.command("start", "blocked"))
        self.telemetry.poll()
        self.assertTrue(self.telemetry.emergency_latched)
        self.assertEqual(starts, [])

        self.telemetry.rearm()
        self.assertTrue(self.telemetry.send_status())
        self.assertFalse(self.uart.output[-1]["emergency"])
        self.uart.queue(stop)
        self.telemetry.poll()
        self.assertFalse(self.telemetry.emergency_latched)
        self.uart.queue(self.command("start", "new-start"))
        self.telemetry.poll()
        self.assertEqual(starts, ["dev"])

    def test_mission_settings_apply_atomically_and_are_blocked_in_mission(self):
        with patch.dict(sys.modules):
            engine, _, _, _, _ = load_module([60])
        original = engine.mission_settings()

        def apply(values):
            error = engine.update_mission_settings(values)
            if error is None:
                self.telemetry.set_mission_settings(engine.mission_settings())
            return error

        self.telemetry.configure(None, None, None, on_mission_settings=apply)
        updated = dict(original, start_propagation_height=25, motor_power_before_release=45)
        invalid = dict(updated, stop_propagation_height=24, motor_power_before_release=90)
        self.uart.queue(self.command("mission_settings", "invalid", settings=invalid))
        self.telemetry.poll()
        self.assertFalse(self.uart.output[-1]["ok"])
        self.assertEqual(engine.mission_settings(), original)

        self.uart.queue(self.command("mission_settings", "valid", settings=updated))
        self.telemetry.poll()
        self.assertTrue(self.uart.output[-1]["ok"])
        self.assertEqual(engine.mission_settings(), updated)
        self.assertTrue(self.telemetry.send_status())
        self.assertEqual(self.uart.output[-1]["mission_settings"], updated)

        self.uart.queue(self.command("mission_settings", "valid", settings=original))
        self.telemetry.poll()
        self.assertTrue(self.uart.output[-1]["ok"])
        self.assertEqual(self.uart.output[-1]["id"], "valid")
        self.assertEqual(engine.mission_settings(), updated)

        self.telemetry.set_mission_active(True)
        self.uart.queue(self.command("mission_settings", "active", settings=original))
        self.telemetry.poll()
        self.assertFalse(self.uart.output[-1]["ok"])
        self.assertEqual(engine.mission_settings(), updated)

    def test_robot_beeps_once_for_applied_website_settings(self):
        with patch.dict(sys.modules):
            engine, log, _, _, engine_module = load_module([60])
            utils = sys.modules["utils"]
            for name in ("get_brightness", "get_height", "initialize_ultrasonic_sensor",
                         "initialized_leds_state", "waiting_leds_state", "is_button_pressed"):
                setattr(utils, name, lambda *_: None)
            utils.AvailableMusics.SETTINGS_APPLIED = ["settings"]
            sys.modules["settings"] = types.SimpleNamespace(
                start_button=object(), distance_sensor=None, brightness_sensor=None,
                telemetry_pins=lambda: (None, None))
            sys.modules["intelligence"] = engine_module
            sys.modules["telemetry"] = self.telemetry
            loop = runpy.run_path(str(BASE / "code.py"))["loop"]

        loop.__globals__["Intelligence"] = lambda *_: engine
        original = engine.mission_settings()
        updated = dict(original, start_height_check=False)
        command = self.command("mission_settings", "valid", settings=updated)
        self.uart.queue(
            self.command("mission_settings", "invalid", settings=dict(updated, start_height_check=0)),
            command, command,
        )

        class EndOfIteration(Exception):
            pass

        def end_iteration(*_):
            raise EndOfIteration

        loop.__globals__["monitor_idle_state"] = end_iteration
        with self.assertRaises(EndOfIteration):
            loop()
        self.assertEqual([ack["ok"] for ack in self.uart.output if ack["type"] == "ack"],
                         [False, True, True])
        self.assertEqual(engine.mission_settings(), updated)
        self.assertEqual(log.count(("music", ["settings"])), 1)

    def test_trapdoor_uses_default_or_valid_angle_only_at_rest(self):
        angles = []

        def move(angle):
            angle = 135 if angle is None else angle
            angles.append(angle)
            return angle

        self.telemetry.configure(None, lambda: True, None, on_trapdoor=move)
        self.uart.queue(self.command("trapdoor", "default"),
                        self.command("trapdoor", "closed", angle=90),
                        self.command("trapdoor", "max", angle=180),
                        self.command("trapdoor", "invalid", angle=181),
                        self.command("trapdoor", "null", angle=None))
        self.telemetry.poll()
        self.assertEqual(angles, [135, 90, 180])
        self.assertEqual([ack.get("angle") for ack in self.uart.output], [135, 90, 180, None, None])
        self.telemetry.set_mission_active(True)
        self.uart.queue(self.command("trapdoor", "active", angle=120))
        self.telemetry.poll()
        self.assertFalse(self.uart.output[-1]["ok"])
        self.uart.queue(self.command("stop", "stop"))
        self.telemetry.poll()
        self.uart.queue(self.command("trapdoor", "latched", angle=120))
        self.telemetry.poll()
        self.assertFalse(self.uart.output[-1]["ok"])
        self.assertEqual(angles, [135, 90, 180])

    def test_stop_during_trapdoor_motion_prevents_motor_restart(self):
        with patch.dict(sys.modules):
            engine, calls, _, _, module = load_module(range(60, -1, -1))
        self.telemetry.configure(None, module.stop, None)

        def poll_stop():
            self.telemetry.poll()
            return self.telemetry.emergency_latched

        def command_trapdoor(angle, should_stop=None):
            calls.append(("trap", angle))
            if should_stop is None:
                return True
            self.uart.queue(self.command("stop", "stop-during-opening"))
            return not should_stop()

        module.set_trapdoor_position = command_trapdoor
        self.assertFalse(engine.run_intelligence(should_stop=poll_stop))
        self.assertEqual([value for action, value in calls if action == "motor"], [37])
        self.assertEqual(calls[-1], ("trap", 90))
        self.assertTrue(self.uart.output[-1]["ok"])
