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
    set_trapdoor_position,
    stop,
    waiting_leds_state,
)


def initialize_robot() -> bool:
    try:
        stop()
        if not set_trapdoor_position(90):
            raise RuntimeError("Initialisation de la trappe impossible")
        if not initialize_ultrasonic_sensor():
            raise RuntimeError("Initialisation du capteur URM09 impossible")
        play_music(AvailableMusics.SUCCESS_START)
        return True
    except Exception as exc:
        print("Erreur d'initialisation :", exc)
        stop()
        return False


def print_sensor_readings(height, brightness):
    print("Luminosite :", brightness, "% | Hauteur du cable :", height, "cm")


def monitor_idle_state(engine):
    print_sensor_readings(engine.height_on_cable(get_height()), get_brightness())
    time.sleep(0.125)


def is_long_start_press(hold_seconds):
    """Détecte un appui long dès que le seuil est atteint."""
    started = time.monotonic()
    while is_button_pressed(settings.start_button):
        if time.monotonic() - started >= hold_seconds:
            return True
        time.sleep(0.02)
    return False


def wait_for_error_reset():
    """Attend un nouvel appui long avant de réinitialiser."""
    button = settings.start_button
    hold_seconds = settings.ERROR_RESET_HOLD_S
    print("Maintenir le bouton de demarrage", hold_seconds, "s pour reinitialiser.")
    while is_button_pressed(button):
        time.sleep(0.05)
    while True:
        if is_button_pressed(button) and is_long_start_press(hold_seconds):
            print("Reinitialisation demandee.")
            return
        time.sleep(0.05)


def loop():
    engine = Intelligence(settings.distance_sensor, settings.brightness_sensor)
    waiting_leds_state()

    while True:
        if not is_button_pressed(settings.start_button):
            monitor_idle_state(engine)
            continue

        try:
            success = engine.run_intelligence()
        except Exception as exc:
            print("Erreur d'execution :", exc)
            success = False
            stop()
            try:
                set_trapdoor_position(90)
            except Exception:
                pass

        if not success:
            print("Mission interrompue.")
            return

        print("Mission terminee.")
        waiting_leds_state()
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
