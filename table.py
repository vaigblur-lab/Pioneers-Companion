"""Default two-player island. Derive state only from this player's normal messages."""
import re
from collections import deque

from trading import RES, Trade

CARDS = "roads monopoly plenty chapel university governor library market soldier".split()
RESOURCE = "(?:" + "|".join(RES) + ")"
VECTOR = r"(?:[0-9]{1,2} ){4}[0-9]{1,2}"
EXCHANGE = f"supply {VECTOR} receive {VECTOR}"
MOVE = re.compile("|".join([
    "roll|done|undo|buy-develop", r"play-develop \d{1,2}",
    r"build (?:settlement|city|road) [0-6] [0-6] [0-5]",
    "move-robber [0-6] [0-6]|rob 1", f"monopoly {RESOURCE}",
    f"(?:discard|plenty) {VECTOR}",
    f"maritime-trade [234] supply {RESOURCE} receive {RESOURCE}",
    f"domestic-trade call {EXCHANGE}", "domestic-trade finish",
    rf"domestic-trade accept player [01] quote \d{{1,5}} {EXCHANGE}",
    rf"domestic-quote quote \d{{1,5}} {EXCHANGE}",
    r"domestic-quote delete \d{1,5}|domestic-quote finish",
]))


def island(game):
    """The chits skip the desert, the tile sequence includes it."""
    numbers = next(s.split()[1] for s in game if s.startswith("chits ")).split(",")
    rows = game[game.index("map") + 1:game.index(".")]
    tiles = [row.split(",") for row in rows]
    names = dict(h="brick", p="wool", t="lumber", f="grain", m="ore", d="desert")
    cells = sorted((int(t[1:]), x, y, t[0]) for y, row in enumerate(tiles)
                   for x, t in enumerate(row) if t[0] in names)
    chits = iter(numbers)
    for _, x, y, kind in cells:
        tiles[y][x] = names[kind] + (next(chits) if kind != "d" else "")
    return tiles


def position(kind, x, y, i):
    """Canonical identity even when a neighbor's hex was used to build."""
    dx, dy = ([(2, 0), (1, -3), (-1, -3), (-2, 0), (-1, 3), (1, 3)]
              if kind == "road" else
              [(1, -1), (0, -2), (-1, -1), (-1, 1), (0, 2), (1, 1)])[i]
    scale = 1 if kind == "road" else 2
    return kind == "road", 4*x + 2*(y%2) + scale*dx, 6*y + scale*dy


