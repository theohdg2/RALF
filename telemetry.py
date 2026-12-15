"""CircuitPython: GP0 TX -> ESP RX44; GP1 RX <- ESP TX43; masse commune.
Appeler poll() souvent, y compris pendant une mission. Les callbacks doivent
retourner rapidement et ne jamais executer toute la mission dans poll().
"""
import json
import time

_uart = None
_rx = bytearray()
_discard = False
_last_send = -1.0
_last_status = -1.0
_cache = []
_on_start = None
_on_comparison_start = None
_on_stop = None
_on_mode = None
_on_trapdoor = None
_on_motor_test = None
_motor_test_active = False
_on_mission_settings = None
_mission_settings = None
_config_export = None
_CONFIG_EXPORT_LIMIT = 8192
_CONFIG_CHUNK_SIZE = 100
_CLASSIC_SETTINGS = (
    ("Parametres de mission", ("START_PROPAGATION_HEIGHT", "END_PROPAGATION_HEIGHT",
                               "STOP_PROPAGATION_HEIGHT", "TRAPDOOR_OPEN_ANGLE")),
    ("Puissances des moteurs", ("MOTOR_POWER_BEFORE_RELEASE", "MOTOR_POWER_DURING_RELEASE",
                               "MOTOR_POWER_AFTER_RELEASE")),
    ("Broches", ("MOTOR_PORT", "TRAPDOOR_GP", "START_BUTTON_GP", "BRIGHTNESS_SENSOR_GP")),
    ("Securite", ("SENSOR_BELOW_CABLE_CM", "SECURITY_LEEWAY", "MAX_INVALID_READINGS",
                  "DISTANCE_SAMPLES", "MAX_HEIGHT_CHANGE_CM_PER_READING", "MAX_MEDIAN_JUMP_CM",
                  "SENSOR_READ_INTERVAL_S", "MAX_RUN_TIME_S", "ERROR_RESET_HOLD_S",
                  "BRIGHTNESS_WHITE_MAX_PERCENT", "BRIGHTNESS_CONFIRM_SAMPLES",
                  "BRIGHTNESS_DETECTION_WINDOW", "STOP_BRIGHTNESS_DETECTION_WINDOW")),
)
mode = "dev"
mission_active = False
emergency_latched = False


def _ensure_uart(tx=None, rx=None):
    global _uart
    if _uart is None:
        import board
        import busio
        _uart = busio.UART(tx=board.GP0 if tx is None else tx,
                           rx=board.GP1 if rx is None else rx,
                           baudrate=115200, timeout=0,
                           receiver_buffer_size=2048)


def configure(on_start, on_stop, on_mode, *, tx=None, rx=None, on_trapdoor=None,
              on_mission_settings=None, on_comparison_start=None, on_motor_test=None):
    global _on_start, _on_stop, _on_mode, _on_trapdoor, _on_mission_settings
    global _on_comparison_start
    global _on_motor_test, _motor_test_active
    _ensure_uart(tx, rx)
    _on_start, _on_stop, _on_mode = on_start, on_stop, on_mode
    _on_trapdoor = on_trapdoor
    _on_motor_test = on_motor_test
    _motor_test_active = False
    _on_mission_settings = on_mission_settings
    _on_comparison_start = on_comparison_start


def _send(data):
    if _uart is None:
        return False
    try:
        packet = (json.dumps(data) + "\n").encode("utf-8")
        return _uart.write(packet) == len(packet)
    except (OSError, RuntimeError):
        return False


def set_mission_active(active):
    """A appeler aussi a la fin normale de la mission."""
    global mission_active
    mission_active = bool(active)


def set_motor_test_active(active):
    global _motor_test_active
    _motor_test_active = bool(active)


def rearm():
    """Libère le verrou après un appui physique validé."""
    global emergency_latched, _last_status
    emergency_latched = False
    _last_status = -1.0


def _ack(command, ok, detail, angle=None):
    result = {"type": "ack", "id": command.get("id", ""),
              "action": command.get("action", ""), "ok": ok,
              "detail": detail, "mode": mode,
              "mission_active": mission_active,
              "emergency": emergency_latched}
    if angle is not None:
        result["angle"] = angle
    _cache.append(result)
    if len(_cache) > 12:
        del _cache[0]
    _send(result)


