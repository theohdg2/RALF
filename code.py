"""Point d'entrée du robot R.A.L.F. (CircuitPython)."""

import time

import settings
from intelligence import Intelligence
from utils import (
    AvailableMusics,
    error_leds_state,
    get_brightness,
    get_height,
    initialize_ultrasonic_sensor,
    initialized_leds_state,
    is_button_pressed,
    play_music,
    set_mission_leds,
    set_trapdoor_position,
    stop,
    waiting_leds_state,
)
import telemetry


def initialize_robot() -> bool:
    try:
        stop()
        if not set_trapdoor_position(90):
            raise RuntimeError("Initialisation de la trappe impossible")
        light_only = all(getattr(settings, key, None) == "light" for key in
                         ("START_TRIGGER_MODE", "END_TRIGGER_MODE", "STOP_TRIGGER_MODE"))
        if not initialize_ultrasonic_sensor() and not light_only:
            raise RuntimeError("Initialisation du capteur URM09 impossible")
        play_music(AvailableMusics.SUCCESS_START)
        return True
    except Exception as exc:
        print("Erreur d'initialisation :", exc)
        stop()
        return False


def print_sensor_readings(height, brightness):
    print("Luminosite :", brightness, "% | Hauteur du cable :", height, "cm")


def print_mission_readings(
    marker, height, median, distance_threshold, window_low, window_high, in_zone,
    brightness, reference, optical_enabled, optical_value, optical_threshold,
    optical_margin, confirmations, required, expected_band=None,
):
    if not optical_enabled:
        optical = "optique desactivee"
    elif optical_threshold is None:
        optical = "seuil optique indisponible"
    else:
        metric = {"white": "signal blanc", "black": "signal noir"}.get(
            expected_band, "contraste absolu" if marker == 3 else "signal")
        optical = "{} {:.2f}, seuil {:.2f}, marge {:+.2f} pt, confirmations {}/{}".format(
            metric, optical_value, optical_threshold, optical_margin, confirmations, required)
    distance = "ultrasons ignores"
    if median is not None:
        distance = ("hauteur cable {} cm, mediane {} cm, seuil {} cm, delta {:+.2f} cm"
                    " | fenetre optique [{}, {}] cm ({})").format(
                        height, median, distance_threshold, median - distance_threshold,
                        window_low, window_high, "dedans" if in_zone else "dehors")
    print("{} | {} | luminosite {:.2f} %, ref {} | {}".format(
        "Armement" if marker == 0 else "Repere {}".format(marker), distance, brightness,
        "{:.2f} %".format(reference) if reference is not None else "en calibration", optical))


def monitor_idle_state(engine, publish=False, trapdoor_open=False):
    height = None if engine.start_trigger_mode == "light" else engine.height_on_cable(get_height())
    brightness = get_brightness()
    print_sensor_readings(height, brightness)
    if publish:
        telemetry.send_telemetry(height, brightness, "idle", trapdoor_open)
    time.sleep(0.125)


def is_long_start_press(hold_seconds, should_stop=None):
    """Détecte un appui long dès que le seuil est atteint."""
    started = time.monotonic()
    while is_button_pressed(settings.start_button):
        if should_stop is not None and should_stop():
            return False
        if time.monotonic() - started >= hold_seconds:
            return True
        time.sleep(0.02)
    return False


def show_ready_state(development_mode):
    if development_mode:
        set_mission_leds(0, 255, 255)  # Cyan
    else:
        waiting_leds_state()


def poll_remote_stop():
    telemetry.poll()
    telemetry.send_status()
    return telemetry.emergency_latched


