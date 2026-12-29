"""Windowless local Red seat and command line for Pioneers 15.6 on Windows."""
import argparse
import json
import os
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Listener
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time

from seat import Seat
from table import Table


class Player:
    def __init__(self, seat):
        self.seat = seat
        self.table = Table(seat)
        self.poll(.15)

    def poll(self, wait=0):
        lines = self.seat.read(wait)
        for line in lines:
            self.table.update(line)
        return lines

    def say(self, text):
        try:
            self.seat.chat(text)
        except ValueError as exc:
            return {"error": str(exc)}
        lines = self.poll(1.25)
        if f"player {self.seat.number} chat {text}" not in lines:
            return {"error": "No chat confirmation. Check messages before retrying."}
        return {"chat_confirmed": True}

    def command(self, move):
        self.poll()
        if move in ("status", "board", "hand", "messages"):
            return self.table.report(move)
        if move.startswith("say "):
            return self.say(move[4:])
        explanation = ""
        if move.startswith("trade "):
            try:
                move, explanation = self.table.request.prepare(move, self.table.resources)
                if explanation:
                    Seat.validate_chat(explanation)
            except ValueError as exc:
                return {"error": str(exc)}
        if not self.table.allowed(move):
            return {"error": "Wrong turn or unsupported action. Nothing sent."}
        self.seat.send(move)
        lines = self.poll(1.25)
        if move.startswith("domestic-quote ") and move in lines:
            # Only explain a confirmed reply. A chat failure must not resend a trade.
            chat = self.say(explanation) if explanation else {}
            result = self.table.report("status")
            result["reply_confirmed"] = True
            if explanation:
                result["chat_confirmed"] = chat.get("chat_confirmed", False)
                if "error" in chat:
                    result["warning"] = chat["error"]
            return result
        result = self.table.report("status")
        if not lines or move.startswith("domestic-quote "):
            result["error"] = "No reply yet. Check status before doing anything else."
        for line in lines:
            if line.startswith("ERR"):
                result["error"] = line
        return result


def marker(port):
    # Keep the private pipe credentials out of the shared Documents folder.
    return Path.home() / "AppData/Local/PioneersRed" / f"{port}.json"


def request(path, move):
    config = json.loads(path.read_text())
    with Client(config["pipe"], family="AF_PIPE", authkey=bytes.fromhex(config["key"])) as channel:
        channel.send_bytes(move.encode("utf-8"))
        if not channel.poll(5):
            raise TimeoutError("No response. Check status before repeating any action.")
        return json.loads(channel.recv_bytes(65536))


def handoff(status, after_chat=None):
    """Choose a reason to return control to the caller. Never execute chat."""
    if status["winner"] is not None:
        return "game-over"
    if status["discard"]:
        return "discard"
    if after_chat is not None and status.get("incoming", 0) > after_chat:
        return "message"
    if (status["trade"] and status["active"] != status["seat"]
            and not (status.get("trade_request") or {}).get("response")):
        return "trade"
    if status["active"] == status["seat"]:
        return "red"
    return None


def wait_for_red(path, seconds, after_chat=None):
    # Wait in the caller so the seat can still answer keepalives and other requests.
    deadline = time.monotonic() + seconds
    original = path.read_bytes()
    while True:
        if path.read_bytes() != original:
            return {"event": "seat-changed"}
        status = request(path, "status")
        event = handoff(status, after_chat)
        remaining = deadline - time.monotonic()
        if event or remaining <= 0:
            return {"event": event or "timeout", "status": status}
        time.sleep(min(.75, remaining))


def serve(port, name, path):
    key = secrets.token_bytes(32)
    pipe = r"\\.\pipe\pioneers-red-" + secrets.token_hex(16)
    seat = Seat(port, name, 0)
    try:
        player = Player(seat)
        lock = threading.Lock()
        stop = threading.Event()
        with Listener(pipe, family="AF_PIPE", authkey=key) as listener:
            def listen():
                while not stop.is_set():
                    try:
                        with listener.accept() as channel:
                            if not channel.poll(3):
                                continue
                            move = channel.recv_bytes(1024).decode("utf-8")
                            with lock:
                                if move == "stop":
                                    result = {"stopping": True}
                                    stop.set()
                                else:
                                    result = player.command(move)
                            channel.send_bytes(json.dumps(result).encode())
                    except (AuthenticationError, OSError, EOFError, UnicodeError):
                        continue
                    except Exception:
                        stop.set()
                        raise

            threading.Thread(target=listen, daemon=True).start()
            temp = path.with_suffix(f".{os.getpid()}.tmp")
            temp.write_text(json.dumps(dict(pipe=pipe, key=key.hex(), pid=os.getpid())))
            temp.replace(path)
            try:
                while not stop.wait(.12):
                    with lock:
                        player.poll()
            finally:
                if path.exists() and json.loads(path.read_text())["pipe"] == pipe:
                    path.unlink()
    finally:
        seat.close()


def start(port, name, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            return request(path, "status")
        except (FileNotFoundError, ConnectionRefusedError):
            path.unlink(missing_ok=True)
    child = subprocess.Popen(
        [Path(sys.executable).with_name("pythonw.exe"), "-B", Path(__file__).resolve(),
         "--port", str(port), "--name", name, "serve"],
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if path.exists():
            return request(path, "status")
        if child.poll() is not None:
            raise RuntimeError("Red did not connect. Check the server, player name and seat.")
        time.sleep(.08)
    raise TimeoutError("Startup uncertain. Check status.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5556)
    parser.add_argument("--name", default="Red")
    parser.add_argument("--timeout", type=int, default=300, help="Seconds to wait for Red")
    parser.add_argument("--after-chat", type=int, help="Also return after this incoming message count")
    parser.add_argument("command", nargs="*", help="start, status, wait, board, hand, messages, say, trade ID accept|counter|decline, stop or one game move")
    args = parser.parse_args()
    path = marker(args.port)
    move = " ".join(args.command) or "status"
    if move == "serve":
        serve(args.port, args.name, path)
        return
    if move == "start":
        result = start(args.port, args.name, path)
    else:
        if not path.exists():
            parser.error("No active Red client on this port.")
        if move == "wait":
            try:
                result = wait_for_red(path, args.timeout, args.after_chat)
            except (OSError, EOFError, AuthenticationError):
                result = {"event": "disconnected"}
        else:
            result = request(path, move)
    print(json.dumps(result))
    if "error" in result:
        sys.exit(1)


if __name__ == "__main__":
    main()
