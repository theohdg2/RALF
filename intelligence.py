"""Commande de mission par trois repères sombres successifs."""
import time

import settings
from utils import (AvailableMusics, brightness_percent, error_leds_state, forward,
                   play_music, set_mission_leds, set_trapdoor_position, stop)


class Intelligence:
    def __init__(self, brightness_sensor):
        self.brightness_sensor = brightness_sensor
        self.motor_power_before_release = settings.MOTOR_POWER_BEFORE_RELEASE
        self.motor_power_during_release = settings.MOTOR_POWER_DURING_RELEASE
        self.motor_power_after_release = settings.MOTOR_POWER_AFTER_RELEASE
        self.brightness_black_min_percent = settings.BRIGHTNESS_BLACK_MIN_PERCENT
        self.brightness_confirm_samples = settings.BRIGHTNESS_CONFIRM_SAMPLES
        self.trapdoor_open_angle = settings.TRAPDOOR_OPEN_ANGLE
        self.min_phase_interval_s = settings.MIN_PHASE_INTERVAL_S
        self.sensor_read_interval_s = settings.SENSOR_READ_INTERVAL_S

        self._validate_settings()

        interval = self.sensor_read_interval_s
        if type(interval) not in (int, float) or not 0 < interval <= 1:
            raise ValueError("SENSOR_READ_INTERVAL_S : intervalle attendu dans ]0, 1]")

    def _validate_settings(self):
        power_before = self.motor_power_before_release
        if type(power_before) not in (int, float) or not 1 <= power_before <= 100:
            raise ValueError("MOTOR_POWER_BEFORE_RELEASE : puissance attendue entre 1 et 100 %")

        power_during = self.motor_power_during_release
        if type(power_during) not in (int, float) or not 1 <= power_during <= 100:
            raise ValueError("MOTOR_POWER_DURING_RELEASE : puissance attendue entre 1 et 100 %")

        power_after = self.motor_power_after_release
        if type(power_after) not in (int, float) or not 1 <= power_after <= 100:
            raise ValueError("MOTOR_POWER_AFTER_RELEASE : puissance attendue entre 1 et 100 %")

        threshold = self.brightness_black_min_percent
        if type(threshold) not in (int, float) or not 5 <= threshold < 100:
            raise ValueError("BRIGHTNESS_BLACK_MIN_PERCENT : seuil attendu dans [5, 100[")

        count = self.brightness_confirm_samples
        if type(count) is not int or count < 1:
            raise ValueError("BRIGHTNESS_CONFIRM_SAMPLES : entier strictement positif attendu")

        angle = self.trapdoor_open_angle
        if type(angle) not in (int, float) or not 90 <= angle <= 180:
            raise ValueError("TRAPDOOR_OPEN_ANGLE : angle attendu entre 90 et 180 degres")

        interval = self.min_phase_interval_s
        if type(interval) not in (int, float) or not 0 <= interval < float("inf"):
            raise ValueError("MIN_PHASE_INTERVAL_S : nombre fini positif ou nul attendu")

    def run_intelligence(self):
        powers = (self.motor_power_before_release, self.motor_power_during_release,
                  self.motor_power_after_release)
        threshold = self.brightness_black_min_percent
        required = self.brightness_confirm_samples
        phase = confirmations = clear_count = 0
        ready = True
        next_action_at = time.monotonic()
        try:
            set_mission_leds(255, 255, 0)
            forward(powers[phase])
            while True:
                now = time.monotonic()
                brightness = brightness_percent(self.brightness_sensor.get_value())
                if type(brightness) not in (int, float) or not 0 <= brightness <= 100:
                    raise ValueError("Lecture de luminosite invalide")
                if not ready:
                    clear_count = clear_count + 1 if brightness <= threshold - 5 else 0
                    ready = clear_count >= required
                if ready and brightness > threshold:
                    confirmations = min(confirmations + 1, required)
                else:
                    confirmations = 0
                if confirmations >= required and now >= next_action_at:
                    marker = phase + 1
                    if marker == 3:
                        stop()
                    else:
                        angle = self.trapdoor_open_angle if marker == 1 else 90
                        if not set_trapdoor_position(angle):
                            raise RuntimeError("Impossible de positionner la trappe")
                        phase += 1
                        forward(powers[phase])
                        if marker == 1:
                            set_mission_leds(180, 0, 255)
                        else:
                            set_mission_leds(255, 255, 255)
                        next_action_at = time.monotonic() + self.min_phase_interval_s
                        ready = False
                        confirmations = clear_count = 0
                    print("Repere {} : luminosite uniquement".format(marker))
                    if marker == 3:
                        play_music(AvailableMusics.BIRTHDAY)
                        return True
                time.sleep(self.sensor_read_interval_s)
        except Exception as exc:
            stop()
            print("ARRET DE SECURITE :", exc)
            error_leds_state()
            return False
        finally:
            stop()
            try:
                set_trapdoor_position(90)
            except Exception as exc:
                print("Echec fermeture de securite de la trappe :", exc)
