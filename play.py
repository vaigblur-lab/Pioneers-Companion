"""Windows launcher for a two-player Pioneers table with a windowless Red seat."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from red import Player, Seat, marker, request, start, wait_for_red


HERE = Path(__file__).resolve().parent
ACTIVE = marker(0).with_name("companion-game.json")
REQUIRED = ("pioneers.exe", "pioneers-server-console.exe", "games/pioneers/default.game")
SILENT = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def installation(folder):
    if sys.platform != "win32" or not Path(sys.executable).with_name("pythonw.exe").is_file():
        raise RuntimeError("Use Windows Python 3.13 with pythonw.exe.")
    folders = [Path(folder)] if folder else [
        base / "pioneers-15.6-portable" for base in (HERE, HERE.parent, Path.home() / "Downloads")]
    for root in folders:
        if all((root / item).is_file() for item in REQUIRED):
            return root.resolve()
    raise RuntimeError("Extract Pioneers 15.6 portable and use --folder pointing to the folder with pioneers.exe.")


@contextmanager
def table(root):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    path = marker(port)
    if path.exists():
        raise RuntimeError("This port has a Red seat already. Retry with a fresh port.")
    server = subprocess.Popen(
        [root / REQUIRED[1], "--port", str(port), "--players", "2", "--fixed-seating-order",
         "--empty-timeout", "60", "--file", root / REQUIRED[2]],
        cwd=root, creationflags=subprocess.CREATE_NO_WINDOW, **SILENT)
    connected = False
    try:
        time.sleep(.8)
        if server.poll() is not None:
            raise RuntimeError("The local Pioneers server could not start.")
        result = start(port, "Red", path)
        connected = True
        if result["seat"] != 0 or result["active"] is not None:
            raise RuntimeError("Unexpected initial seat. Stopping this test table.")
        yield port
    finally:
        try:
            if connected and path.exists():
                request(path, "stop")
        except (EOFError, OSError, TimeoutError):
            pass
        finally:
            if server.poll() is None:
                server.terminate()
            server.wait(5)


def active():
    if ACTIVE.exists():
        info = json.loads(ACTIVE.read_text())
        try:
            request(marker(info["port"]), "status")
        except (FileNotFoundError, ConnectionRefusedError):
            return None
        return info
    return None


def host(root, minutes, reply):
    info = None
    try:
        with table(root) as port:
            blue = subprocess.Popen([root / REQUIRED[0], "--server", "127.0.0.1", "--port",
                                     str(port), "--name", "Blue"], cwd=root, **SILENT)
            try:
                for _ in range(200):
                    if blue.poll() is not None:
                        raise RuntimeError("The graphical client closed during startup.")
                    status = request(marker(port), "status")
                    if status["active"] == 0 and status["phase"] == "setup":
                        break
                    time.sleep(.1)
                else:
                    raise RuntimeError("Blue did not join within 20 seconds.")
                info = dict(port=port, minutes=minutes)
                temp = ACTIVE.with_suffix(f".{port}.tmp")
                temp.write_text(json.dumps(info))
                temp.replace(ACTIVE)
                reply.write_text(json.dumps(info))
                blue.wait()
            finally:
                if blue.poll() is None:
                    blue.terminate()
                    blue.wait(5)
    except Exception as exc:
        if reply.parent.exists():
            reply.write_text(json.dumps({"error": str(exc)}))
    finally:
        if info and ACTIVE.exists() and json.loads(ACTIVE.read_text()) == info:
            ACTIVE.unlink(missing_ok=True)


def launch(root, minutes):
    with tempfile.TemporaryDirectory() as tmp:
        reply = Path(tmp) / "startup.json"
        child = subprocess.Popen(
            [Path(sys.executable).with_name("pythonw.exe"), "-B", Path(__file__).resolve(),
             "_host", str(root), str(minutes), str(reply)],
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
            **SILENT)
        for _ in range(400):
            if reply.exists():
                try:
                    return json.loads(reply.read_text())
                except json.JSONDecodeError:
                    pass
            if child.poll() is not None:
                raise RuntimeError("The game launcher exited. Run check before retrying.")
            time.sleep(.1)
    raise RuntimeError("Startup unconfirmed. Check status and the Blue window before retrying.")


def smoke_test(root):
    with table(root) as port:
        path = marker(port)
        blue = Player(Seat(port, "BlueTest", 1))
        try:
            if wait_for_red(path, 3)["event"] != "red":
                raise RuntimeError("Red did not get setup.")
            if not request(path, "say Ready?").get("chat_confirmed"):
                raise RuntimeError("Chat confirmation missing.")
            blue.poll(.3)
            if blue.table.messages[-1]["text"] != "Ready?":
                raise RuntimeError("Blue did not receive the greeting.")
            for move in ("build settlement 2 3 0", "build road 2 3 0", "done"):
                result = request(path, move)
                if "error" in result:
                    raise RuntimeError(str(result["error"]))
            if result["active"] != 1 or wait_for_red(path, 0, 0)["event"] != "timeout":
                raise RuntimeError("Blue handoff or pause failed.")
            blue.command("say Yes!")
            if wait_for_red(path, 2, 0)["event"] != "message":
                raise RuntimeError("Blue chat did not wake the wait.")
        finally:
            blue.seat.close()
    return {"test": "passed", "checks": "server, Red, setup, handoff, timeout, two-way chat"}


def main():
    if sys.argv[1:2] == ["_host"]:
        host(Path(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4]))
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", help="Path to the portable Pioneers folder")
    parser.add_argument("--minutes", type=int, default=5, help="Idle minutes for a new match")
    parser.add_argument("command", nargs="*", help="check, test, new, status, wait N or a Red move")
    args = parser.parse_args()
    move = " ".join(args.command) or "status"
    if move in ("check", "test", "new"):
        root = installation(args.folder)
        if move == "check":
            result = {"installation": str(root), "python": sys.version.split()[0]}
        elif move == "test":
            result = smoke_test(root)
        elif active():
            raise RuntimeError("A game is already open. Use status to resume.")
        else:
            if args.minutes < 1:
                parser.error("Choose a positive whole number of minutes.")
            result = launch(root, args.minutes)
    else:
        info = active()
        if not info:
            raise RuntimeError("No active companion game. Use new to start.")
        path = marker(info["port"])
        if move.startswith("wait "):
            result = wait_for_red(path, 60 * info["minutes"], int(move[5:]))
        elif move == "stop":
            raise RuntimeError("Close the Blue window to end this game.")
        else:
            result = request(path, move)
            if move == "status":
                result.update(info)
    print(json.dumps(result))
    if "error" in result:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, ValueError, OSError, EOFError) as exc:
        print(json.dumps({"error": str(exc) or "Connection closed."}))
        sys.exit(1)
