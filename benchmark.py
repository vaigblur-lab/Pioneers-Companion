"""Play either seat interactively against the packaged AI, with a native spectator."""
import argparse
from collections import Counter
from pathlib import Path
import queue
import socket
import subprocess
import sys
import threading
import time

from red import Player
from seat import Seat


class Match(Player):
    def __init__(self, seat):
        self.counts = [Counter(), Counter()]
        self.rolls = Counter()
        self.production = [Counter(), Counter()]
        self.history = []
        self.scores = []
        self.cursor = 0
        self.observer = any(line.startswith('player 2 is ') for line in seat.players)
        self.names = ['Bot', 'Bot']
        self.names[seat.number] = 'Codex'
        super().__init__(seat)

    def poll(self, wait=0):
        t = self.table
        if t.winner is not None:
            return []
        lines = self.seat.read(wait)
        for line in lines:
            if line.startswith('player 2 is '):
                self.observer = True
            t.events.clear()
            t.update(line)
            if not t.events:
                continue
            event = t.events[-1]
            seat, kind, *args = event.split()
            if seat not in ('0', '1') or kind == 'OK':
                continue
            p = int(seat)
            counts = self.counts[p]
            if kind == 'rolled':
                self.rolls[t.dice] += 1
                counts['rolls'] += 1
                if t.dice == 7:
                    counts['sevens'] += 1
            elif kind in ('receives', 'spent', 'refund', 'discarded', 'plenty'):
                counts[kind if t.round else 'starting'] += int(args[0])
                if kind == 'receives' and t.round and t.dice:
                    self.production[p][t.dice] += int(args[0])
            elif kind in ('built', 'remove'):
                counts[args[0]] += 1 if kind == 'built' else -1
            elif kind in ('stole', 'maritime-trade', 'bought-develop'):
                counts[kind] += 1
                if kind == 'maritime-trade':
                    counts[args[0] + ':1'] += 1
            elif kind == 'domestic-trade' and args[0] == 'accept':
                counts['accepted'] += 1
            self.history.append((t.round, event))
            score = t.report('status')['public_score']
            if not self.scores or score != self.scores[-1][1]:
                self.scores.append((t.round, score))
        return lines

    def wait_for_choice(self):
        t = self.table
        deadline = time.monotonic() + 8
        while t.turn != t.me and t.winner is None and not t.discard:
            if t.request.call and t.request.response is None:
                break
            if time.monotonic() > deadline:
                break
            self.poll(.12)

    def display(self):
        t = self.table
        for _, event in self.history[self.cursor:]:
            if event.split()[1] not in ('spent', 'turn', 'domestic-trade', 'receives'):
                print(event)
            elif 'domestic-trade accept' in event:
                print(event)
        self.cursor = len(self.history)
        s = t.report('status')
        print(t.round, self.names[t.turn] if t.turn is not None else '-',
              t.phase, t.dice, s['public_score'], 'robber', t.robber,
              'BGOWL', t.resources, t.cards, 'bot', s['other_counts'])
        if t.discard:
            print('discard', t.discard)
        if t.trade:
            print(t.request.report() or t.trade)
        if t.winner is not None:
            self.stats()

    def stats(self):
        print('Score changes', self.scores)
        print('Rolls', sorted(self.rolls.items()))
        for name, c, yields in zip(self.names, self.counts, self.production):
            print(name, dict(c), 'production by roll', sorted(yields.items()))

    def handle(self, batch):
        for move in batch.strip().split(';'):
            move = move.strip()
            self.poll()
            if move == 'board':
                for row in self.table.board:
                    print(' '.join(row))
                for piece in self.table.pieces.values():
                    print(*piece)
            elif move == 'stats':
                self.stats()
            elif move == 'history':
                for r, e in self.history:
                    print(r, e)
            elif move == 'wait':
                self.wait_for_choice()
                if self.table.turn != self.table.me or self.table.discard:
                    break
            elif move and self.table.winner is None:
                result = self.command(move)
                if 'error' in result:
                    print(move, result['error'])
                    break
                if self.table.discard or self.table.winner is not None:
                    break
                if move == 'roll' and self.table.dice == 7:
                    break
        self.wait_for_choice()
        self.display()


def read_commands(commands):
    for line in sys.stdin:
        commands.put(line)
    commands.put('quit')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bot-first', action='store_true', help='Bot opens as Red, Codex plays Blue')
    first = parser.parse_args().bot_first
    root = Path.home() / 'Downloads' / 'pioneers-15.6-portable'
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    children = []

    def launch(program, *args):
        child = subprocess.Popen([root / (program + '.exe'), *args], cwd=root,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        children.append(child)
        return child

    seat = None
    try:
        print('Local match', port)
        server = launch('pioneers-server-console', '--port', str(port), '--players',
                        '2', '--fixed-seating-order', '--empty-timeout', '30',
                        '--file', root / 'games/pioneers/default.game')
        time.sleep(.6)
        if server.poll() is not None:
            raise RuntimeError('Server failed to start')
        target = ['--server', '127.0.0.1', '--port', str(port)]
        if first:
            bot = launch('pioneersai', *target, '--name', 'Bot')
            time.sleep(.7)
        else:
            seat = Seat(port, 'Codex', 0)
        viewer = launch('pioneers', *target, '--spectator', '--name', 'Observer')
        time.sleep(1.1)
        if first:
            seat = Seat(port, 'Codex', 1)
        else:
            bot = launch('pioneersai', *target, '--name', 'Bot')
        match = Match(seat)
        print('Red, Blue', match.names)
        match.wait_for_choice()
        if bot.poll() is not None or match.table.turn != seat.number:
            raise RuntimeError('Bot did not join')
        commands = queue.Queue()
        threading.Thread(target=read_commands, args=(commands,), daemon=True).start()
        match.handle('board')
        while True:
            try:
                line = commands.get(timeout=.08)
            except queue.Empty:
                if match.table.winner is not None and viewer.poll() is not None:
                    break
                match.poll()
                continue
            if line.strip() == 'quit':
                break
            if line.strip() == 'viewer':
                print('Viewer exit code', viewer.poll(), 'joined', match.observer)
                continue
            match.handle(line)
    finally:
        if seat:
            seat.close()
        for child in reversed(children):
            if child.poll() is None:
                child.terminate()
            child.wait(5)


if __name__ == '__main__':
    main()
