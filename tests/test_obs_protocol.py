import unittest
from services.obs_protocol import (authentication, identify, batch, result_data, db_from_mul,
    meter_peaks, meter_display, INPUT_EVENTS, VOLUME_METERS)


class ObsProtocolTests(unittest.TestCase):
    def test_authentication(self):
        # Known independent SHA-256 construction computed with openssl in preparation.
        self.assertEqual(authentication("secret", "salt", "challenge"),
                         "39cfhx7et2iyoMZvoQ6o3OPLNSKgtMmy48GQ7jnvsdE=")

    def test_hello(self):
        self.assertEqual(identify({"op": 0, "d": {"rpcVersion": 1}}, ""), {
            "op": 1, "d": {"rpcVersion": 1, "eventSubscriptions": 0}})
        with self.assertRaises(ValueError):
            identify({"op": 7, "d": {}}, "")

    def test_subscription(self):
        packet = identify({"op": 0, "d": {"rpcVersion": 1}}, "", INPUT_EVENTS | VOLUME_METERS)
        self.assertEqual(packet["d"]["eventSubscriptions"], 65544)

    def test_real_meter_channels(self):
        payload = {"inputs": [
            {"inputName": "Mic", "inputLevelsMul": [[0.1, 0.25, 0.9], [0.2, 0.5, 0.9]]},
            {"inputName": "Silence", "inputLevelsMul": [[0, 0, 0]]},
            {"inputName": "Bad", "inputLevelsMul": [[0, "invalid", 0], [0]]},
            {"inputName": "NaN", "inputLevelsMul": [[0, float("nan"), 0]]},
        ]}
        result = meter_peaks(payload)
        self.assertAlmostEqual(result["Mic"], -6.0206, places=4)
        self.assertEqual(result["Silence"], float("-inf"))
        self.assertNotIn("Bad", result)
        self.assertNotIn("NaN", result)

    def test_meter_display(self):
        self.assertEqual(meter_display(None), (0, "—"))
        self.assertEqual(meter_display(float("-inf")), (0, "−∞ dBFS"))
        self.assertEqual(meter_display(-30), (50, "-30.0 dBFS"))
        self.assertEqual(meter_display(0), (100, "0.0 dBFS"))
        self.assertEqual(meter_display(-90)[0], 0)
        self.assertEqual(meter_display(2)[0], 100)

    def test_batch(self):
        payload = batch("id", [("GetVersion", {}), ("GetStreamStatus", {})])
        self.assertEqual(payload["op"], 8)
        self.assertEqual(payload["d"]["requestId"], "id")
        self.assertFalse(payload["d"]["haltOnFailure"])
        self.assertEqual(payload["d"]["requests"][1]["requestType"], "GetStreamStatus")

    def test_result(self):
        self.assertEqual(result_data({"requestStatus": {"result": True}, "responseData": {"a": 1}}), {"a": 1})
        with self.assertRaises(ValueError):
            result_data({"requestType": "SetInputMute", "requestStatus": {"result": False, "code": 600}})

    def test_volume(self):
        self.assertAlmostEqual(db_from_mul(0.5), -6.0206, places=4)
        self.assertEqual(db_from_mul(0), float("-inf"))


if __name__ == "__main__":
    unittest.main()