class Table:
    def __init__(self, seat):
        self.me = seat.number
        self.board = island(seat.game)
        self.pieces = {}
        self.events = deque(maxlen=32)
        self.messages = deque(maxlen=12)
        self.incoming = 0
        self.resources = [0] * 5
        self.cards = []
        self.turn = self.dice = self.robber = self.winner = None
        self.round = 0
        self.phase = "waiting"
        self.discard = 0
        self.trade = None
        self.request = Trade()
        self.opp_count = self.opp_cards = 0
        self.awards = {}
        self.soldiers = [0, 0]
        self.points = [0, 0]
        for line in seat.info:
            self.snapshot(line)

    def snapshot(self, line):
        w = line.split()
        if re.fullmatch(r"[RSC]\d+,\d+,\d+,\d+", line):
            x, y, i, p = map(int, line[1:].split(","))
            self.piece(p, {"R":"road", "S":"settlement", "C":"city"}[line[0]], x, y, i)
        elif line.startswith("RO"):
            self.robber = list(map(int, line[2:].split(",")))
        elif line.startswith("turn num "):
            self.round = int(w[2])
        elif line.startswith("player turn: "):
            self.turn = int(w[2])
        elif line.startswith("dice rolled: "):
            self.dice = int(w[2]) + int(w[3])
        elif line.startswith("state "):
            self.phase = w[1].lower()
            if self.phase in ("setup", "rsetup", "setupdouble"):
                self.turn = self.me
        elif line.startswith("playerinfo: resources: "):
            self.resources = list(map(int, w[2:]))
        elif line.startswith("playerinfo: devcard: "):
            self.cards.append(CARDS[int(w[2])])
        elif line.startswith("otherplayerinfo: ") or re.match(r"playerinfo: \d", line):
            values = list(map(int, w[1:]))
            p = self.me
            if w[0] == "otherplayerinfo:":
                p, self.opp_count, self.opp_cards = values[:3]
            self.soldiers[p] = values[-8]
            self.points[p] = sum(values[-7:-2])
            for name, flag in zip(("longest-road", "largest-army"), values[-2:]):
                if flag:
                    self.awards[name] = p

    def piece(self, player, kind, x, y, i, remove=False):
        key = position(kind, x, y, i)
        if remove and kind != "city":
            self.pieces.pop(key, None)
        else:
            self.pieces[key] = [player, "settlement" if remove else kind, x, y, i]

    def delta(self, player, amounts, sign=1):
        for i, amount in enumerate(amounts):
            if player == self.me:
                self.resources[i] += sign * int(amount)
            else:
                self.opp_count += sign * int(amount)

    def transfer(self, player, name, count):
        amounts = [0] * 5
        amounts[RES.index(name)] = count
        self.delta(player, amounts)
        self.delta(1-player, amounts, -1)

    def update(self, line):
        prefix = re.match(r"player (-?\d+) ", line)
        p = int(prefix[1]) if prefix else self.me
        body = line[prefix.end():] if prefix else line
        w = body.split()
        if body.startswith("chat "):
            self.messages.append({"seat": p, "text": body[5:]})
            if p == 1 - self.me:
                self.incoming += 1
            return
        if not w or w[0] in ("style", "is", "NOTE", "NOTE1"):
            return
        action = w[0]
        public = body
        if action in ("turn", "setup", "setup-double"):
            self.turn, self.dice, self.phase = p, None, action
            self.trade = None
            self.request.close()
            if action == "turn":
                self.round = int(w[1])
        elif action == "rolled":
            self.dice = int(w[1]) + int(w[2])
        elif action in ("built", "remove"):
            self.piece(p, w[1], *map(int, w[2:5]), remove=action == "remove")
        elif action in ("receives", "spent", "refund", "discarded", "plenty"):
            if action == "plenty" and not prefix:
                self.phase = "plenty"
                return
            self.delta(p, w[1:6], -1 if action in ("spent", "discarded") else 1)
            public = action + " " + str(sum(map(int, w[1:6])))
            if action == "discarded" and p == self.me:
                self.discard = 0
        elif action == "must-discard":
            if p == self.me:
                self.discard = int(w[1])
            self.phase = "discard"
        elif action in ("you-are-robber", "is-robber", "rob"):
            self.phase = action
        elif action in ("moved-robber", "unmoved-robber"):
            self.robber = list(map(int, w[1:3]))
            if p != self.me:
                self.phase = "turn"
        elif action in ("robber-done", "discard-done"):
            self.phase = "turn"
        elif action == "stole":
            self.transfer(p, w[1], 1)
            public = "stole a card"
        elif action == "monopoly":
            self.transfer(p, w[2], int(w[1]))
        elif action == "bought-develop":
            if p == self.me:
                self.cards.append(CARDS[int(w[1])])
            else:
                self.opp_cards += 1
            public = action
        elif action == "play-develop":
            if p == self.me:
                self.cards.pop(int(w[1]))
            else:
                self.opp_cards -= 1
            card = int(w[2])
            if card == 8:
                self.soldiers[p] += 1
            elif 3 <= card <= 7:
                self.points[p] += 1
            else:
                self.phase = CARDS[card]
        elif action == "maritime-trade":
            change = [0] * 5
            change[RES.index(w[3])] -= int(w[1])
            change[RES.index(w[5])] += 1
            self.delta(p, change)
        elif action == "domestic-quote":
            if p == self.me:
                self.request.quote_event(w)
        elif action == "domestic-trade":
            if w[1] == "call":
                self.trade = body
                if p != self.me:
                    self.request.opened(w)
            elif w[1] == "finish":
                self.trade = None
                self.request.close()
            elif w[1] == "accept":
                if p != self.me:
                    self.request.accepted(int(w[5]))
                for i, r in enumerate(RES):
                    self.transfer(p, r, int(w[7+i])-int(w[13+i]))
        elif action in ("longest-road", "largest-army"):
            self.awards[action] = p
        elif action == "won":
            self.winner, self.phase = p, "over"
        elif action == "OK" and self.phase in ("plenty", "monopoly", "roads"):
            self.phase = "turn"
        elif action not in ("ERR", "has", "OK"):
            return
        self.events.append(f"{p} {public}")

    def allowed(self, move):
        if self.winner is not None or not MOVE.fullmatch(move):
            return False
        if move.startswith("discard "):
            return bool(self.discard)
        if move.startswith("domestic-trade accept "):
            return (self.turn == self.me and self.trade is not None
                    and int(move.split()[3]) == 1 - self.me)
        if move.startswith("domestic-quote "):
            return (self.turn == 1 - self.me and self.request.call is not None
                    and self.request.response != "declined")
        if move.startswith(("move-robber ", "build ")):
            if move.startswith("build "):
                _, kind, x, y, _ = move.split()
                return self.turn == self.me and self.board[int(y)][int(x)] != "-"
            x, y = map(int, move.split()[1:])
            if self.board[y][x].startswith(("-", "s", "desert")):
                return False
        return self.turn == self.me

    def report(self, mode):
        if mode == "messages":
            return {"messages": list(self.messages)}
        if mode == "hand":
            return {"resources": dict(zip(RES, self.resources)), "cards": self.cards}
        score = self.points.copy()
        for owner, kind, *_ in self.pieces.values():
            score[owner] += {"city": 2, "settlement": 1, "road": 0}[kind]
        for owner in self.awards.values():
            if owner in (0, 1):
                score[owner] += 2
        result = dict(seat=self.me, active=self.turn, round=self.round,
                      public_score=score, chat_count=len(self.messages), incoming=self.incoming,
                      phase=self.phase, rolled=self.dice, robber=self.robber,
                      discard=self.discard, trade=self.trade, winner=self.winner,
                      trade_request=self.request.report(),
                      my_counts=[sum(self.resources), len(self.cards)],
                      other_counts=[self.opp_count, self.opp_cards],
                      soldiers=self.soldiers, revealed_points=self.points,
                      awards=self.awards, recent=list(self.events)[-12:])
        if mode == "board":
            result.update(map=self.board, pieces=list(self.pieces.values()))
        return result
