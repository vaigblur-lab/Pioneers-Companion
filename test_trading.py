import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from red import Player, handoff


CALL = "player 1 domestic-trade call supply 0 0 1 0 0 receive 0 0 0 1 0"
QUOTE = "domestic-quote quote 1 supply 0 0 0 1 0 receive 0 0 1 0 0"


class TradingTests(unittest.TestCase):
    def setUp(self):
        self.seat = SimpleNamespace(
            number=0, game=["chits 6", "map", "t0", "."],
            info=["turn num 4", "player turn: 1", "state IDLE",
                  "playerinfo: resources: 1 0 0 1 0"],
            read=Mock(return_value=[]), send=Mock(), chat=Mock())
        self.red = Player(self.seat)
        self.table = self.red.table
        self.table.update(CALL)

    def test_reject_unsafe_or_unaffordable_replies(self):
        for command in ("trade 0 accept", "trade 2 decline",
                        "trade 1 counter 2 wool for 1 ore",
                        "trade 1 counter 1 wool for 0 ore",
                        "trade 1 counter 1 brick for 2 ore",
                        "trade 1 counter 1 wool for 1 grain",
                        "trade 1 counter 1 wool 1 wool for 2 ore",
                        "trade 1 decline say No\ndone",
                        "trade 1 decline say " + "é" * 249):
            with self.subTest(command=command):
                self.assertIn("error", self.red.command(command))
        self.seat.send.assert_not_called()
        self.seat.chat.assert_not_called()

    def test_multiple_filters_need_explicit_terms(self):
        self.table.update("player 1 domestic-trade call supply 0 1 1 0 0 receive 1 0 0 1 0")
        self.assertIn("error", self.red.command("trade 2 accept"))
        self.seat.send.assert_not_called()
        self.seat.read.side_effect = [[], [QUOTE]]
        result = self.red.command("trade 2 counter 1 wool for 1 ore")
        self.assertTrue(result["reply_confirmed"])
        self.seat.send.assert_called_once_with(QUOTE)

    def test_new_request_and_duplicate_detection(self):
        self.table.update(QUOTE)
        self.assertIn("error", self.red.command("trade 1 accept"))
        self.assertIsNone(handoff(self.table.report("status")))
        self.table.update("domestic-quote delete 1")
        self.assertEqual(handoff(self.table.report("status")), "trade")
        self.table.update("domestic-quote finish")
        self.assertIsNone(handoff(self.table.report("status")))
        self.table.update(CALL)
        self.assertIn("error", self.red.command("trade 1 decline"))
        self.assertEqual(handoff(self.table.report("status")), "trade")
        self.table.update("player 1 domestic-trade finish")
        self.assertIn("error", self.red.command("trade 2 decline"))
        self.seat.send.assert_not_called()

    def test_server_error_or_unrelated_chat_cannot_confirm_trade(self):
        self.seat.read.side_effect = [[], ["ERR quote not enough resources"],
                                     [], ["player 1 chat domestic-quote finish"]]
        self.assertIn("error", self.red.command("trade 1 accept say OK"))
        self.assertIn("error", self.red.command("trade 1 decline say Pass"))
        self.seat.chat.assert_not_called()
        self.assertEqual(handoff(self.table.report("status")), "trade")

    def test_chat_failure_does_not_repeat_or_undo_quote(self):
        self.seat.read.side_effect = [[], [QUOTE], []]
        result = self.red.command("trade 1 accept say Sounds good.")
        self.assertTrue(result["reply_confirmed"])
        self.assertFalse(result["chat_confirmed"])
        self.assertIn("warning", result)
        self.seat.send.assert_called_once_with(QUOTE)
        self.seat.chat.assert_called_once_with("Sounds good.")
        self.assertIsNone(handoff(result))


if __name__ == "__main__":
    unittest.main()
