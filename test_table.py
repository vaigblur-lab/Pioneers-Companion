import json
from types import SimpleNamespace
import unittest

from table import Table
from red import handoff


class ClientTests(unittest.TestCase):
    def setUp(self):
        seat = SimpleNamespace(number=0,
            game=["chits 8,6", "map", "h0,d1,t2", "."],
            info=["turn num 2", "player turn: 1", "state IDLE", "S0,0,0,0",
                  "playerinfo: resources: 1 1 2 0 1", "playerinfo: devcard: 8 0",
                  "otherplayerinfo: 1 6 2 0 0 0 0 0 0 0 0"])
        self.t = Table(seat)

    def test_handoff(self):
        def event():
            return handoff(self.t.report("status"), 0)
        self.assertIsNone(event())
        self.t.update("player 1 domestic-trade call supply 1 0 0 0 0 receive 0 0 0 0 1")
        self.assertEqual(event(), "trade")
        self.t.update("player 1 domestic-trade finish")
        self.t.update("player 0 chat Blue to play")
        self.assertIsNone(event())
        self.t.update("player 1 chat roll")
        self.assertEqual(event(), "message")
        self.assertEqual(self.t.turn, 1)
        self.t.update("player 0 must-discard 4")
        self.assertEqual(event(), "discard")
        self.t.update("player 0 won with 10")
        self.assertEqual(event(), "game-over")

    def test_board_and_privacy(self):
        t = self.t
        self.assertEqual(t.board, [["brick8", "desert", "lumber6"]])
        t.update("player 1 stole grain from 0")
        t.update("turn 3")
        t.update("bought-develop 2")
        self.assertEqual(t.report("hand")["cards"], ["soldier", "plenty"])
        self.assertEqual(t.report("board")["my_counts"], [4, 2])
        self.assertEqual(t.report("board")["other_counts"], [7, 2])
        self.assertNotIn("grain", json.dumps(t.report("status")))
        self.assertNotIn("bought-develop 2", json.dumps(t.report("board")))
        self.assertNotIn("soldier", json.dumps(t.report("board")).replace("soldiers", ""))

    def test_trade_both_directions(self):
        t = self.t
        offer = "supply 0 0 1 0 0 receive 0 1 0 0 0"
        t.update("player 1 domestic-trade call " + offer)
        self.assertTrue(t.allowed("domestic-quote quote 0 " + offer))
        t.update("player 1 domestic-trade accept player 0 quote 0 " + offer)
        self.assertEqual(t.resources, [1, 2, 1, 0, 1])
        t.update("player 1 domestic-trade finish")
        t.update("turn 3")
        t.update("domestic-trade accept player 1 quote 1 " + offer)
        self.assertEqual(t.resources, [1, 1, 2, 0, 1])
        t.update("maritime-trade 2 supply ore receive wool")
        self.assertEqual(t.resources, [1, 1, 0, 1, 1])

    def test_turn_and_command_guards(self):
        t = self.t
        self.assertFalse(t.allowed("done"))
        t.update("player 0 must-discard 4")
        self.assertTrue(t.allowed("discard 0 1 2 0 1"))
        t.update("player 0 discarded 0 1 2 0 1")
        self.assertFalse(t.allowed("discard 0 1 2 0 1"))
        t.update("turn 3")
        self.assertTrue(t.allowed("roll"))
        for move in ["roll\ndone", "build road 9 9 0", "chat hello", "gameinfo", "start"]:
            self.assertFalse(t.allowed(move))
        t.update("won with 10")
        self.assertFalse(t.allowed("roll"))

    def test_neighbor_alias_and_undo(self):
        t = self.t
        t.update("built city 1 0 2")
        self.assertEqual(len(t.pieces), 1)
        t.update("remove city 0 0 0")
        self.assertEqual(list(t.pieces.values()), [[0, "settlement", 0, 0, 0]])
        t.update("built road 0 0 0")
        t.update("remove road 1 0 3")
        self.assertEqual(len(t.pieces), 1)

    def test_cards_and_production(self):
        t = self.t
        t.update("turn 3")
        t.update("player 0 receives 0 0 1 0 0 0 0 2 0 0")
        t.update("player 0 spent 0 1 1 1 0")
        t.update("player 0 refund 0 1 1 1 0")
        t.update("play-develop 0 8")
        t.update("player 0 moved-robber 1 2")
        t.update("player 0 stole lumber from 1")
        self.assertEqual(t.resources, [1, 1, 3, 0, 2])
        self.assertEqual(t.cards, [])
        self.assertEqual(t.soldiers, [1, 0])
        self.assertEqual(t.robber, [1, 2])


if __name__ == "__main__":
    unittest.main()
