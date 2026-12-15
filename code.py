"""Point d'entrée du robot R.A.L.F. (CircuitPython)."""

import time

import settings
from intelligence import Intelligence
from utils import (
    AvailableMusics,
    error_leds_state,
    get_brightness,
    initialized_leds_state,
    is_button_pressed,
    play_music,
    set_trapdoor_position,
    stop,
    waiting_leds_state,
)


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


def monitor_idle_state():
    print("Luminosite :", get_brightness(), "%")


def is_long_start_press(hold_seconds):
    """Détecte un appui long dès que le seuil est atteint."""
    started = time.monotonic()
    while is_button_pressed(settings.start_button):
        if time.monotonic() - started >= hold_seconds:
            return True
        time.sleep(0.02)
    return False


def wait_for_button_release(button):
    while is_button_pressed(button):
        time.sleep(0.05)


def stop_and_close_trapdoor():
    stop()
    try:
        set_trapdoor_position(90)
    except Exception:
        pass


def wait_for_error_reset():
    """Attend un nouvel appui long avant de réinitialiser."""
    button = settings.start_button
    hold_seconds = settings.ERROR_RESET_HOLD_S
    print("Maintenir le bouton de demarrage", hold_seconds, "s pour reinitialiser.")
    wait_for_button_release(button)
    while True:
        if is_button_pressed(button) and is_long_start_press(hold_seconds):
            print("Reinitialisation demandee.")
            return
        time.sleep(0.05)


def loop():
    engine = Intelligence(settings.brightness_sensor)
    waiting_leds_state()
    next_report_at = 0

    while True:
        if not is_button_pressed(settings.start_button):
            now = time.monotonic()
            if now >= next_report_at:
                monitor_idle_state()
                next_report_at = now + 0.125
            time.sleep(0.01)
            continue

        try:
            play_music(AvailableMusics.MISSION_START_BEEP)
            time.sleep(3)
            success = engine.run_intelligence()
        except Exception as exc:
            print("Erreur d'execution :", exc)
            success = False
            stop_and_close_trapdoor()

        if not success:
            print("Mission interrompue.")
            return

        print("Mission terminee.")
        waiting_leds_state()
        # Anti-redémarrage si le bouton reste appuyé.
        wait_for_button_release(settings.start_button)


def main():
    while True:
        print("R.A.L.F. : initialisation")
        if initialize_robot():
            print("Robot initialise. En attente du bouton.")
            initialized_leds_state()
            time.sleep(0.5)
            wait_for_button_release(settings.start_button)
            try:
                loop()
            except Exception as exc:
                stop_and_close_trapdoor()
                print("Erreur fatale :", exc)
        stop()
        error_leds_state()
        wait_for_error_reset()


if __name__ == "__main__":
    main()
