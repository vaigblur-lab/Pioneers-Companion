"""One local Pioneers 15 player. No AI, spectator, admin or GUI connection."""
import re
import select
import socket
import time


class Seat:
    def __init__(self, port, name, number):
        self.sock = socket.create_connection(("127.0.0.1", port), 3)
        self.buffer = b""
        self.number = number
        try:
            self.expect("version report")
            self.send("version 15")
            self.expect("status report")
            self.send("status reconnect " + name)
            welcome = self.line()
            if not welcome.startswith(f"player {number} of 2, welcome to pioneers server "):
                raise ValueError("Expected seat unavailable. No game information requested.")
            self.expect(f"player {number} is {name}")
            self.send("players")
            self.players = self.until(".")
            self.send("game")
            self.game = self.until("end")
            self.send("gameinfo")
            self.info = self.until("end")
            self.send("start")
            self.expect("OK")
        except BaseException:
            self.close()
            raise

    def send(self, command):
        if not re.fullmatch(r"[a-zA-Z0-9_ -]{1,180}", command):
            raise ValueError("Expected a single command")
        self.sock.sendall((command + "\n").encode("ascii"))

    @staticmethod
    def validate_chat(text):
        data = text.encode("utf-8")
        if not text.strip() or not text.isprintable() or len(data) > 496:
            raise ValueError("Use a single printable chat line of up to 496 UTF-8 bytes.")

    def chat(self, text):
        self.validate_chat(text)
        data = text.encode("utf-8")
        self.sock.sendall(b"chat " + data + b"\n")

    def line(self):
        while b"\n" not in self.buffer:
            data = self.sock.recv(16384)
            if not data:
                raise EOFError("Game connection closed")
            self.buffer += data
            if len(self.buffer) > 65536:
                raise ValueError("Oversized game message")
        line, self.buffer = self.buffer.split(b"\n", 1)
        return line.rstrip(b"\r").decode("utf-8", errors="replace")

    def expect(self, expected):
        line = self.line()
        if line != expected:
            raise ValueError(f"Expected {expected!r}, got {line!r}")

    def until(self, terminator):
        result = []
        for _ in range(1024):
            line = self.line()
            if line == terminator:
                return result
            result.append(line)
        raise ValueError("Incomplete server snapshot")

    def read(self, wait=0.0, quiet=0.035):
        lines = []
        deadline = time.monotonic() + wait + 1
        while b"\n" in self.buffer or select.select([self.sock], [], [], wait)[0]:
            if lines and not self.buffer and not self.sock.recv(1, socket.MSG_PEEK):
                break  # return the final win announcement before closing
            line = self.line()
            if line == "hello":
                self.send("yes")
                continue
            if line != "yes":
                lines.append(line)
            if time.monotonic() > deadline:
                break
            wait = quiet
        return lines

    def close(self):
        self.sock.close()
