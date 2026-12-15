"""Tests de reproductibilite du simulateur."""
import unittest
from types import SimpleNamespace

import simulation


class SimulationTests(unittest.TestCase):
    def test_black_only_simulates_three_dark_markers_by_default(self):
        config = SimpleNamespace(TAPE_ORDER="black_only")
        env = simulation.SimEnvironment(17, config, simulation.SimParameters())
        self.assertEqual(env.cable_brightness, 8)
        self.assertEqual((env.first_markers_brightness, env.stop_marker_brightness), (61, 61))
        env = simulation.SimEnvironment(17, config, simulation.SimParameters(final_marker="none"))
        self.assertEqual(env.stop_marker_brightness, 8)

    def test_campaign_repeats_results_and_preserves_seed_order(self):
        config = simulation.load_settings(simulation.ROOT / "settings.toml")
        config.update(simulation.SIMULATION_MARKER_HEIGHTS)
        for profile in simulation.PROFILES.values():
            with self.subTest(profile=profile):
                params = simulation.SimParameters(**profile)
                serial = simulation.run_campaign(8, 17, config, params)
                repeated = simulation.run_campaign(8, 17, config, params)
                self.assertEqual(repeated, serial)
                completed = [row for row in serial[0] if row["status"] == "OK"]
                self.assertTrue(completed)
                for row in completed:
                    self.assertGreater(row["start_cm"], row["end_cm"])
                    self.assertGreater(row["end_cm"], row["stop_cm"])
                self.assertEqual([row["seed"] for row in repeated[0]], list(range(17, 25)))
