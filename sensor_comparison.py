"""Observation des critères dual pendant un parcours piloté par un seul capteur."""


class MarkerComparison:
    def __init__(self, number, target, width, leeway, previous_ceiling):
        self.number = number
        self.lower = target - width
        self.upper = target + width
        self.threshold = target if number == 3 else target - leeway
        self.calibration_floor = target + max(width, leeway)
        self.calibration_ceiling = previous_ceiling
        self.history = []
        self.reference = None
        self.first_band = False
        self.confirmations = 0
        self.optical_ready = False
        self.distance_ready = False
        self.dual_evaluable = False
        self.optical_ms = None
        self.distance_ms = None
        self.dual_ms = None
        self.dual_fallback_ms = None
        self.action_ms = None
        self.dual_at_action = None
        self.optical_threshold = None
        self.optical_margin = None
        self.expected_band = None

    def observe(self, median, brightness, elapsed, engine, optical_blocked=False):
        self.distance_ready = median is not None and median <= self.threshold
        if self.distance_ready and self.distance_ms is None:
            self.distance_ms = elapsed
        self.optical_ready = False
        self.optical_threshold = self.optical_margin = None
        self.expected_band = None
        self.dual_evaluable = False
        if median is None:
            self.first_band = False
            self.confirmations = 0
            return

        valid_light = engine._valid_brightness(brightness)
        white_only = engine.tape_order == "white_only"
        if not white_only and self.reference is None and valid_light:
            if self.calibration_floor < median < self.calibration_ceiling:
                self.history.append(brightness)
                if len(self.history) > engine.brightness_samples:
                    self.history.pop(0)
            elif len(self.history) >= engine.min_brightness_samples:
                self.reference = sum(self.history) / len(self.history)

        if white_only and valid_light:
            self.dual_evaluable = True
            self.expected_band = "white"
            self.optical_threshold = engine.brightness_white_max_percent
            self.optical_margin = self.optical_threshold - brightness
        elif self.reference is not None and valid_light:
            self.dual_evaluable = True
            if engine.tape_order == "contrast":
                if self.number == 3 and self.reference > 0:
                    self.optical_threshold = self.reference * engine.stop_brightness_change_percent / 100
                    self.optical_margin = abs(brightness - self.reference) - self.optical_threshold
                elif self.number != 3:
                    self.optical_threshold = engine._black_threshold(self.reference)
                    self.optical_margin = brightness - self.optical_threshold
            else:
                white_expected = (engine.tape_order == "white_black") != self.first_band
                self.expected_band = "white" if white_expected else "black"
                if white_expected:
                    self.optical_threshold = engine._white_threshold(self.reference)
                    self.optical_margin = self.optical_threshold - brightness
                else:
                    self.optical_threshold = engine._black_threshold(self.reference)
                    self.optical_margin = brightness - self.optical_threshold

        if optical_blocked or median < self.lower or median > self.upper or self.optical_margin is None:
            self.first_band = False
            self.confirmations = 0
        elif self.optical_margin < 0:
            self.confirmations = 0
        else:
            self.confirmations += 1
            if self.confirmations >= engine.brightness_confirm_samples:
                if engine.tape_order in ("white_black", "black_white") and not self.first_band:
                    self.first_band = True
                    self.confirmations = 0
                else:
                    self.optical_ready = True
                    if self.optical_ms is None:
                        self.optical_ms = elapsed

        if self.optical_ready and self.distance_ready and self.dual_ms is None:
            self.dual_ms = elapsed
        if (self.distance_ready and median < self.lower and self.dual_ms is None
                and self.dual_fallback_ms is None):
            self.dual_fallback_ms = elapsed

    def action(self, elapsed):
        self.action_ms = elapsed
        self.dual_at_action = ((self.distance_ready and self.optical_ready)
                               if self.dual_evaluable else None)

    def summary(self, driver):
        return {
            "marker": self.number,
            "action_ms": self.action_ms,
            "observed_ms": self.optical_ms if driver == "distance" else self.distance_ms,
            "dual_ms": self.dual_ms,
            "dual_fallback_ms": self.dual_fallback_ms,
            "dual_at_action": self.dual_at_action,
        }


class SensorComparison:
    def __init__(self, driver, engine):
        self.driver = driver
        leeway = engine.security_leeway
        window = engine.brightness_detection_window
        self.markers = (
            MarkerComparison(1, engine.start_propagation_height, window, leeway, float("inf")),
            MarkerComparison(2, engine.end_propagation_height, window, leeway,
                             engine.start_propagation_height - leeway),
            MarkerComparison(3, engine.stop_propagation_height, engine.stop_brightness_detection_window,
                             leeway, engine.end_propagation_height - leeway),
        )
        self.distance_history = []
        self.last_median = None
        self.rejections = 0
        self.white_marker = None
        self.white_clearance_samples = 0

    def passive_median(self, height, engine):
        if height is not None:
            self.distance_history.append(height)
            if len(self.distance_history) > engine.distance_samples:
                self.distance_history.pop(0)
            if len(self.distance_history) < engine.distance_samples:
                return None
            median = sorted(self.distance_history)[1]
            allowed = min(engine.max_height_change_cm_per_reading * (self.rejections + 1),
                          engine.max_median_jump_cm)
            if self.last_median is None or abs(median - self.last_median) <= allowed:
                self.last_median = median
                self.rejections = 0
                return median
        self.rejections += 1
        self.distance_history.clear()
        return None

    def observe(self, median, brightness, elapsed, engine):
        if self.white_marker is not None:
            if (engine._valid_brightness(brightness)
                    and brightness >= engine.brightness_white_max_percent + 5):
                self.white_clearance_samples += 1
            else:
                self.white_clearance_samples = 0
            if self.white_clearance_samples >= engine.brightness_confirm_samples:
                self.white_marker = None
                self.white_clearance_samples = 0
        for marker in self.markers:
            optical_blocked = self.white_marker is not None and marker.number != self.white_marker
            marker.observe(median, brightness, elapsed, engine, optical_blocked)
            if engine.tape_order == "white_only" and marker.optical_ready:
                self.white_marker = marker.number

    def summary(self):
        return {"driver": self.driver, "markers": [marker.summary(self.driver) for marker in self.markers]}
