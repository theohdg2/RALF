"""Commandes matérielles et lectures de capteurs du robot."""

import time

from settings import (
    AvailableMusics,
    brightness_sensor,
    motor,
    trapdoor,
    wumons_leds,
    wumons_music_player,
)
from wumons import Sensor


def colour_from_rgb(r, g, b):
    """Convertit trois composantes en couleur NeoPixel."""
    r = round(min(255, max(0, r)))
    g = round(min(255, max(0, g)))
    b = round(min(255, max(0, b)))
    return (r << 16) | (g << 8) | b


def forward(speed: int = 100):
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


def play_music(music_sequence: list):
    if not isinstance(music_sequence, list):
        raise TypeError("Invalid music sequence. Expected a list of notes.")
    wumons_music_player.play(music_sequence)


def brightness_percent(adc_value):
    return adc_value * 100 / 65535


def get_brightness():
    return brightness_percent(brightness_sensor.get_value())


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
