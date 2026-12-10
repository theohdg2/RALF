"""Pilote calibré du servomoteur de la trappe."""
import pwmio


class Servo:
    BIG_SERVO_PULSE = [300, 1900]
    SMALL_SERVO_PULSE = [500, 2500]

    def __init__(self, pin, pulse_range):
        self.pin = pin
        self.pwm = pwmio.PWMOut(pin, duty_cycle=0, frequency=50)
        self._pulse_range = pulse_range
        self._driver = None
        self.angle = None

    def set_angle(self, angle=90):
        if type(angle) not in (int, float) or not 90 <= angle <= 180:
            raise ValueError("Angle de trappe attendu entre 90 et 180 degres")
        if self._driver is None:
            from adafruit_motor import servo
            self._driver = servo.Servo(self.pwm)
            self._driver.set_pulse_width_range(*self._pulse_range)
        self._driver.angle = angle
        self.angle = angle
