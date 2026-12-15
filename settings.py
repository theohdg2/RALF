"""Configuration et initialisation matérielle de R.A.L.F."""

import supervisor
import wumons
from available_musics import AvailableMusics
from servo import Servo
from wumons_i2c.dfr_urm09 import DFRobot_URM09

# Hauteurs en cm : premier scotch noir, second scotch noir, repère final.
START_PROPAGATION_HEIGHT = supervisor.get_setting("START_PROPAGATION_HEIGHT", 185)
END_PROPAGATION_HEIGHT = supervisor.get_setting("END_PROPAGATION_HEIGHT", 165)
STOP_PROPAGATION_HEIGHT = supervisor.get_setting("STOP_PROPAGATION_HEIGHT", 145)
SENSOR_BELOW_CABLE_CM = supervisor.get_setting("SENSOR_BELOW_CABLE_CM", 0)
SECURITY_LEEWAY = supervisor.get_setting("SECURITY_LEEWAY", 1)

# Puissances PWM (%) ; ne représentent pas des vitesses mesurées.
MOTOR_POWER_ARMING = supervisor.get_setting("MOTOR_POWER_ARMING", 40)
ARMING_END_OFFSET_CM = supervisor.get_setting("ARMING_END_OFFSET_CM", 0)
MOTOR_POWER_BEFORE_RELEASE = supervisor.get_setting("MOTOR_POWER_BEFORE_RELEASE", 100)
MOTOR_POWER_DURING_RELEASE = supervisor.get_setting("MOTOR_POWER_DURING_RELEASE", 100)
MOTOR_POWER_AFTER_RELEASE = supervisor.get_setting("MOTOR_POWER_AFTER_RELEASE", 100)

TAPE_ORDER = supervisor.get_setting("TAPE_ORDER", "white_only")
BRIGHTNESS_WHITE_MAX_PERCENT = supervisor.get_setting("BRIGHTNESS_WHITE_MAX_PERCENT", 15)
BRIGHTNESS_RISE_DETECTION = supervisor.get_setting("BRIGHTNESS_RISE_DETECTION", 20)
BRIGHTNESS_DROP_DETECTION = supervisor.get_setting("BRIGHTNESS_DROP_DETECTION", 30)
STOP_BRIGHTNESS_CHANGE_PERCENT = supervisor.get_setting("STOP_BRIGHTNESS_CHANGE_PERCENT", 20)
STOP_DETECTION_MODE = supervisor.get_setting("STOP_DETECTION_MODE", "CONTRAST_OR_DISTANCE")

START_TRIGGER_MODE = supervisor.get_setting("START_TRIGGER_MODE", "both")
END_TRIGGER_MODE = supervisor.get_setting("END_TRIGGER_MODE", "both")
STOP_TRIGGER_MODE = supervisor.get_setting("STOP_TRIGGER_MODE")

MAX_INVALID_READINGS = supervisor.get_setting("MAX_INVALID_READINGS", 8)
DISTANCE_SAMPLES = supervisor.get_setting("DISTANCE_SAMPLES", 3)
MAX_HEIGHT_CHANGE_CM_PER_READING = supervisor.get_setting("MAX_HEIGHT_CHANGE_CM_PER_READING", 2)
MAX_MEDIAN_JUMP_CM = supervisor.get_setting("MAX_MEDIAN_JUMP_CM", 4)
BRIGHTNESS_SAMPLES = supervisor.get_setting("BRIGHTNESS_SAMPLES", 20)
BRIGHTNESS_CONFIRM_SAMPLES = supervisor.get_setting("BRIGHTNESS_CONFIRM_SAMPLES", 2)
MIN_BRIGHTNESS_SAMPLES = supervisor.get_setting("MIN_BRIGHTNESS_SAMPLES", 5)
BRIGHTNESS_DETECTION_WINDOW = supervisor.get_setting("BRIGHTNESS_DETECTION_WINDOW", 1)
STOP_BRIGHTNESS_DETECTION_WINDOW = supervisor.get_setting("STOP_BRIGHTNESS_DETECTION_WINDOW", 2)
TRAPDOOR_OPEN_ANGLE = supervisor.get_setting("TRAPDOOR_OPEN_ANGLE", 135)
SENSOR_READ_INTERVAL_S = supervisor.get_setting("SENSOR_READ_INTERVAL_S", 0.005)
START_VALIDATION_TIMEOUT_S = supervisor.get_setting("START_VALIDATION_TIMEOUT_S", 1)
START_HEIGHT_CHECK = supervisor.get_setting("START_HEIGHT_CHECK", 1)
MAX_RUN_TIME_S = supervisor.get_setting("MAX_RUN_TIME_S", 120)
DEVELOPMENT_MODE_HOLD_S = supervisor.get_setting("DEVELOPMENT_MODE_HOLD_S", 2)
ERROR_RESET_HOLD_S = supervisor.get_setting("ERROR_RESET_HOLD_S", 2)

NEOPIXEL_BRIGHTNESS = 0.2
NEOPIXEL_AUTO_WRITE = False
TRAPDOOR_PULSE_RANGE = Servo.BIG_SERVO_PULSE


def _configured_pin(key, default):
    number = supervisor.get_setting(key, default)
    if type(number) is not int:
        raise ValueError("{} doit contenir un numero de GPIO entier".format(key))
    pin = getattr(wumons.board, "GP{}".format(number), None)
    if pin is None:
        raise ValueError("{} : GPIO {} indisponible".format(key, number))
    return pin


TRAPDOOR_GP = _configured_pin("TRAPDOOR_GP", 3)
START_BUTTON_GP = _configured_pin("START_BUTTON_GP", 28)
BRIGHTNESS_SENSOR = _configured_pin("BRIGHTNESS_SENSOR_GP", 26)

def telemetry_pins():
    tx = _configured_pin("TELEMETRY_TX_GP", 0)
    rx = _configured_pin("TELEMETRY_RX_GP", 1)
    if TRAPDOOR_GP in (tx, rx):
        raise ValueError("TELEMETRY_TX_GP/TELEMETRY_RX_GP en conflit avec TRAPDOOR_GP")
    return tx, rx


MOTOR_PORT = supervisor.get_setting("MOTOR_PORT", "M2")
_MOTOR_PINS = {
    "M1": (wumons.board.GP20, wumons.board.GP21),
    "M2": (wumons.board.GP10, wumons.board.GP11),
    "M3": (wumons.board.GP14, wumons.board.GP15),
    "M4": (wumons.board.GP12, wumons.board.GP13),
}
if MOTOR_PORT not in _MOTOR_PINS:
    raise ValueError("MOTOR_PORT doit valoir M1, M2, M3 ou M4")

wumons_leds = wumons.NeoPixel(wumons.board.GP22, 2, brightness=NEOPIXEL_BRIGHTNESS, auto_write=NEOPIXEL_AUTO_WRITE)
wumons_music_player = AvailableMusics(wumons.board.GP9)
motor = wumons.DCMotor(*_MOTOR_PINS[MOTOR_PORT])
trapdoor = Servo(TRAPDOOR_GP, TRAPDOOR_PULSE_RANGE)
brightness_sensor = wumons.Sensor(BRIGHTNESS_SENSOR)
start_button = wumons.Sensor(START_BUTTON_GP)
distance_sensor = None  # Initialisation I2C dans code.example.py via utils.initialize_ultrasonic_sensor