def _handle(command, blocked=False, motor_test_blocked=False):
    global mode, mission_active, emergency_latched
    ident = command.get("id")
    if not isinstance(ident, str) or not ident or len(ident) > 64:
        return
    for old in _cache:
        if old["id"] == ident:
            _send(old)
            return
    action = command.get("action")
    if action not in ("start", "mode", "stop", "trapdoor", "mission_settings", "motor_test"):
        _ack(command, False, "Action inconnue")
        return
    if blocked and action != "stop":
        _ack(command, False, "Annule par l'arret d'urgence")
        return
    try:
        if action == "stop":
            emergency_latched = True
            mission_active = False
            if _on_stop is None:
                _ack(command, False, "Commande moteur non configuree")
                return
            if _on_stop() is False:
                _ack(command, False, "Arret non confirme par le programme")
                return
            _ack(command, True, "Arret execute, maintenir le bouton du robot 2 s pour rearmer")
        elif action == "start":
            comparison = command.get("comparison")
            if emergency_latched:
                _ack(command, False, "Arret verrouille : maintenir le bouton du robot")
            elif mission_active:
                _ack(command, False, "Mission deja en cours")
            elif "comparison" in command and comparison not in ("light", "distance"):
                _ack(command, False, "Capteur pilote invalide")
            elif comparison is not None and _on_comparison_start is None:
                _ack(command, False, "Comparaison des capteurs indisponible")
            elif comparison is None and _on_start is None:
                _ack(command, False, "Demarrage non configure")
            elif (_on_start(mode) if comparison is None else _on_comparison_start(mode, comparison)) is False:
                _ack(command, False, "Demarrage refuse par le programme")
            else:
                mission_active = True
                _ack(command, True, "Demarrage accepte par le programme")
        elif action == "motor_test":
            power = command.get("power")
            if type(power) is not int or not 0 <= power <= 100:
                _ack(command, False, "Puissance PWM entiere attendue entre 0 et 100")
            elif mission_active or emergency_latched or (power and (motor_test_blocked or _config_export)):
                _ack(command, False, "Test moteur indisponible dans cet etat")
            elif _on_motor_test is None or _on_motor_test(power) is False:
                _ack(command, False, "Test moteur refuse")
            else:
                detail = "Impulsion moteur : {} % PWM pendant 500 ms".format(power)
                _ack(command, True, detail if power else "Test moteur coupe")
        elif action == "mission_settings":
            if mission_active or emergency_latched:
                _ack(command, False, "Reglages interdits dans cet etat")
            elif _on_mission_settings is None:
                _ack(command, False, "Reglages indisponibles")
            else:
                error = _on_mission_settings(command.get("settings"))
                _ack(command, error is None, error or "Reglages de mission appliques")
        elif action == "trapdoor":
            angle = command.get("angle")
            if mission_active or emergency_latched:
                _ack(command, False, "Commande de trappe interdite dans cet etat")
            elif "angle" in command and (type(angle) is not int or not 90 <= angle <= 180):
                _ack(command, False, "Angle attendu entre 90 et 180 degres")
            elif _on_trapdoor is None:
                _ack(command, False, "Commande de trappe non configuree")
            else:
                applied = _on_trapdoor(angle)
                if applied is False:
                    _ack(command, False, "Commande de trappe refusee")
                else:
                    _ack(command, True, "Trappe commandee a {} degres".format(applied), angle=applied)
        else:
            new_mode = command.get("mode")
            if new_mode not in ("dev", "prod"):
                _ack(command, False, "Mode invalide")
            elif mission_active or emergency_latched:
                _ack(command, False, "Changement de mode interdit dans cet etat")
            elif _on_mode is None:
                _ack(command, False, "Gestion du mode non configuree")
            elif _on_mode(new_mode) is False:
                _ack(command, False, "Mode refuse par le programme")
            else:
                mode = new_mode
                _ack(command, True, "Mode applique")
    except Exception as error:
        # En cas d'erreur applicative, tenter aussi un arret reel.
        emergency_latched = True
        mission_active = False
        try:
            if _on_stop:
                _on_stop()
        except Exception:
            pass
        _ack(command, False, "Erreur applicative : " + str(error)[:100])


def _export_settings_text(source, applied, profile="telemetry"):
    """Remplace les seuls réglages de mission dans le TOML plat du robot."""
    updates = {key.upper(): value for key, value in applied.items()}
    if "START_HEIGHT_CHECK" in updates:
        # CircuitPython lit ce réglage comme un entier 0 ou 1 dans le TOML.
        updates["START_HEIGHT_CHECK"] = int(updates["START_HEIGHT_CHECK"])
    lines = []
    classic_lines = {}
    for line in source.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            lines.append(line)
            continue
        key, separator, previous = line.partition("=")
        name = key.strip().strip("'\"")
        previous = previous.lstrip()
        if not separator or not name or not all(c.isalnum() or c in "_-" for c in name):
            raise ValueError("Format settings.toml non pris en charge")
        if previous.startswith(('"""', "'''", "[", "{")):
            raise ValueError("Valeur TOML non scalaire sur la ligne de " + name)
        if name in updates:
            # Les valeurs modifiables sont des nombres ou des chaînes simples.
            line = name + " = " + json.dumps(updates.pop(name))
        lines.append(line)
        if profile == "classic":
            classic_lines[name] = line
    if profile == "classic":
        if applied["security_leeway"] > applied["brightness_detection_window"]:
            raise ValueError("Classic exige une marge de secours inferieure ou egale a la fenetre optique")
        for key in updates:
            classic_lines[key] = key + " = " + json.dumps(updates[key])
        classic_lines.setdefault("BRIGHTNESS_WHITE_MAX_PERCENT", "BRIGHTNESS_WHITE_MAX_PERCENT = 15")
        return "\n\n".join("\n".join(["# " + title] + [
            classic_lines[key] for key in keys if key in classic_lines
        ]) for title, keys in _CLASSIC_SETTINGS) + "\n"
    if updates:
        lines.extend(("", "# Parametres de mission appliques"))
        lines.extend(key + " = " + json.dumps(value) for key, value in updates.items())
    return "\n".join(lines) + "\n"


