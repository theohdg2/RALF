"""Configuration et initialisation matérielle de R.A.L.F."""

import supervisor
import wumons
from available_musics import AvailableMusics
from servo import Servo

TRAPDOOR_OPEN_ANGLE = supervisor.get_setting("TRAPDOOR_OPEN_ANGLE", 127.5)
MOTOR_POWER_BEFORE_RELEASE = supervisor.get_setting("MOTOR_POWER_BEFORE_RELEASE", 70)
MOTOR_POWER_DURING_RELEASE = supervisor.get_setting("MOTOR_POWER_DURING_RELEASE", 70)
MOTOR_POWER_AFTER_RELEASE = supervisor.get_setting("MOTOR_POWER_AFTER_RELEASE", 70)
BRIGHTNESS_BLACK_MIN_PERCENT = supervisor.get_setting("BRIGHTNESS_BLACK_MIN_PERCENT", 28)
BRIGHTNESS_CONFIRM_SAMPLES = supervisor.get_setting("BRIGHTNESS_CONFIRM_SAMPLES", 5)
MIN_PHASE_INTERVAL_S = supervisor.get_setting("MIN_PHASE_INTERVAL_S", 1)
SENSOR_READ_INTERVAL_S = supervisor.get_setting("SENSOR_READ_INTERVAL_S", 0.005)
MAX_RUN_TIME_S = supervisor.get_setting("MAX_RUN_TIME_S", 300)
ERROR_RESET_HOLD_S = supervisor.get_setting("ERROR_RESET_HOLD_S", 2)
DEVELOPMENT_MODE_HOLD_S = supervisor.get_setting("DEVELOPMENT_MODE_HOLD_S", 2)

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
