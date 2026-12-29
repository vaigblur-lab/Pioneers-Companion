"""Disposable loop of two test clients and an unlisted bundled console server."""
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from seat import Seat
from red import Player, start, marker, request, wait_for_red
from concurrent.futures import ThreadPoolExecutor


@contextmanager
def practice(folder, trades=False):
    root = Path.home() / "Downloads" / "pioneers-15.6-portable"
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    assert port != 5556
    game = Path(folder) / "test.game"
    layout = (root / "games/pioneers/default.game").read_text()
    # Guarantee grain, ore and wool at the second Red settlement.
    if trades:
        # Two lumber at Blue's second settlement. Avoid early robber theft.
        layout = layout.replace("f17,t18", "t17,t18").replace("t0,", "f0,")
    game.write_text(layout.replace("random-terrain\n", "").replace("h12,p13,p14", "p12,f13,h14").replace("f11,", "p11,"))
    server = subprocess.Popen(
        [root / "pioneers-server-console.exe", "--port", str(port), "--players",
         "2", "--fixed-seating-order", "--seven-rule", "1" if trades else "0",
         "--empty-timeout", "15", "--file",
         game],
        cwd=root, stdout=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        time.sleep(0.45)
        if server.poll() is not None:
            raise RuntimeError(f"Test server exited ({server.returncode})")
        yield port
    finally:
        server.terminate()
        server.wait(5)


def play(seat, *moves):
    for move in moves:
        result = seat.command(move)
        assert "error" not in result, (move, result)


def opening(red, blue):
    play(red, "build settlement 2 3 0", "build road 2 3 0", "done")
    play(blue, "build settlement 4 3 0", "build road 4 3 0",
         "build settlement 3 5 0", "build road 3 5 0", "done")
    play(red, "build settlement 2 4 5", "build road 2 4 5", "done", "roll")


def trade_test():
    with tempfile.TemporaryDirectory() as tmp, practice(tmp, trades=True) as port:
        path = marker(port)
        start(port, "TestRed", path)
        def cmd(move):
            return request(path, move)
        class Red:
            command = staticmethod(cmd)
        red = Red()
        blue = Player(Seat(port, "TestBlue", 1))
        try:
            opening(red, blue)
            play(red, "done")
            play(blue, "roll")
            before = cmd("hand")
            initial = blue.command("hand")
            call = "domestic-trade call supply 0 0 0 0 1 receive 0 0 0 1 0"
            play(blue, call)
            assert wait_for_red(path, 1)["event"] == "trade"
            reply = cmd("trade 1 decline say I'll pass this time.")
            assert reply.get("reply_confirmed") and reply["chat_confirmed"], reply
            blue.poll(.15)
            assert "0 domestic-quote finish" in blue.table.events
            assert blue.table.messages[-1]["text"] == "I'll pass this time."
            assert blue.table.trade == call and blue.table.turn == 1
            assert cmd("hand") == before and blue.command("hand") == initial
            assert wait_for_red(path, 0)["event"] == "timeout"
            assert "error" in cmd("trade 1 accept")
            print("PASS Blue receives native rejection and explanation, trade stays open")

            play(blue, call)
            assert wait_for_red(path, 1)["event"] == "trade"
            assert "error" in cmd("trade 1 decline")
            reply = cmd("trade 2 accept")
            assert reply.get("reply_confirmed"), reply
            blue.poll(.15)
            assert "0 domestic-quote quote 1 supply 0 0 0 1 0 receive 0 0 0 0 1" in blue.table.events
            assert wait_for_red(path, 0)["event"] == "timeout"
            assert cmd("hand") == before and blue.command("hand") == initial
            print("PASS matching quote, no transfer before Blue accepts")

            reply = cmd("trade 2 counter 1 wool for 2 lumber say Two lumber for one wool?")
            assert reply.get("reply_confirmed") and reply["chat_confirmed"], reply
            blue.poll(.15)
            assert blue.table.messages[-1]["text"] == "Two lumber for one wool?"
            terms = "supply 0 0 0 1 0 receive 0 0 0 0 2"
            assert "0 domestic-quote quote 2 " + terms in blue.table.events
            play(blue, "domestic-trade accept player 0 quote 2 " + terms)
            assert cmd("status")["trade_request"]["response"] == "exchanged"
            assert wait_for_red(path, 0)["event"] == "timeout"
            for seat, previous, sign in [(red, before, 1), (blue, initial, -1)]:
                expected = previous["resources"].copy()
                expected["lumber"] += 2 * sign
                expected["wool"] -= sign
                assert seat.command("hand")["resources"] == expected
            play(blue, "domestic-trade finish", "done")
            assert wait_for_red(path, 1)["event"] == "red"
            assert "error" in cmd("trade 2 decline")
            print("PASS counteroffer, exact exchange, Blue Finish and Red handoff")
        finally:
            cmd("stop")
            blue.seat.close()


def run():
    with tempfile.TemporaryDirectory() as tmp, practice(tmp) as port:
        a = Seat(port, "TestRed", 0)
        b = Seat(port, "TestBlue", 1)
        red, blue = Player(a), Player(b)
        opening(red, blue)
        if red.table.dice == 7:
            target = next((x,y) for x,y in [(4,3),(3,5)] if [x,y] != red.table.robber)
            play(red, "move-robber %d %d" % target)
        play(red, "buy-develop", "done")
        assert len(red.table.cards) == 1
        a.close()
        time.sleep(.15)
        path = marker(port)
        def cmd(move):
            return request(path, move)
        result = start(port, "TestRed", path)
        try:
            assert result["active"] == 1, result
            assert "error" in cmd("roll")
            assert sorted(cmd("board")["pieces"]) == sorted(red.table.pieces.values())
            assert cmd("hand") == red.table.report("hand")
            assert result["public_score"] == [2, 2]
            assert cmd("say Your turn, Blue!") == {"chat_confirmed": True}
            blue.poll(.15)
            assert blue.table.messages[-1] == {"seat": 0, "text": "Your turn, Blue!"}
            play(blue, "say Ready.")
            assert cmd("messages")["messages"][-1] == {"seat": 1, "text": "Ready."}
            assert wait_for_red(path, 1, 0)["event"] == "message"
            assert wait_for_red(path, 0, 1)["event"] == "timeout"
            assert "error" in cmd("say Hi\ndone")
            assert cmd("status")["active"] == 1
            print("PASS score and two-way chat without turn changes", flush=True)
            print("PASS midgame recovery, map pieces, development card, hand and wrong-turn guard", flush=True)
            if "--idle" in sys.argv:
                for _ in range(70):
                    blue.poll()
                    time.sleep(1)
                assert cmd("status")["active"] == 1
                print("PASS 70 seconds idle", flush=True)
            play(blue, "roll")
            if blue.table.dice == 7:
                target = next((x,y) for x,y in [(2,3),(2,4)] if [x,y] != blue.table.robber and blue.table.board[y][x] != "desert")
                play(blue, "move-robber %d %d" % target)
            with ThreadPoolExecutor(max_workers=1) as pool:
                waiting = pool.submit(wait_for_red, path, 5, 1)
                time.sleep(.25)
                assert not waiting.done()
                play(blue, "done")
                assert waiting.result()["event"] == "red"
                print("PASS Blue Finish signals Red without a chat prompt", flush=True)
            assert cmd("status")["active"] == 0
            result = cmd("roll")
            assert result["rolled"], result
            if result["rolled"] == 7:
                target = next((x,y) for x,y in [(4,3),(3,5),(4,5)] if [x,y] != result["robber"] and red.table.board[y][x] != "desert")
                result = cmd("move-robber %d %d" % target)
                assert "error" not in result, result
            result = cmd("done")
            assert result["active"] == 1, result
            hand = cmd("hand")
            print("PASS windowless roll and handoff to Blue")
        finally:
            cmd("stop")
        time.sleep(.3)
        assert not path.exists()
        back = Player(Seat(port, "TestRed", 0))
        assert back.table.report("hand") == hand
        assert back.table.turn == 1
        print("PASS round-trip reconnect and worker cleanup")
        back.seat.close()
        b.close()


if __name__ == "__main__":
    trade_test()
    run()
