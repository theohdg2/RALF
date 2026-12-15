"""Vérifie les imports réels du firmware Classic sans carte connectée."""
import runpy
import sys
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]


class StartupTests(unittest.TestCase):
    def test_load_controller_and_drive_forward(self):
        config = tomllib.loads((ROOT / "settings.toml").read_text(encoding="utf-8"))
        motor = Mock()
        hardware = SimpleNamespace(
            board=SimpleNamespace(**{f"GP{i}": i for i in range(29)}),
            NeoPixel=Mock(), DCMotor=Mock(return_value=motor), Sensor=Mock(),
            Music=Mock,
        )
        with patch.dict(sys.modules, {
            "supervisor": SimpleNamespace(get_setting=config.get),
            "wumons": hardware,
            "pwmio": SimpleNamespace(PWMOut=Mock()),
        }):
            # Ne jamais réutiliser les doublures installées par les tests unitaires.
            for name in ("settings", "utils", "intelligence", "servo", "available_musics"):
                sys.modules.pop(name, None)
            program = runpy.run_path(str(ROOT / "code.py"))
            engine = program["Intelligence"](program["settings"].brightness_sensor)
            self.assertEqual(engine.trapdoor_open_angle, config["TRAPDOOR_OPEN_ANGLE"])
            sys.modules["utils"].forward(100)
            motor.set_speed.assert_called_once_with(-100)
