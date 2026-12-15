import time

import settings
from settings import *
from wumons import Sensor

"""
    :function colour_from_rgb: int
    :description: This function converts RGB values (0-255) to a single integer color value.
"""


def colour_from_rgb(r, g, b):
    r = round(min(255, max(0, r)))
    g = round(min(255, max(0, g)))
    b = round(min(255, max(0, b)))
    return (r << 16) | (g << 8) | b


"""
    :function forward: None
    :description: This function makes the robot move forward at a given speed (0-100) in percentage.
"""


def forward(speed: int = 100):
    speed = round(min(100, max(0, speed)))
    motor.set_speed(-speed)


"""
    :function backward: None
    :description: This function makes the robot move backward at a given speed (0-100) in percentage.
"""


def backward(speed: int = 100):
    speed = round(min(100, max(0, speed)))
    motor.set_speed(-speed)


"""
    :function stop: None
    :description: This function stops the robot by setting the motor speed to 0.
"""


def stop():
    motor.set_speed(0)


"""
    :function set_trapdoor_position: bool
    :description: This function sets the position of the trapdoor to a given angle (90-180) in degrees.
"""


def set_trapdoor_position(degrees: int, should_stop=None, *, settle=True) -> bool:
    if not 90 <= degrees <= 180:
        return False
    print(f"Setting trapdoor position to {degrees} degrees")
    trapdoor.set_angle(degrees)
    if not settle:
        return True
    if should_stop is None:
        time.sleep(0.5)
    else:
        deadline = time.monotonic() + 0.5
        while not should_stop():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return True
            time.sleep(min(remaining, 0.02))
        return False
    return True


"""
    :function is_button_pressed: bool
    :description: This function checks if a button is pressed based on its sensor value and precision.
"""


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
    # Set the LEDs to an error state (blinking red)
    wumons_leds.fill(colour_from_rgb(255, 0, 0))  # Red
    wumons_leds.show()
    time.sleep(0.5)


"""
    :function waiting_leds_state: None
    :description: This function sets the LEDs to a waiting state by blinking blue and white.
"""


def waiting_leds_state():
    # Set the LEDs to a waiting state (solid blue)
    wumons_leds.fill(colour_from_rgb(0, 0, 255))  # Blue
    wumons_leds.show()


def initialized_leds_state():
    # Set the LEDs to an initialized state (solid green)
    wumons_leds.fill(colour_from_rgb(0, 255, 0))  # Green
    wumons_leds.show()


def set_mission_leds(red, green, blue):
    wumons_leds.fill(colour_from_rgb(red, green, blue))
    wumons_leds.show()
