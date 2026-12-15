import runpy
import sys
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]


class SettingsTests(unittest.TestCase):
    def test_trapdoor_pwm_starts_without_a_pulse(self):
        class ServoDriver:
            def set_pulse_width_range(self, minimum, maximum):
                pass

        with patch.dict(sys.modules, {
            "wumons": SimpleNamespace(Servo=ServoDriver),
            "pwmio": SimpleNamespace(PWMOut=lambda pin, **options: SimpleNamespace(**options)),
        }):
            servo_class = runpy.run_path(str(ROOT / "servo.py"))["Servo"]
            servo = servo_class(object(), servo_class.BIG_SERVO_PULSE)
        self.assertEqual(servo.pwm.duty_cycle, 0)
        self.assertEqual(servo.pwm.frequency, 50)

    def initialize_peripherals(self, values):
        board = SimpleNamespace(**{
            f"GP{number}": object() for number in range(29)
        })

        def peripheral(pin, *args, **kwargs):
            return SimpleNamespace(pin=pin)

        def servo(pin, pulse_range):
            return peripheral(pin)

        servo.BIG_SERVO_PULSE = (300, 1900)
        modules = {
            "supervisor": SimpleNamespace(get_setting=values.get),
            "wumons": SimpleNamespace(
                board=board, NeoPixel=peripheral, DCMotor=lambda *pins: pins, Sensor=peripheral,
            ),
            "available_musics": SimpleNamespace(AvailableMusics=peripheral),
            "servo": SimpleNamespace(Servo=servo),
            "wumons_i2c.dfr_urm09": SimpleNamespace(DFRobot_URM09=object),
        }
        with patch.dict(sys.modules, modules):
            settings = runpy.run_path(str(ROOT / "settings.py"))
        return board, settings

    def test_pins_from_toml_and_legacy_defaults(self):
        with (ROOT / "settings.toml").open("rb") as config:
            values = tomllib.load(config)
        board, settings = self.initialize_peripherals(values)
        self.assertIs(settings["trapdoor"].pin, getattr(board, f"GP{values['TRAPDOOR_GP']}"))
        self.assertIs(settings["start_button"].pin, getattr(board, f"GP{values['START_BUTTON_GP']}"))
        self.assertIs(settings["brightness_sensor"].pin, getattr(board, f"GP{values['BRIGHTNESS_SENSOR_GP']}"))

        board, settings = self.initialize_peripherals({})
        self.assertIs(settings["trapdoor"].pin, board.GP3)
        self.assertIs(settings["start_button"].pin, board.GP28)
        self.assertIs(settings["brightness_sensor"].pin, board.GP26)

    def test_marker_detection_modes_are_not_configurable(self):
        with (ROOT / "settings.toml").open("rb") as config:
            values = tomllib.load(config)
        _, settings = self.initialize_peripherals({})
        for key in ("TAPE_ORDER", "START_TRIGGER_MODE", "END_TRIGGER_MODE",
                    "STOP_TRIGGER_MODE", "STOP_DETECTION_MODE", "STOP_BRIGHTNESS_CHANGE_PERCENT"):
            self.assertNotIn(key, values)
            self.assertNotIn(key, settings)

    def test_default_marker_heights_match_in_toml_and_python(self):
        with (ROOT / "settings.toml").open("rb") as config:
            values = tomllib.load(config)
        _, defaults = self.initialize_peripherals({})
        for key, height in (("START_PROPAGATION_HEIGHT", 185),
                            ("END_PROPAGATION_HEIGHT", 165),
                            ("STOP_PROPAGATION_HEIGHT", 145)):
            self.assertEqual(values[key], height)
            self.assertEqual(defaults[key], height)

    def test_custom_pins_reach_peripheral_constructors(self):
        board, settings = self.initialize_peripherals({
            "TRAPDOOR_GP": 6, "START_BUTTON_GP": 27, "BRIGHTNESS_SENSOR_GP": 28,
        })
        self.assertIs(settings["trapdoor"].pin, board.GP6)
        self.assertIs(settings["start_button"].pin, board.GP27)
        self.assertIs(settings["brightness_sensor"].pin, board.GP28)

    def test_motor_port_selects_both_pins_in_order(self):
        for port, first, second in (
            ("M1", 20, 21), ("M2", 10, 11), ("M3", 14, 15), ("M4", 12, 13),
        ):
            with self.subTest(port=port):
                board, settings = self.initialize_peripherals({"MOTOR_PORT": port})
                self.assertEqual(settings["motor"], (getattr(board, f"GP{first}"), getattr(board, f"GP{second}")))

    def test_missing_motor_port_uses_m2(self):
        board, settings = self.initialize_peripherals({})
        self.assertEqual(settings["motor"], (board.GP10, board.GP11))

    def test_invalid_motor_port_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "MOTOR_PORT"):
            self.initialize_peripherals({"MOTOR_PORT": "M5"})
