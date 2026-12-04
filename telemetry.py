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
_on_stop = None
_on_mode = None
_on_trapdoor = None
_on_mission_settings = None
_mission_settings = None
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


def configure(on_start, on_stop, on_mode, *, tx=None, rx=None, on_trapdoor=None, on_mission_settings=None):
    global _on_start, _on_stop, _on_mode, _on_trapdoor, _on_mission_settings
    _ensure_uart(tx, rx)
    _on_start, _on_stop, _on_mode = on_start, on_stop, on_mode
    _on_trapdoor = on_trapdoor
    _on_mission_settings = on_mission_settings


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


def _handle(command, blocked=False):
    global mode, mission_active, emergency_latched
    ident = command.get("id")
    if not isinstance(ident, str) or not ident or len(ident) > 64:
        return
    for old in _cache:
        if old["id"] == ident:
            _send(old)
            return
    action = command.get("action")
    if action not in ("start", "mode", "stop", "trapdoor", "mission_settings"):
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
            if emergency_latched:
                _ack(command, False, "Arret verrouille : maintenir le bouton du robot")
            elif mission_active:
                _ack(command, False, "Mission deja en cours")
            elif _on_start is None:
                _ack(command, False, "Demarrage non configure")
            elif _on_start(mode) is False:
                _ack(command, False, "Demarrage refuse par le programme")
            else:
                mission_active = True
                _ack(command, True, "Demarrage accepte par le programme")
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


def poll():
    """Lit sans attente. Un stop recu dans le lot passe avant les autres actions."""
    global _rx, _discard
    _ensure_uart()
    commands = []
    try:
        data = _uart.read(2048)
    except (OSError, RuntimeError):
        return
    if not data:
        return
    for byte in data:
        if byte == 10:
            if not _discard and _rx:
                try:
                    item = json.loads(_rx.decode("utf-8"))
                    if isinstance(item, dict) and item.get("type") == "command":
                        commands.append(item)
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
    for item in stops:
        _handle(item)
    for item in commands:
        if item.get("action") != "stop":
            _handle(item, blocked=bool(stops))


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