def handle_start_action(decision_engine, development_mode=False, uart_ready=False):
    print("Controle de la hauteur avant depart..." if decision_engine.start_height_check
          and decision_engine.start_trigger_mode != "light"
          else "Verification de la hauteur initiale desactivee.")
    def report(*details):
        if development_mode:
            print_mission_readings(*details)
        if uart_ready:
            marker, height = details[:2]
            telemetry.send_telemetry(height, details[7],
                                     ("arming", "before_release", "during_release", "after_release")[marker],
                                     marker == 2, {
                                         "median_cm": details[2], "distance_threshold_cm": details[3],
                                         "distance_delta_cm": (details[2] - details[3]
                                                               if details[2] is not None else None),
                                         "window_low_cm": details[4], "window_high_cm": details[5],
                                         "in_window": details[6], "brightness_reference_pct": details[8],
                                         "optical_threshold_pct": details[11], "optical_margin_pct": details[12],
                                         "confirmations": details[13], "required": details[14],
                                         "expected_band": details[15],
                                     }, archive_only=not development_mode)

    def report_transition(marker, source, distance_delta, optical_margin):
        telemetry.send_transition(marker, source,
                                  distance_delta, optical_margin)

    mission_started = False
    result = False

    def report_start(phase):
        nonlocal mission_started
        mission_started = True
        snapshot = decision_engine.mission_settings()
        for key in ("trapdoor_open_angle", "sensor_read_interval_s", "max_run_time_s",
                    "distance_samples", "max_invalid_readings", "max_height_change_cm_per_reading",
                    "max_median_jump_cm", "brightness_samples", "min_brightness_samples"):
            snapshot[key] = getattr(decision_engine, key)
        telemetry.send_mission_event("start", settings=snapshot, phase=phase, mode=telemetry.mode)

    def report_start_refusal(minimum_height, last_height):
        telemetry.send_mission_event("start_refused",
                                     minimum_height_cm=minimum_height, last_height_cm=last_height)

    try:
        if uart_ready:
            telemetry.set_mission_active(True)
        result = decision_engine.run_intelligence(
            sample_reporter=report if development_mode or uart_ready else None,
            should_stop=poll_remote_stop if uart_ready else None,
            transition_reporter=report_transition if uart_ready else None,
            start_reporter=report_start if uart_ready else None,
            start_refusal_reporter=report_start_refusal if uart_ready else None,
        )
        return result
    finally:
        stop()
        if uart_ready:
            telemetry.set_mission_active(False)
            if mission_started:
                telemetry.send_mission_event("end", result="ok" if result else "interrupted")


def wait_for_error_reset(poll=None):
    """Attend un nouvel appui long avant de réinitialiser."""
    button = settings.start_button
    hold_seconds = settings.ERROR_RESET_HOLD_S
    print("Maintenir le bouton de demarrage", hold_seconds, "s pour reinitialiser.")
    def poll_commands():
        if poll is not None:
            poll()

    while is_button_pressed(button):
        poll_commands()
        time.sleep(0.05)
    while True:
        poll_commands()
        if is_button_pressed(button) and is_long_start_press(hold_seconds, poll_commands):
            print("Reinitialisation demandee.")
            return
        time.sleep(0.05)


