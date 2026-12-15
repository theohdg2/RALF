# SPDX-FileCopyrightText: 2024 Philippe Fortemps
#
# SPDX-License-Identifier: MIT
#
# MicroPython uasyncio module
# MIT license; Copyright (c) 2024 Philippe Fortemps
#
# This code comes from MicroPython, and has not been run through black or pylint there.
# Altering these files significantly would make merging difficult, so we will not use
# pylint or black.
# pylint: skip-file
# fmt: off

import board
from wumons.button import DigitalButton, AnalogButton
from wumons.sensor import Sensor
from wumons.motor import Servo, DCMotor
from wumons.neopixel import NeoPixel
from wumons.music import Music


def help():
    print("With this python package, you can")
    print("* use buttons (Digital, Analog...); for more help, call wumons.button.help()")
    print("* use sensors (Digital, Analog...); for more help, call wumons.sensor.help()")
    print("* use sets of LEDs (NeoPixels); for more help, call wumons.neopixel.help()")
    print("* use motors (DC motors, servos...); for more help, call wumons.motor.help()")
    print("* make noise or music; for more help, call wumons.music.help()")

def open_i2c():
    from busio import I2C
    return I2C(board.GP17, board.GP16)
