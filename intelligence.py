"""Intelligence de descente R.A.L.F. entre trois repères sur le câble."""

import time
from sensor_comparison import SensorComparison

from utils import (
    AvailableMusics,
    DFRobot_URM09,
    Sensor,
    error_leds_state,
    forward,
    play_music,
    set_mission_leds,
    set_trapdoor_position,
    settings,
    stop,
)


class Intelligence:
    MISSION_SETTINGS = (
        "start_propagation_height", "end_propagation_height", "stop_propagation_height",
        "motor_power_before_release", "motor_power_during_release", "motor_power_after_release",
        "start_trigger_mode", "end_trigger_mode", "stop_trigger_mode",
        "security_leeway", "brightness_detection_window", "stop_brightness_detection_window",
        "brightness_drop_detection", "stop_brightness_change_percent", "brightness_confirm_samples",
        "motor_power_arming", "arming_end_offset_cm", "start_validation_timeout_s",
        "tape_order", "brightness_rise_detection", "sensor_below_cable_cm", "start_height_check",
        "brightness_white_max_percent",
    )

    BEFORE_RELEASE = 0
    DURING_RELEASE = 1
    AFTER_RELEASE = 2

    def __init__(self, distance_sensor, brightness_sensor):
        self.distance_sensor = distance_sensor
        self.brightness_sensor = brightness_sensor

        self.start_propagation_height = settings.START_PROPAGATION_HEIGHT
        self.end_propagation_height = settings.END_PROPAGATION_HEIGHT
        self.stop_propagation_height = settings.STOP_PROPAGATION_HEIGHT
        self.security_leeway = settings.SECURITY_LEEWAY
        self.sensor_below_cable_cm = getattr(settings, "SENSOR_BELOW_CABLE_CM", 0)

        self.motor_power_before_release = settings.MOTOR_POWER_BEFORE_RELEASE
        self.motor_power_during_release = settings.MOTOR_POWER_DURING_RELEASE
        self.motor_power_after_release = settings.MOTOR_POWER_AFTER_RELEASE

        self.brightness_drop_detection = settings.BRIGHTNESS_DROP_DETECTION
        self.brightness_rise_detection = getattr(settings, "BRIGHTNESS_RISE_DETECTION", 20)
        self.tape_order = getattr(settings, "TAPE_ORDER", "white_only")
        self.brightness_white_max_percent = getattr(settings, "BRIGHTNESS_WHITE_MAX_PERCENT", 15)
        self.stop_brightness_change_percent = settings.STOP_BRIGHTNESS_CHANGE_PERCENT
        self.stop_detection_mode = settings.STOP_DETECTION_MODE
        self.start_trigger_mode = getattr(settings, "START_TRIGGER_MODE", "both")
        self.end_trigger_mode = getattr(settings, "END_TRIGGER_MODE", "both")
        self.stop_trigger_mode = getattr(settings, "STOP_TRIGGER_MODE", None)
        if self.stop_trigger_mode is None:
            self.stop_trigger_mode = "distance" if self.stop_detection_mode == "DISTANCE_ONLY" else "both"
        self.max_invalid_readings = settings.MAX_INVALID_READINGS
        self.distance_samples = settings.DISTANCE_SAMPLES
        self.max_height_change_cm_per_reading = settings.MAX_HEIGHT_CHANGE_CM_PER_READING
        self.max_median_jump_cm = settings.MAX_MEDIAN_JUMP_CM
        self.brightness_samples = settings.BRIGHTNESS_SAMPLES
        self.brightness_confirm_samples = settings.BRIGHTNESS_CONFIRM_SAMPLES
        self.min_brightness_samples = settings.MIN_BRIGHTNESS_SAMPLES
        self.brightness_detection_window = settings.BRIGHTNESS_DETECTION_WINDOW
        self.stop_brightness_detection_window = getattr(
            settings, "STOP_BRIGHTNESS_DETECTION_WINDOW", self.brightness_detection_window)
        self.trapdoor_open_angle = settings.TRAPDOOR_OPEN_ANGLE
        self.sensor_read_interval_s = settings.SENSOR_READ_INTERVAL_S
        self.motor_power_arming = getattr(settings, "MOTOR_POWER_ARMING", self.motor_power_before_release)
        self.arming_end_offset_cm = getattr(settings, "ARMING_END_OFFSET_CM", 0)
        self.max_run_time_s = settings.MAX_RUN_TIME_S
        self.start_validation_timeout_s = getattr(settings, "START_VALIDATION_TIMEOUT_S", 1)
        height_check = getattr(settings, "START_HEIGHT_CHECK", 1)
        if type(height_check) is not int or height_check not in (0, 1):
            raise ValueError("START_HEIGHT_CHECK doit valoir 0 ou 1")
        self.start_height_check = bool(height_check)

        error = self._configuration_error()
        if error is not None:
            raise ValueError("Configuration invalide - " + error)

    def mission_settings(self):
        return {key: getattr(self, key) for key in self.MISSION_SETTINGS}

    def update_mission_settings(self, values):
        """Applique les reglages ensemble, ou conserve les precedents."""
        if not isinstance(values, dict):
            return "Reglages de mission incomplets ou inconnus"
        keys = set(values)
        expected = set(self.MISSION_SETTINGS)
        optional = {"start_height_check", "brightness_white_max_percent"}
        if not (expected - optional <= keys <= expected):
            return "Reglages de mission incomplets ou inconnus"
        if type(values.get("start_height_check", self.start_height_check)) is not bool:
            return "START_HEIGHT_CHECK doit etre un booleen"
        for key in self.MISSION_SETTINGS[3:6] + ("motor_power_arming",):
            if not self._number_in_range(values[key], 1, 100):
                return "{} : puissance attendue entre 1 et 100 %".format(key.upper())
        previous = self.mission_settings()
        error = None
        try:
            for key, value in values.items():
                setattr(self, key, value)
            error = self._configuration_error()
        except Exception:
            error = "Validation des reglages impossible"
            raise
        finally:
            if error is not None:
                for key, value in previous.items():
                    setattr(self, key, value)
        return error

    @staticmethod
    def _number_in_range(value, minimum, maximum, min_inclusive=True):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        if min_inclusive:
            return minimum <= value <= maximum
        return minimum < value <= maximum

    def _configuration_error(self):
        for key in ("STOP_PROPAGATION_HEIGHT", "END_PROPAGATION_HEIGHT",
                    "START_PROPAGATION_HEIGHT"):
            value = getattr(self, key.lower())
            if not self._number_in_range(value, 0, 320, False):
                return "{} = {!r}, hauteur attendue dans ]0, 320] cm".format(key, value)

        if not (self.stop_propagation_height < self.end_propagation_height
                < self.start_propagation_height):
            return ("ordre attendu STOP_PROPAGATION_HEIGHT ({}) < END_PROPAGATION_HEIGHT ({}) "
                    "< START_PROPAGATION_HEIGHT ({})").format(
                        self.stop_propagation_height, self.end_propagation_height,
                        self.start_propagation_height)
        if (any(mode != "light" for mode in
                (self.start_trigger_mode, self.end_trigger_mode, self.stop_trigger_mode))
                and not isinstance(self.distance_sensor, DFRobot_URM09)):
            return "capteur de hauteur = {!r}, DFRobot_URM09 attendu".format(self.distance_sensor)
        if not isinstance(self.brightness_sensor, Sensor):
            return "capteur de luminosite = {!r}, Sensor attendu".format(self.brightness_sensor)

        for key, minimum, maximum, inclusive in (
            ("MOTOR_POWER_ARMING", 0, 100, False),
            ("ARMING_END_OFFSET_CM", 0, 320, True),
            ("MOTOR_POWER_BEFORE_RELEASE", 0, 100, False),
            ("MOTOR_POWER_DURING_RELEASE", 0, 100, False),
            ("MOTOR_POWER_AFTER_RELEASE", 0, 100, False),
            ("SENSOR_BELOW_CABLE_CM", 0, 320, True),
            ("SECURITY_LEEWAY", 0, 10, False),
            ("BRIGHTNESS_DETECTION_WINDOW", 0, 10, False),
            ("STOP_BRIGHTNESS_DETECTION_WINDOW", 0, 10, False),
            ("BRIGHTNESS_RISE_DETECTION", 0, 100, False),
            ("BRIGHTNESS_DROP_DETECTION", 0, 100, False),
            ("BRIGHTNESS_WHITE_MAX_PERCENT", 0, 95, True),
            ("STOP_BRIGHTNESS_CHANGE_PERCENT", 0, 100, False),
            ("MAX_HEIGHT_CHANGE_CM_PER_READING", 0, 320, False),
            ("TRAPDOOR_OPEN_ANGLE", 90, 180, True),
            ("SENSOR_READ_INTERVAL_S", 0, 1, False),
            ("MAX_RUN_TIME_S", 0, 3600, False),
            ("START_VALIDATION_TIMEOUT_S", 0, 10, False),
        ):
            value = getattr(self, key.lower())
            if not self._number_in_range(value, minimum, maximum, inclusive):
                return "{} = {!r}, nombre attendu dans {}{}, {}]".format(
                    key, value, "[" if inclusive else "]", minimum, maximum)

        if self.stop_propagation_height < self.sensor_below_cable_cm:
            return ("STOP_PROPAGATION_HEIGHT ({}) doit etre >= SENSOR_BELOW_CABLE_CM ({})"
                    .format(self.stop_propagation_height, self.sensor_below_cable_cm))
        if self.arming_end_offset_cm and not (
                self.brightness_detection_window <= self.arming_end_offset_cm
                <= 320 - self.start_propagation_height):
            return "ARMING_END_OFFSET_CM doit placer la fin de l'armement entre la fenetre et 320 cm"
        if self.tape_order not in ("white_only", "white_black", "black_white", "contrast"):
            return "TAPE_ORDER doit valoir white_only, white_black, black_white ou contrast"
        for key in ("START_TRIGGER_MODE", "END_TRIGGER_MODE", "STOP_TRIGGER_MODE"):
            value = getattr(self, key.lower())
            if value not in ("distance", "both", "light", "dual"):
                return "{} = {!r}, choix attendus distance, both, light ou dual".format(key, value)
        if ("dual" in (self.start_trigger_mode, self.end_trigger_mode)
                and self.security_leeway > self.brightness_detection_window):
            return ("SECURITY_LEEWAY ({}) doit etre <= BRIGHTNESS_DETECTION_WINDOW ({}) "
                    "pour valider les deux capteurs").format(
                        self.security_leeway, self.brightness_detection_window)

        if self.stop_detection_mode not in ("DISTANCE_ONLY", "CONTRAST_OR_DISTANCE"):
            return ("STOP_DETECTION_MODE = {!r}, choix attendus DISTANCE_ONLY ou "
                    "CONTRAST_OR_DISTANCE").format(self.stop_detection_mode)

        for upper, lower, lower_window_key in (
            ("START_PROPAGATION_HEIGHT", "END_PROPAGATION_HEIGHT", "BRIGHTNESS_DETECTION_WINDOW"),
            ("END_PROPAGATION_HEIGHT", "STOP_PROPAGATION_HEIGHT", "STOP_BRIGHTNESS_DETECTION_WINDOW"),
        ):
            upper_value = getattr(self, upper.lower())
            lower_value = getattr(self, lower.lower())
            lower_window = getattr(self, lower_window_key.lower())
            if upper_value - lower_value <= self.brightness_detection_window + lower_window:
                return ("{} ({}) - {} ({}) doit depasser BRIGHTNESS_DETECTION_WINDOW ({}) "
                        "+ {} ({}) pour separer les fenetres").format(
                            upper, upper_value, lower, lower_value,
                            self.brightness_detection_window, lower_window_key, lower_window)

        for key, minimum in (("MAX_INVALID_READINGS", 1), ("BRIGHTNESS_SAMPLES", 2),
                             ("MIN_BRIGHTNESS_SAMPLES", 1), ("BRIGHTNESS_CONFIRM_SAMPLES", 1)):
            value = getattr(self, key.lower())
            if type(value) is not int or value < minimum:
                return "{} = {!r}, entier >= {} attendu".format(key, value, minimum)

        if self.distance_samples != 3:
            return "DISTANCE_SAMPLES = {!r}, 3 attendu pour la mediane".format(self.distance_samples)
        if not self._number_in_range(self.max_median_jump_cm,
                                     self.max_height_change_cm_per_reading, 320):
            return ("MAX_MEDIAN_JUMP_CM = {!r}, nombre attendu entre "
                    "MAX_HEIGHT_CHANGE_CM_PER_READING ({}) et 320 cm").format(
                        self.max_median_jump_cm, self.max_height_change_cm_per_reading)
        if self.min_brightness_samples > self.brightness_samples:
            return ("MIN_BRIGHTNESS_SAMPLES ({}) doit etre <= BRIGHTNESS_SAMPLES ({})").format(
                self.min_brightness_samples, self.brightness_samples)
        return None

    @staticmethod
    def _valid_height(height):
        return isinstance(height, (int, float)) and not isinstance(height, bool) and 0 <= height <= 320

    def height_on_cable(self, sensor_distance):
        if not self._valid_height(sensor_distance):
            # Conserver les codes d'invalidite sans les convertir en hauteur.
            return None
        return sensor_distance + self.sensor_below_cable_cm

    @staticmethod
    def _valid_brightness(brightness):
        return isinstance(brightness, (int, float)) and not isinstance(brightness, bool) and 0 <= brightness <= 100

    def _black_threshold(self, reference):
        return max(50, reference * (1 + self.brightness_rise_detection / 100))

    def _white_threshold(self, reference):
        return max(15, reference * (1 - self.brightness_drop_detection / 100))

    def _read_brightness(self):
        return self.brightness_sensor.get_value() * 100 / 65535

    def _run_start_actions(self, should_stop=None):
        print("Premier repere : ouverture de la trappe.")
        if should_stop is None:
            positioned = set_trapdoor_position(self.trapdoor_open_angle)
        else:
            positioned = set_trapdoor_position(self.trapdoor_open_angle, should_stop=should_stop)
            if not positioned and should_stop():
                return False
        if not positioned:
            raise RuntimeError("Impossible d'ouvrir la trappe")
        forward(self.motor_power_during_release)
        set_mission_leds(180, 0, 255)  # Violet

    def _run_end_actions(self, should_stop=None):
        print("Deuxieme repere : fermeture de la trappe, descente maintenue.")
        if should_stop is None:
            positioned = set_trapdoor_position(90)
        else:
            positioned = set_trapdoor_position(90, should_stop=should_stop)
            if not positioned and should_stop():
                return False
        if not positioned:
            raise RuntimeError("Impossible de fermer la trappe")
        forward(self.motor_power_after_release)
        set_mission_leds(255, 255, 255)  # Blanc

    @staticmethod
    def _run_stop_actions():
        print("Troisieme repere / hauteur d'arret : moteur a l'arret.")
        stop()
        play_music(AvailableMusics.BIRTHDAY)

    @staticmethod
    def _run_emergency_actions(message, samples, jump=None):
        stop()
        print("ARRET DE SECURITE :", message)
        if jump is not None:
            previous, current, limit = jump
            difference = current - previous
            if previous:
                print("Variation de hauteur : {:+.2f} %".format(100 * difference / previous))
            else:
                print("Variation de hauteur : indeterminee (reference a 0 cm)")
            print("Medianes : {} -> {} cm ; ecart : {:+g} cm ; limite : {} cm".format(
                previous, current, difference, limit))
        print("Dernieres lectures (hauteur du cable en cm, luminosite en %) :", samples)
        set_trapdoor_position(90)  # position de sécurité pour le transport
        error_leds_state()
        for i in range(3):
            play_music(AvailableMusics.INIT_ERROR)
            time.sleep(0.5)

    def run_intelligence(self, sample_reporter=None, should_stop=None, transition_reporter=None,
                         start_reporter=None, start_refusal_reporter=None,
                         comparison_driver=None, comparison_reporter=None):
        """Retourne True en fin de mission, False en urgence, None si le départ est refusé.

        Le moteur et la trappe sont remis à leur état sûr par le bloc finally,
        même si une lecture ou un actionneur lève une exception.
        """
        phase = self.BEFORE_RELEASE
        distance_history = []
        recent_samples = []
        brightness_history = []
        brightness_reference = None
        clearance_reference = None
        white_clearance = False
        clearance_samples = 0
        last_median_height = None
        consecutive_invalid = 0
        brightness_confirmations = 0
        first_band_confirmed = False
        white_only = self.tape_order == "white_only"
        sequence_enabled = self.tape_order in ("white_black", "black_white")
        trigger_modes = (self.start_trigger_mode, self.end_trigger_mode, self.stop_trigger_mode)
        comparison = None
        if comparison_driver in ("distance", "light"):
            comparison = SensorComparison(comparison_driver, self)
            trigger_modes = (comparison_driver,) * len(trigger_modes)
        try:
            # La zone du premier repère commence au bord haut de la fenêtre.
            if self.start_height_check and trigger_modes[0] != "light":
                arming_height = self.start_propagation_height + self.brightness_detection_window
                deadline = time.monotonic() + self.start_validation_timeout_s
                height = None
                while time.monotonic() < deadline:
                    if should_stop is not None and should_stop():
                        return False
                    height = self.height_on_cable(self.distance_sensor.get_distance())
                    if height is None or height <= arming_height:
                        distance_history.clear()
                    else:
                        if (distance_history and abs(height - distance_history[-1])
                                > self.max_height_change_cm_per_reading):
                            distance_history.clear()
                        distance_history.append(height)
                        if len(distance_history) == self.distance_samples:
                            break
                    time.sleep(max(self.sensor_read_interval_s, 0.05))
                else:
                    print("Depart refuse : hauteur au-dessus de {} cm non confirmee ; derniere lecture {} cm."
                          .format(arming_height, height))
                    if start_refusal_reporter is not None:
                        start_refusal_reporter(arming_height, height)
                    return None
                last_median_height = sorted(distance_history)[1]
            start_time = time.monotonic()
            next_report_at = start_time
            set_mission_leds(255, 255, 0)  # Jaune
            if should_stop is not None and should_stop():
                return False
            arming_end_height = self.start_propagation_height + self.arming_end_offset_cm
            arming = bool(self.arming_end_offset_cm and last_median_height is not None
                          and last_median_height > arming_end_height)
            if start_reporter is not None:
                start_reporter("arming" if arming else "before_release")
            forward(self.motor_power_arming if arming else self.motor_power_before_release)
            while True:
                if should_stop is not None and should_stop():
                    return False
                if time.monotonic() - start_time >= self.max_run_time_s:
                    self._run_emergency_actions("duree maximale depassee", recent_samples)
                    return False

                time.sleep(self.sensor_read_interval_s)
                trigger_mode = trigger_modes[phase]
                light_only = trigger_mode == "light"
                final_phase = phase == self.AFTER_RELEASE
                current_height = None if light_only else self.height_on_cable(self.distance_sensor.get_distance())
                if light_only and comparison is not None:
                    try:
                        current_height = self.height_on_cable(self.distance_sensor.get_distance())
                    except (OSError, RuntimeError, ValueError):
                        current_height = None
                try:
                    current_brightness = self._read_brightness()
                except (OSError, RuntimeError, ValueError):
                    if comparison is None or light_only:
                        raise
                    current_brightness = None
                recent_samples.append((current_height, None if current_brightness is None
                                       else round(current_brightness, 2)))
                if len(recent_samples) > 3:
                    recent_samples.pop(0)

                light_calibrating = False
                if white_clearance:
                    # Interdit une nouvelle confirmation avant d'avoir quitté le repère.
                    if (self._valid_brightness(current_brightness)
                            and current_brightness >= self.brightness_white_max_percent + 5):
                        clearance_samples += 1
                    else:
                        clearance_samples = 0
                    if clearance_samples >= self.brightness_confirm_samples:
                        white_clearance = False
                        clearance_samples = 0
                if light_only:
                    median_height = distance_threshold = window_low = window_high = None
                    in_zone = None
                    distance_triggered = False
                    if comparison is not None:
                        elapsed_ms = round((time.monotonic() - start_time) * 1000)
                        median_height = comparison.passive_median(current_height, self)
                        comparison.observe(median_height, current_brightness, elapsed_ms, self)
                    if clearance_reference is not None:
                        # Wait for the cable between markers before calibrating again.
                        if self._valid_brightness(current_brightness) and (
                                current_brightness < self._black_threshold(clearance_reference)):
                            clearance_samples += 1
                        else:
                            clearance_samples = 0
                        if clearance_samples < self.brightness_confirm_samples:
                            if comparison is None:
                                continue
                            light_calibrating = True
                        else:
                            clearance_reference = None
                            clearance_samples = 0
                    if (not white_only and not light_calibrating and brightness_reference is None
                            and self._valid_brightness(current_brightness)):
                        brightness_history.append(current_brightness)
                        if len(brightness_history) >= self.min_brightness_samples:
                            brightness_reference = sum(brightness_history) / len(brightness_history)
                        if comparison is None:
                            continue
                        light_calibrating = True
                else:
                    if current_height is None:
                        if comparison is not None:
                            comparison.observe(None, current_brightness, 0, self)
                        consecutive_invalid += 1
                        distance_history.clear()
                        brightness_confirmations = 0
                        first_band_confirmed = False
                        if consecutive_invalid >= self.max_invalid_readings:
                            self._run_emergency_actions("mesures ultrasoniques invalides", recent_samples)
                            return False
                        continue

                    distance_history.append(current_height)
                    if len(distance_history) > self.distance_samples:
                        distance_history.pop(0)
                    if len(distance_history) < self.distance_samples:
                        continue

                    median_height = sorted(distance_history)[1]
                    if last_median_height is not None:
                        # Plafond absolu : après plusieurs échecs, un saut aberrant
                        # ne doit pas devenir arbitrairement acceptable.
                        allowed_change = min(
                            self.max_height_change_cm_per_reading * (consecutive_invalid + 1),
                            self.max_median_jump_cm,
                        )
                        if abs(median_height - last_median_height) > allowed_change:
                            if comparison is not None:
                                comparison.observe(None, current_brightness, 0, self)
                            consecutive_invalid += 1
                            distance_history.clear()
                            brightness_confirmations = 0
                            first_band_confirmed = False
                            if consecutive_invalid >= self.max_invalid_readings:
                                self._run_emergency_actions(
                                    "variation de distance incoherente", recent_samples,
                                    (last_median_height, median_height, allowed_change),
                                )
                                return False
                            continue

                    last_median_height = median_height
                    consecutive_invalid = 0
                    if comparison is not None:
                        elapsed_ms = round((time.monotonic() - start_time) * 1000)
                        comparison.observe(median_height, current_brightness, elapsed_ms, self)
                    if arming and median_height <= arming_end_height:
                        if should_stop is not None and should_stop():
                            return False
                        arming = False
                        forward(self.motor_power_before_release)
                        if transition_reporter is not None:
                            transition_reporter(0, "hauteur de fin d'armement",
                                                median_height - arming_end_height, None)

                    window = self.brightness_detection_window
                    if phase == self.BEFORE_RELEASE:
                        target = self.start_propagation_height
                        can_calibrate = median_height > target + max(self.security_leeway, window)
                    elif phase == self.DURING_RELEASE:
                        target = self.end_propagation_height
                        can_calibrate = (self.start_propagation_height - self.security_leeway
                                         > median_height > target + max(self.security_leeway, window))
                    else:
                        target = self.stop_propagation_height
                        window = self.stop_brightness_detection_window
                        can_calibrate = (self.end_propagation_height - self.security_leeway
                                         > median_height > target + max(self.security_leeway, window))

                    # Référence adaptée à chaque phase, sans hypothèse sur la lumière ambiante.
                    if (not white_only and brightness_reference is None
                            and self._valid_brightness(current_brightness)):
                        if can_calibrate:
                            brightness_history.append(current_brightness)
                            if len(brightness_history) > self.brightness_samples:
                                brightness_history.pop(0)
                        elif len(brightness_history) >= self.min_brightness_samples:
                            brightness_reference = sum(brightness_history) / len(brightness_history)

                    window_low = target - window
                    window_high = target + window
                    in_zone = window_low <= median_height <= window_high
                    distance_threshold = target if final_phase else target - self.security_leeway
                    distance_triggered = median_height <= distance_threshold

                optical_enabled = trigger_mode != "distance"
                optical_threshold = None
                optical_value = current_brightness
                optical_margin = None
                expected_band = None
                if white_only and optical_enabled:
                    expected_band = "white"
                    optical_threshold = self.brightness_white_max_percent
                    if self._valid_brightness(current_brightness):
                        optical_margin = optical_threshold - optical_value
                elif sequence_enabled and optical_enabled:
                    white_expected = (self.tape_order == "white_black") != first_band_confirmed
                    expected_band = "white" if white_expected else "black"
                if (optical_enabled and not light_calibrating and brightness_reference is not None
                        and self._valid_brightness(current_brightness)):
                    if expected_band == "white":
                        optical_threshold = self._white_threshold(brightness_reference)
                        optical_margin = optical_threshold - optical_value
                    elif expected_band == "black":
                        optical_threshold = self._black_threshold(brightness_reference)
                        optical_margin = optical_value - optical_threshold
                    elif not sequence_enabled and final_phase and brightness_reference > 0:
                        optical_value = abs(current_brightness - brightness_reference)
                        optical_threshold = brightness_reference * self.stop_brightness_change_percent / 100
                        optical_margin = optical_value - optical_threshold
                    elif not sequence_enabled and not final_phase:
                        optical_threshold = self._black_threshold(brightness_reference)
                        optical_margin = optical_value - optical_threshold

                if white_clearance or (not light_only and not in_zone) or optical_margin is None:
                    first_band_confirmed = False
                    brightness_confirmations = 0
                elif optical_margin >= 0:
                    brightness_confirmations += 1
                else:
                    brightness_confirmations = 0
                    if light_only and first_band_confirmed and (
                            self._white_threshold(brightness_reference)
                            < current_brightness < self._black_threshold(brightness_reference)):
                        first_band_confirmed = False
                brightness_triggered = brightness_confirmations >= self.brightness_confirm_samples
                if sequence_enabled and brightness_triggered and not first_band_confirmed:
                    first_band_confirmed = True
                    brightness_confirmations = 0
                    brightness_triggered = False

                if sample_reporter is not None:
                    now = time.monotonic()
                    if now >= next_report_at:
                        sample_reference = brightness_reference
                        confirmations = brightness_confirmations
                        if comparison is not None:
                            observed = comparison.markers[phase]
                            if light_only:
                                distance_threshold = observed.threshold
                                window_low, window_high = observed.lower, observed.upper
                                in_zone = (None if median_height is None else
                                           window_low <= median_height <= window_high)
                            else:
                                optical_enabled = True
                                sample_reference = observed.reference
                                optical_threshold = observed.optical_threshold
                                optical_margin = observed.optical_margin
                                expected_band = observed.expected_band
                                confirmations = observed.confirmations
                        sample_reporter(
                            0 if arming else phase + 1, current_height, median_height,
                            arming_end_height if arming else distance_threshold,
                            window_low, window_high, in_zone, current_brightness,
                            sample_reference, optical_enabled, optical_value, optical_threshold,
                            optical_margin, confirmations, self.brightness_confirm_samples,
                            expected_band,
                        )
                        next_report_at = now + 0.125

                dual_fallback = (trigger_mode == "dual" and distance_triggered
                                 and median_height < window_low)
                if comparison is not None:
                    phase_triggered = brightness_triggered if light_only else distance_triggered
                elif trigger_mode == "dual":
                    phase_triggered = distance_triggered and (brightness_triggered or dual_fallback)
                else:
                    phase_triggered = distance_triggered or brightness_triggered
                if not phase_triggered:
                    continue
                if comparison is not None:
                    comparison.markers[phase].action(elapsed_ms)

                if dual_fallback:
                    source = "secours ultrasons : validation optique absente"
                elif distance_triggered and brightness_triggered:
                    source = "ultrasons et luminosite"
                elif distance_triggered:
                    source = "ultrasons uniquement"
                else:
                    source = "luminosite uniquement"
                print("Declenchement du repere {} : {}".format(phase + 1, source))
                if transition_reporter is not None:
                    distance_delta = None if light_only else median_height - distance_threshold
                    transition_reporter(phase + 1, source, distance_delta, optical_margin)

                if not final_phase:
                    next_is_light_only = trigger_modes[phase + 1] == "light"
                    if white_only and (brightness_triggered or next_is_light_only):
                        white_clearance = True
                    elif brightness_triggered and next_is_light_only:
                        clearance_reference = brightness_reference

                if phase == self.BEFORE_RELEASE:
                    if should_stop is None:
                        self._run_start_actions()
                    elif self._run_start_actions(should_stop) is False:
                        return False
                    phase = self.DURING_RELEASE
                elif phase == self.DURING_RELEASE:
                    if should_stop is None:
                        self._run_end_actions()
                    elif self._run_end_actions(should_stop) is False:
                        return False
                    phase = self.AFTER_RELEASE
                else:
                    self._run_stop_actions()
                    return True

                if light_only or trigger_modes[phase] == "light":
                    distance_history.clear()
                    last_median_height = None
                brightness_history.clear()
                brightness_reference = None
                first_band_confirmed = False
                brightness_confirmations = 0
                consecutive_invalid = 0
        except Exception as exc:
            self._run_emergency_actions(str(exc), recent_samples)
            return False
        finally:
            stop()
            try:
                set_trapdoor_position(90)  # position de sécurité pour le transport
            except Exception as exc:
                print("Echec fermeture de securite de la trappe :", exc)
            if comparison is not None and comparison_reporter is not None:
                comparison_reporter(comparison.summary())
