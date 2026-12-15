"""Commande de mission par trois rep?res sombres successifs."""
import time

from utils import (AvailableMusics, brightness_percent, error_leds_state, forward,
                   play_music, set_mission_leds, set_trapdoor_position, settings, stop)


class Intelligence:
    MISSION_SETTINGS = (
        "motor_power_before_release", "motor_power_during_release", "motor_power_after_release",
        "brightness_black_min_percent", "brightness_confirm_samples",
        "trapdoor_open_angle", "min_phase_interval_s",
    )

    def __init__(self, brightness_sensor):
        self.brightness_sensor = brightness_sensor
        for key in self.MISSION_SETTINGS:
            setattr(self, key, getattr(settings, key.upper()))
        self.sensor_read_interval_s = settings.SENSOR_READ_INTERVAL_S
        self.max_run_time_s = settings.MAX_RUN_TIME_S
        error = self._configuration_error(self.mission_settings())
        if error:
            raise ValueError(error)
        if not (self._in_range(self.sensor_read_interval_s, 0, 1)
                and self.sensor_read_interval_s > 0):
            raise ValueError("SENSOR_READ_INTERVAL_S : intervalle attendu dans ]0, 1]")
        if not (self._in_range(self.max_run_time_s, 0, float("inf"))
                and 0 < self.max_run_time_s < float("inf")):
            raise ValueError("MAX_RUN_TIME_S : duree finie strictement positive attendue")

    def mission_settings(self):
        return {key: getattr(self, key) for key in self.MISSION_SETTINGS}

    def update_mission_settings(self, values):
        if not isinstance(values, dict) or set(values) != set(self.MISSION_SETTINGS):
            return "Reglages de mission incomplets ou inconnus"
        error = self._configuration_error(values)
        if error:
            return error
        for key, value in values.items():
            setattr(self, key, value)
        return None

    @staticmethod
    def _in_range(value, minimum, maximum):
        return type(value) in (int, float) and minimum <= value <= maximum

    @classmethod
    def _configuration_error(cls, values):
        for key in cls.MISSION_SETTINGS[:3]:
            if not cls._in_range(values[key], 1, 100):
                return "{} : puissance attendue entre 1 et 100 %".format(key.upper())
        threshold = values["brightness_black_min_percent"]
        if not cls._in_range(threshold, 5, 100) or threshold == 100:
            return "BRIGHTNESS_BLACK_MIN_PERCENT : seuil attendu dans [5, 100["
        count = values["brightness_confirm_samples"]
        if type(count) is not int or count < 1:
            return "BRIGHTNESS_CONFIRM_SAMPLES : entier strictement positif attendu"
        if not cls._in_range(values["trapdoor_open_angle"], 90, 180):
            return "TRAPDOOR_OPEN_ANGLE : angle attendu entre 90 et 180 degres"
        interval = values["min_phase_interval_s"]
        if not cls._in_range(interval, 0, float("inf")) or interval == float("inf"):
            return "MIN_PHASE_INTERVAL_S : nombre fini positif ou nul attendu"
        return None

    def run_intelligence(self, sample_reporter=None, should_stop=None,
                         transition_reporter=None, start_reporter=None):
        phases = ("before_release", "during_release", "after_release")
        powers = (self.motor_power_before_release, self.motor_power_during_release,
                  self.motor_power_after_release)
        threshold = self.brightness_black_min_percent
        required = self.brightness_confirm_samples
        phase = confirmations = clear_count = 0
        ready = True
        started = time.monotonic()
        next_action_at = next_report_at = started
        try:
            if should_stop is not None and should_stop():
                return False
            if start_reporter is not None:
                start_reporter(phases[phase])
            set_mission_leds(255, 255, 0)
            forward(powers[phase])
            while True:
                if should_stop is not None and should_stop():
                    return False
                now = time.monotonic()
                if now - started >= self.max_run_time_s:
                    raise RuntimeError("Duree maximale de mission depassee")
                brightness = brightness_percent(self.brightness_sensor.get_value())
                if not self._in_range(brightness, 0, 100):
                    raise ValueError("Lecture de luminosite invalide")
                if not ready:
                    clear_count = clear_count + 1 if brightness <= threshold - 5 else 0
                    ready = clear_count >= required
                margin = brightness - threshold
                confirmations = min(confirmations + 1, required) if ready and margin > 0 else 0
                remaining = max(0, next_action_at - now)
                if sample_reporter is not None and now >= next_report_at:
                    sample_reporter(phases[phase], brightness, threshold, margin,
                                    confirmations, required, remaining)
                    next_report_at = now + 0.125
                if confirmations >= required and remaining == 0:
                    marker = phase + 1
                    if marker == 3:
                        stop()
                    else:
                        angle = self.trapdoor_open_angle if marker == 1 else 90
                        positioned = self._position_trapdoor(angle, should_stop)
                        if not positioned:
                            if should_stop is not None and should_stop():
                                return False
                            raise RuntimeError("Impossible de positionner la trappe")
                        phase += 1
                        forward(powers[phase])
                        set_mission_leds(*((180, 0, 255) if marker == 1 else (255, 255, 255)))
                        next_action_at = time.monotonic() + self.min_phase_interval_s
                        ready = False
                        confirmations = clear_count = 0
                    print("Repere {} : luminosite uniquement".format(marker))
                    if transition_reporter is not None:
                        transition_reporter(marker, "luminosite uniquement", margin)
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

    @staticmethod
    def _position_trapdoor(angle, should_stop):
        return set_trapdoor_position(angle, should_stop=should_stop)
