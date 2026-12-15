"""Tests de configuration TOML et de persistance du pilote servo."""
import importlib.util
import pathlib
import unittest.mock
import sys
import tomllib
import types
import unittest

BASE = pathlib.Path(__file__).resolve().parents[1]


class ExtraTests(unittest.TestCase):
    def test_idle_ldr_conversion_uses_the_16_bit_scale_directly(self):
        settings = types.ModuleType("settings")
        settings.brightness_sensor = unittest.mock.Mock()
        wumons = types.SimpleNamespace(Sensor=object, i2c=None)
        with unittest.mock.patch.dict(sys.modules, {"settings": settings, "wumons": wumons}):
            spec = importlib.util.spec_from_file_location("idle_utils", BASE / "utils.py")
            utils = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(utils)
            for raw, expected in ((0, 0), (65535, 100), (1600, 2.44), (48000, 73.24)):
                with self.subTest(raw=raw):
                    settings.brightness_sensor.get_value.return_value = raw
                    self.assertAlmostEqual(utils.get_brightness(), expected, places=2)

    def test_forward_inverts_direction_before_calling_driver(self):
        motor = unittest.mock.Mock()
        settings = types.ModuleType("settings")
        settings.motor = motor
        wumons = types.ModuleType("wumons")
        wumons.Sensor = object
        wumons.i2c = None
        with unittest.mock.patch.dict(sys.modules, {"settings": settings, "wumons": wumons}):
            spec = importlib.util.spec_from_file_location("motor_utils", BASE / "utils.py")
            utils = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(utils)
            utils.forward(100)
            utils.forward(40)
            utils.forward(0)
            utils.stop()
        self.assertEqual(
            motor.set_speed.call_args_list,
            [unittest.mock.call(speed) for speed in (-100, -40, 0, 0)],
        )

    def test_toml_has_three_independent_powers(self):
        with (BASE / 'settings.toml').open('rb') as f:
            p = tomllib.load(f)
        self.assertEqual(p['MOTOR_POWER_BEFORE_RELEASE'], 100)
        self.assertEqual(p['MOTOR_POWER_DURING_RELEASE'], 100)
        self.assertEqual(p['MOTOR_POWER_AFTER_RELEASE'], 100)
        self.assertLess(p['STOP_PROPAGATION_HEIGHT'], p['END_PROPAGATION_HEIGHT'])
        self.assertLess(p['END_PROPAGATION_HEIGHT'], p['START_PROPAGATION_HEIGHT'])

    def test_servo_keeps_driver_and_calibration(self):
        class PWMOut:
            def __init__(self, pin, duty_cycle=0, frequency=50):
                self.pin, self.duty_cycle, self.frequency = pin, duty_cycle, frequency

        class AdafruitServo:
            init_calls = 0
            def __init__(self, pwm):
                AdafruitServo.init_calls += 1
                self.pwm = pwm
                self.pulse_range = (750, 2250)
                self.angle = None
            def set_pulse_width_range(self, a, b):
                self.pulse_range = a, b

        pwmio = types.ModuleType('pwmio')
        pwmio.PWMOut = PWMOut
        adafruit = types.ModuleType('adafruit_motor')
        adafruit.servo = types.SimpleNamespace(Servo=AdafruitServo)
        adafruit.motor = types.SimpleNamespace(DCMotor=lambda a,b: None)
        with unittest.mock.patch.dict(sys.modules, {'pwmio':pwmio, 'adafruit_motor':adafruit}):
            spec = importlib.util.spec_from_file_location('patched_wumons_motor', BASE / 'lib/wumons/motor.py')
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            with unittest.mock.patch.dict(sys.modules, {'wumons': module}):
                spec = importlib.util.spec_from_file_location('trapdoor_servo', BASE / 'servo.py')
                servo_module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(servo_module)
            s = servo_module.Servo('GP6', servo_module.Servo.BIG_SERVO_PULSE)
            for angle in (90, 135, 180):
                s.set_angle(angle)
                self.assertEqual(s._driver.angle, angle)
            for angle in (0, 89, 181, float("nan"), True, None):
                with self.subTest(angle=angle), self.assertRaises(ValueError):
                    s.set_angle(angle)
                self.assertEqual(s._driver.angle, 180)
            self.assertEqual(AdafruitServo.init_calls, 1)
            self.assertEqual(s._driver.pulse_range, (300, 1900))
            self.assertEqual(s.angle, 180)


if __name__ == '__main__':
    unittest.main()
