import unittest

from inspire485.hand import HandConfig, Inspire485Hand


class Inspire485SafetyTests(unittest.TestCase):
    def test_dry_run_does_not_create_client(self):
        hand = Inspire485Hand(HandConfig())
        hand.connect()
        plan = hand.thumbs_up()
        self.assertFalse(plan["execute"])
        self.assertIsNone(hand._client)

    def test_rejects_bad_pose(self):
        hand = Inspire485Hand(HandConfig())
        with self.assertRaises(ValueError):
            hand.thumbs_up(angles=[0] * 5)
        with self.assertRaises(ValueError):
            hand.thumbs_up(angles=[0, 0, 0, 0, 0, 1001])


if __name__ == "__main__":
    unittest.main()