def loop():
    engine = Intelligence(settings.distance_sensor, settings.brightness_sensor)
    development_mode = False
    start_requested = False
    remote_mode = None
    rearming = False
    manual_angle = 90

    def request_start(_mode):
        nonlocal start_requested
        if rearming:
            return False
        start_requested = True

    def remote_stop():
        nonlocal start_requested
        start_requested = False
        stop()
        set_mission_leds(255, 0, 0)
        return True

    def request_mode(mode):
        nonlocal remote_mode
        if rearming:
            return False
        remote_mode = mode == "dev"

    def request_trapdoor(angle):
        nonlocal manual_angle
        if rearming or start_requested:
            return False
        requested = settings.TRAPDOOR_OPEN_ANGLE if angle is None else angle
        if not set_trapdoor_position(requested, settle=False):
            return False
        manual_angle = requested
        return requested

    def request_mission_settings(values):
        if rearming or start_requested:
            return "Robot indisponible pour modifier les reglages"
        error = engine.update_mission_settings(values)
        if error is None:
            telemetry.set_mission_settings(engine.mission_settings())
            try:
                play_music(AvailableMusics.SETTINGS_APPLIED)
            except (OSError, RuntimeError) as exc:
                print("Bip de confirmation indisponible :", exc)
        return error

    uart_ready = False
    if hasattr(settings, "telemetry_pins"):
        try:
            tx, rx = settings.telemetry_pins()
            telemetry.configure(request_start, remote_stop, request_mode, tx=tx, rx=rx,
                                on_trapdoor=request_trapdoor, on_mission_settings=request_mission_settings)
            telemetry.set_mission_settings(engine.mission_settings())
            telemetry.mode = "prod"
            uart_ready = True
        except (ValueError, RuntimeError, OSError) as exc:
            print("Telemetrie UART indisponible :", exc)

    show_ready_state(development_mode)
    while True:
        if uart_ready:
            if poll_remote_stop():
                set_trapdoor_position(90)
                manual_angle = 90
                rearming = True
                wait_for_error_reset(poll_remote_stop)
                telemetry.rearm()
                telemetry.send_status()
                show_ready_state(development_mode)
                while is_button_pressed(settings.start_button):
                    if poll_remote_stop():
                        break
                    time.sleep(0.05)
                rearming = False
                continue

        physical_long_press = False
        if not start_requested and is_button_pressed(settings.start_button):
            physical_long_press = is_long_start_press(
                settings.DEVELOPMENT_MODE_HOLD_S, poll_remote_stop if uart_ready else None)
            if uart_ready and telemetry.emergency_latched:
                continue
        elif not start_requested and remote_mode is None:
            monitor_idle_state(engine, uart_ready and development_mode, manual_angle > 90)
            continue

        if remote_mode is not None or physical_long_press:
            development_mode = remote_mode if remote_mode is not None else not development_mode
            remote_mode = None
            if uart_ready:
                telemetry.mode = "dev" if development_mode else "prod"
            print("Mode developpement" if development_mode else "Mode production")
            show_ready_state(development_mode)
            play_music(AvailableMusics.BT_CONNECTED if development_mode
                       else AvailableMusics.BT_DISCONNECTED)
            if physical_long_press:
                while is_button_pressed(settings.start_button):
                    if uart_ready and poll_remote_stop():
                        break
                    time.sleep(0.05)
            continue

        start_requested = False
        try:
            if manual_angle != 90:
                telemetry.set_mission_active(True)
                if not set_trapdoor_position(90, should_stop=poll_remote_stop):
                    if telemetry.emergency_latched:
                        continue
                    raise RuntimeError("Impossible de fermer la trappe avant le depart")
                manual_angle = 90
            success = handle_start_action(engine, development_mode, uart_ready)
        except Exception as exc:
            print("Erreur d'execution :", exc)
            if uart_ready:
                telemetry.set_mission_active(False)
            success = False
            stop()
            try:
                set_trapdoor_position(90)
            except Exception:
                pass

        if uart_ready and telemetry.emergency_latched:
            continue
        if success is None:
            show_ready_state(development_mode)
            while is_button_pressed(settings.start_button):
                if uart_ready and poll_remote_stop():
                    break
                time.sleep(0.05)
            continue
        if not success:
            print("Mission interrompue.")
            return

        print("Mission terminee.")
        show_ready_state(development_mode)
        # Anti-redémarrage si le bouton reste appuyé.
        while is_button_pressed(settings.start_button):
            time.sleep(0.05)


def main():
    while True:
        print("R.A.L.F. : initialisation")
        if initialize_robot():
            print("Robot initialise. En attente du bouton.")
            initialized_leds_state()
            time.sleep(0.5)
            while is_button_pressed(settings.start_button):
                time.sleep(0.05)
            try:
                loop()
            except Exception as exc:
                stop()
                try:
                    set_trapdoor_position(90)
                except Exception:
                    pass
                print("Erreur fatale :", exc)
        stop()
        error_leds_state()
        wait_for_error_reset()


if __name__ == "__main__":
    main()
