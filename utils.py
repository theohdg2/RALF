"""Commandes matérielles et lectures de capteurs du robot."""

import time

import settings
from settings import (
    AvailableMusics,
    DFRobot_URM09,
    brightness_sensor,
    motor,
    trapdoor,
    wumons_leds,
    wumons_music_player,
)
from wumons import Sensor, i2c


def colour_from_rgb(r, g, b):
    """Convertit trois composantes en couleur NeoPixel."""
    r = round(min(255, max(0, r)))
    g = round(min(255, max(0, g)))
    b = round(min(255, max(0, b)))
    return (r << 16) | (g << 8) | b


def forward(speed: int = 100):
    speed = round(min(100, max(0, speed)))
    motor.set_speed(speed)


def backward(speed: int = 100):
    speed = round(min(100, max(0, speed)))
    motor.set_speed(-speed)


def stop():
    motor.set_speed(0)


def set_trapdoor_position(degrees: int) -> bool:
    """Commande un angle de 90 à 180° et attend le mouvement de la trappe."""
    if not 90 <= degrees <= 180:
        return False
    print(f"Setting trapdoor position to {degrees} degrees")
    trapdoor.set_angle(degrees)
    time.sleep(0.5)
    return True


def is_button_pressed(button: Sensor, precision: int = 30000) -> bool:
    return button.get_value() <= precision


def initialize_ultrasonic_sensor() -> bool:
    try:
        settings.distance_sensor = DFRobot_URM09(i2c)
        return True
    except Exception as e:
        print(f"Error initializing ultrasonic sensor: {e}")
        return False


def play_music(music_sequence: list):
    if not isinstance(music_sequence, list):
        raise TypeError("Invalid music sequence. Expected a list of notes.")
    wumons_music_player.play(music_sequence)


def get_height() -> int | None:
    """Retourne la distance brute au sol si le capteur est initialisé."""
    sensor = settings.distance_sensor
    return sensor.get_distance() if sensor is not None else None


def get_brightness() -> float:
    return brightness_sensor.get_value() / 65535 * 100


def read_sensor_snapshot():
    """Return a simple snapshot of the current sensed values in the same units used by the robot."""
    return {
        "brightness_percent": get_brightness(),
        "height_cm": get_height(),
    }


def error_leds_state():
    set_mission_leds(255, 0, 0)
    time.sleep(0.5)


def waiting_leds_state():
    set_mission_leds(0, 0, 255)


def initialized_leds_state():
    set_mission_leds(0, 255, 0)


def set_mission_leds(red, green, blue):
    wumons_leds.fill(colour_from_rgb(red, green, blue))
    wumons_leds.show()
