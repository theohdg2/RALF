"""Point d'entrée du robot R.A.L.F. (CircuitPython)."""

import time

import settings
from intelligence import Intelligence
from utils import (
    AvailableMusics,
    error_leds_state,
    forward,
    get_brightness,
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
        play_music(AvailableMusics.SUCCESS_START)
        return True
    except Exception as exc:
        print("Erreur d'initialisation :", exc)
        stop()
        return False


def monitor_idle_state(publish=False, trapdoor_open=False):
    brightness = get_brightness()
    print("Luminosite :", brightness, "%")
    if publish:
        telemetry.send_telemetry(brightness, "idle", trapdoor_open)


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


def wait_for_physical_start(uart_ready):
    play_music(AvailableMusics.MISSION_START_BEEP)
    if not uart_ready:
        time.sleep(3)
        return True

    deadline = time.monotonic() + 3
    while not poll_remote_stop():
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return True
        time.sleep(min(remaining, 0.02))
    return False


def handle_start_action(engine, development_mode=False, uart_ready=False):
    def report(phase, brightness, threshold, margin, confirmations, required, remaining):
        if development_mode:
            print("{} | {:.2f} % | seuil {:.2f} % | confirmations {}/{} | attente {:.2f} s".format(
                phase, brightness, threshold, confirmations, required, remaining))
        if uart_ready:
            telemetry.send_telemetry(brightness, phase, phase == "during_release", {
                "optical_threshold_pct": threshold, "optical_margin_pct": margin,
                "confirmations": confirmations, "required": required, "phase_wait_s": remaining,
            }, archive_only=not development_mode)

    def report_start(phase):
        snapshot = engine.mission_settings()
        snapshot.update(sensor_read_interval_s=engine.sensor_read_interval_s, max_run_time_s=engine.max_run_time_s)
        telemetry.send_mission_event("start", settings=snapshot, phase=phase, mode=telemetry.mode)

    def report_transition(marker, source, margin):
        telemetry.send_transition(marker, source, margin)

    result = False
    if uart_ready:
        telemetry.set_mission_active(True)
    try:
        result = engine.run_intelligence(
            sample_reporter=report if development_mode or uart_ready else None,
            should_stop=poll_remote_stop if uart_ready else None,
            transition_reporter=report_transition if uart_ready else None,
            start_reporter=report_start if uart_ready else None,
        )
        return result
    finally:
        stop()
        if uart_ready:
            telemetry.set_mission_active(False)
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
    engine = Intelligence(settings.brightness_sensor)
    development_mode = False
    start_requested = False
    remote_mode = None
    rearming = False
    manual_angle = 90
    motor_test_deadline = None

    def cancel_motor_test():
        nonlocal motor_test_deadline
        if motor_test_deadline is not None:
            stop()
            motor_test_deadline = None
            telemetry.set_motor_test_active(False)

    def request_motor_test(power):
        nonlocal motor_test_deadline
        if power == 0:
            cancel_motor_test()
            return True
        if (rearming or start_requested or remote_mode is not None
                or motor_test_deadline is not None or is_button_pressed(settings.start_button)):
            return False
        motor_test_deadline = time.monotonic() + 0.5
        telemetry.set_motor_test_active(True)
        forward(power)
        return True

    def request_start(_mode):
        nonlocal start_requested
        if rearming:
            return False
        cancel_motor_test()
        start_requested = True

    def remote_stop():
        nonlocal start_requested, motor_test_deadline
        start_requested = False
        stop()
        motor_test_deadline = None
        telemetry.set_motor_test_active(False)
        set_mission_leds(255, 0, 0)
        return True

    def request_mode(mode):
        nonlocal remote_mode
        if rearming or motor_test_deadline is not None:
            return False
        remote_mode = mode == "dev"

    def request_trapdoor(angle):
        nonlocal manual_angle
        if rearming or start_requested or motor_test_deadline is not None:
            return False
        requested = engine.trapdoor_open_angle if angle is None else angle
        if not set_trapdoor_position(requested, settle=False):
            return False
        manual_angle = requested
        return requested

    def request_mission_settings(values):
        if rearming or start_requested or motor_test_deadline is not None:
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
                                on_trapdoor=request_trapdoor, on_mission_settings=request_mission_settings,
                                on_motor_test=request_motor_test)
            telemetry.set_mission_settings(engine.mission_settings())
            telemetry.mode = "prod"
            uart_ready = True
        except (ValueError, RuntimeError, OSError) as exc:
            print("Telemetrie UART indisponible :", exc)

    show_ready_state(development_mode)
    next_report_at = 0
    while True:
        if motor_test_deadline is not None and time.monotonic() >= motor_test_deadline:
            cancel_motor_test()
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

        physical_press = False
        physical_long_press = False
        if not start_requested and is_button_pressed(settings.start_button):
            physical_press = True
            cancel_motor_test()
            physical_long_press = is_long_start_press(
                settings.DEVELOPMENT_MODE_HOLD_S, poll_remote_stop if uart_ready else None)
            if uart_ready and telemetry.emergency_latched:
                continue
        elif not start_requested and remote_mode is None:
            if motor_test_deadline is not None:
                # Maintenir la scrutation UART jusqu'à la coupure de l'impulsion.
                time.sleep(max(0, min(0.01, motor_test_deadline - time.monotonic())))
            else:
                now = time.monotonic()
                if now >= next_report_at:
                    monitor_idle_state(uart_ready and development_mode, manual_angle > 90)
                    next_report_at = now + 0.125
                time.sleep(0.01)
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
            if physical_press:
                if uart_ready:
                    telemetry.set_mission_active(True)
                if not wait_for_physical_start(uart_ready):
                    continue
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