def _start_config_export(request):
    global _config_export
    ident = request.get("id")
    if not isinstance(ident, str) or not ident or len(ident) > 64:
        return
    reply = {"type": "config_export", "id": ident}
    profile = request.get("profile", "telemetry")
    if profile not in ("telemetry", "classic"):
        _send(dict(reply, error="Profil de configuration inconnu"))
        return
    if _config_export is not None:
        if ident != _config_export[0]:
            _send(dict(reply, error="Un export est deja en cours"))
        return
    if mission_active or _motor_test_active or _mission_settings is None:
        _send(dict(reply, error="Reglages indisponibles pendant la mission ou l'initialisation"))
        return
    try:
        with open("/settings.toml", "rb") as file:
            source = file.read(_CONFIG_EXPORT_LIMIT + 1)
        if len(source) > _CONFIG_EXPORT_LIMIT:
            raise ValueError("Fichier settings.toml trop volumineux")
        text = _export_settings_text(source.decode("utf-8"), _mission_settings, profile)
        if len(text.encode("utf-8")) > _CONFIG_EXPORT_LIMIT:
            raise ValueError("Export settings.toml trop volumineux")
    except (OSError, ValueError, UnicodeError) as error:
        _send(dict(reply, error=str(error)[:100]))
        return
    _config_export = [ident, text, 0]


def _service_config_export():
    global _config_export
    if _config_export is None:
        return
    ident, text, index = _config_export
    reply = {"type": "config_export", "id": ident, "index": index}
    chunk = text[index * _CONFIG_CHUNK_SIZE:(index + 1) * _CONFIG_CHUNK_SIZE]
    if mission_active:
        _config_export = None
        _send(dict(reply, error="Export annule au depart de la mission"))
    elif not chunk:
        _config_export = None
        _send(dict(reply, done=True))
    elif _send(dict(reply, text=chunk)):
        _config_export[2] += 1
    else:
        _config_export = None


def poll():
    """Lit sans attente. Un stop recu dans le lot passe avant les autres actions."""
    global _rx, _discard
    _ensure_uart()
    commands = []
    export_requests = []
    try:
        data = _uart.read(2048)
    except (OSError, RuntimeError):
        return
    if not data:
        _service_config_export()
        return
    for byte in data:
        if byte == 10:
            if not _discard and _rx:
                try:
                    item = json.loads(_rx.decode("utf-8"))
                    if isinstance(item, dict):
                        if item.get("type") == "command":
                            commands.append(item)
                        elif item.get("type") == "config_request":
                            export_requests.append(item)
                except (ValueError, UnicodeError):
                    pass
            _rx = bytearray()
            _discard = False
        elif byte != 13 and not _discard:
            if len(_rx) < 1024:
                _rx.append(byte)
            else:
                _rx = bytearray()
                _discard = True
    stops = [item for item in commands if item.get("action") == "stop"]
    motor_test_blocked = any(
        item.get("action") == "start" or item.get("action") == "motor_test" and item.get("power") == 0
        for item in commands
    )
    for item in stops:
        _handle(item)
    for item in commands:
        if item.get("action") != "stop":
            _handle(item, blocked=bool(stops), motor_test_blocked=motor_test_blocked)
    for item in export_requests:
        _start_config_export(item)
    _service_config_export()


def set_mission_settings(values):
    global _mission_settings, _last_status
    _mission_settings = values
    _last_status = -1.0


def send_status():
    """Signale la presence du Pico meme en production, sans mesures."""
    global _last_status
    now = time.monotonic()
    if now - _last_status < 1:
        return False
    _last_status = now
    packet = {"type": "status", "mode": mode, "mission_active": mission_active,
              "emergency": emergency_latched}
    if _mission_settings is not None:
        packet["mission_settings"] = _mission_settings
    if _on_comparison_start is not None:
        packet["comparison_available"] = True
    if _on_motor_test is not None:
        packet["motor_test_available"] = True
    return _send(packet)


def send_mission_event(event, **details):
    return _send(dict(type="mission", event=event, **details))


def send_transition(marker, source, distance_delta=None, optical_margin=None):
    return _send({"type": "transition", "marker": marker, "source": source,
                  "distance_delta_cm": distance_delta, "optical_margin_pct": optical_margin})


def send_telemetry(distance, brightness, phase, trapdoor_open, diagnostics=None, archive_only=False):
    global _last_send
    _ensure_uart()
    now = time.monotonic()
    if now - _last_send < 0.2:
        return False
    _last_send = now
    packet = {"type": "mission_sample" if archive_only else "telemetry", "distance_cm": distance,
                  "luminosite_pct": brightness, "phase": phase,
                  "trappe_ouverte": bool(trapdoor_open), "mode": mode,
                  "mission_active": mission_active,
                  "emergency": emergency_latched}
    if diagnostics is not None:
        packet["diagnostics"] = diagnostics
    return _send(packet)
