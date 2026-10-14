import unittest
from copy import deepcopy
from datetime import timedelta

from ncap_p0.protocol import make_message, validate_message
from ncap_p0.runtime import Simulation


class ProtocolTests(unittest.TestCase):
    def test_valid_message(self):
        msg = make_message("TASK", "cell-a", "cell-b", {
            "operation": "vector.transform", "shape": [16], "values": [0.0] * 16, "route": [], "reply_to": "cell-a"
        })
        validate_message(msg)

    def test_unknown_field_rejected(self):
        msg = make_message("HEARTBEAT", "cell-a", "cell-b", {})
        msg["unexpected"] = True
        with self.assertRaises(ValueError):
            validate_message(msg)

    def test_duplicate_is_rejected(self):
        sim = Simulation()
        a = sim.add_cell("a", 16, 16, "submit", 1)
        b = sim.add_cell("b", 16, 8, "transform", 2)
        msg = make_message("TASK", "a", "b", {
            "operation": "vector.transform", "shape": [16], "values": [0.0] * 16, "route": [], "reply_to": "a"
        }, now=sim.now)
        from ncap_p0.security import sign_message
        msg = sign_message(msg, a.key_id, a.secret)
        b.receive(msg, sim.now)
        b.receive(deepcopy(msg), sim.now)
        self.assertEqual(b.metrics["inferences"], 1)
        self.assertEqual(b.metrics["duplicates_rejected"], 1)


class SimulationTests(unittest.TestCase):
    def test_three_stage_pipeline(self):
        sim = Simulation(seed=7)
        client = sim.add_cell("client", 16, 16, "submit", 1)
        sim.add_cell("a", 16, 16, "normalize", 2)
        sim.add_cell("b", 16, 8, "transform", 3)
        sim.add_cell("c", 8, 2, "score", 4)
        correlation = client.submit("a", [0.1] * 16, sim.now, route=["b", "c"])
        sim.run_until_idle()
        self.assertIn(correlation, client.results)
        self.assertEqual(len(client.results[correlation]), 2)

    def test_discovery_and_expiry(self):
        sim = Simulation()
        a = sim.add_cell("a", 16, 8, "x", 1)
        sim.add_cell("b", 16, 8, "x", 2)
        a.discover(sim.now)
        self.assertIn("b", a.peers)
        sim.now += timedelta(seconds=31)
        a.discover(sim.now)
        self.assertNotIn("b", a.peers)

    def test_loss_is_measured(self):
        sim = Simulation(loss_rate=1.0)
        a = sim.add_cell("a", 16, 16, "submit", 1)
        sim.add_cell("b", 16, 8, "transform", 2)
        correlation = a.submit("b", [0.0] * 16, sim.now)
        sim.run_until_idle()
        self.assertNotIn(correlation, a.results)
        self.assertEqual(sim.transport.dropped, 1)


if __name__ == "__main__":
    unittest.main()

class SecurityAndRecoveryTests(unittest.TestCase):
    def test_tampered_message_is_rejected(self):
        sim = Simulation()
        a = sim.add_cell("cell-a", 16, 16, "task.submit", 1)
        b = sim.add_cell("cell-b", 16, 8, "vector.transform", 2)
        from ncap_p0.security import sign_message
        msg = make_message("TASK", "cell-a", "cell-b", {"operation":"vector.transform","shape":[16],"values":[0.0]*16,"route":[],"reply_to":"cell-a"}, now=sim.now)
        msg = sign_message(msg, a.key_id, a.secret)
        msg["payload"]["values"][0] = 99.0
        b.receive(msg, sim.now)
        self.assertEqual(b.metrics["messages_rejected"], 1)
        self.assertEqual(b.metrics["inferences"], 0)

    def test_ack_clears_pending_delivery(self):
        sim = Simulation()
        a = sim.add_cell("cell-a", 16, 16, "task.submit", 1)
        sim.add_cell("cell-b", 16, 8, "vector.transform", 2)
        a.submit("cell-b", [0.0]*16, sim.now)
        sim.run_until_idle()
        self.assertEqual(len(a._pending), 0)
        self.assertGreaterEqual(a.metrics["acks_received"], 1)

    def test_partition_then_recovery_by_retry(self):
        sim = Simulation(latency_ms=5)
        a = sim.add_cell("cell-a", 16, 16, "task.submit", 1)
        sim.add_cell("cell-b", 16, 8, "vector.transform", 2)
        sim.transport.partition("cell-a", "cell-b")
        correlation = a.submit("cell-b", [0.2]*16, sim.now)
        for _ in range(4):
            sim.tick(20)
        self.assertNotIn(correlation, a.results)
        sim.transport.heal("cell-a", "cell-b")
        for _ in range(20):
            sim.tick(10)
        self.assertIn(correlation, a.results)
        self.assertGreaterEqual(a.metrics["retries"], 1)
