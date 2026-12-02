"""Vérifie la reproductibilité des campagnes parallèles."""
import unittest

import simulation


class SimulationTests(unittest.TestCase):
    def test_parallel_campaign_preserves_results_and_seed_order(self):
        config = simulation.load_settings(simulation.ROOT / "settings.toml")
        config.update(simulation.SIMULATION_MARKER_HEIGHTS)
        for profile in simulation.PROFILES.values():
            with self.subTest(profile=profile):
                params = simulation.SimParameters(**profile)
                serial = simulation.run_campaign(8, 17, config, params)
                parallel = simulation.run_campaign(8, 17, config, params, workers=2)
                self.assertEqual(parallel, serial)
                self.assertEqual([row["seed"] for row in parallel[0]], list(range(17, 25)))
