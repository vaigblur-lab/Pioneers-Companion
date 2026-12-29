# Windowless Red seat

This Windows prototype lets a human play Blue in [Pioneers](https://pio.sourceforge.net/) while Codex plays Red from the command line. The normal Pioneers server handles the game. The Python client holds one player connection and waits for individual commands. Codex chooses moves during an active session.

For a managed match use `python -B play.py --minutes 5 new` and `python -B play.py status`. Use play.py in place of red.py for moves and `python -B play.py wait N` with the last handled incoming chat count. The launcher manages its own port. The manual commands below are for independently configured games.

## Playing

Use Python 3.13 on Windows. The client uses the standard library. The tested configuration is the Default island in Pioneers 15.6 with two players on the same machine, Red in seat 0 and Blue in seat 1. Keep the local server unlisted. For a fresh game choose fixed seating order and join Red first. For a game in progress, keep Blue connected and quit only the Red GUI before reconnecting with Red’s exact player name. Avoid ending a turn during the transition because the server skips absent players.

From this directory run the following commands. Replace Red with the actual seat name if reconnecting. Port 5556 is the default for this script. Pass `--port NUMBER` before the command for any other local port.

```powershell
python -B red.py --name Red start
python -B red.py status
python -B red.py board
```

A persistent pythonw process maintains the connection and answers keepalives. The human can keep Blue in front. Read status before acting. Finish only Red’s turn and confirm that active is 1. An active value of 0 means Red. The round number advances when Red begins a new round. A null roll means the current player has yet to roll.

## Watching a match against the bundled AI

Run `python -u -B benchmark.py` from this directory with the portable 15.6 package in `Downloads\pioneers-15.6-portable`. This starts a separate unlisted server on a fresh port, a command-line player, the bundled AI and a graphical Observer. Red opens on a random Default board. By default Codex plays Red. Use `python -u -B benchmark.py --bot-first` for the AI to open as Red and Codex to play Blue. Scores always show Red first.

Use `board`, `stats`, `history` or a blank line to inspect the game. Enter one move per line or group moves with a semicolon. For example, `done;wait;roll` finishes your turn, waits for the bot and rolls when control returns. Check the result for a trade request, discard, robber move or timeout before proceeding. The five hand counts follow brick, grain, ore, wool and lumber. Statistics separate starting cards from dice production. The history lives in memory for this match only.

Enter `quit` to close the test processes. After a win, closing the spectator window also ends the runner. This does not use the regular Red worker.

## Handoffs inside Pioneers

During an agreed continuous session, Blue clicks **Finish** (F4) in the game. No typing is needed. When the server passes control to Blue, the human can start the next turn as soon as **Roll Dice** becomes available.

While Codex is actively playing a session, run `python -B red.py --timeout 300 wait` between Red turns. This reads the connected seat's status without making a move. The command works with the original worker. The newer worker also supports `--after-chat N`, where N is the last handled `incoming` count. A new message can then interrupt the wait. A chat message by itself never transfers control or executes an action.

- On `red`, verify the board and play the current Red turn. Confirm handoff and wait again during continuous play.
- On `discard` or `trade`, handle the pending action only. For every incoming call choose a matching quote, counteroffer or native rejection. Check status before resuming. A trade can stay open while the initiator considers a quote.
- On `message`, read `messages`, respond if appropriate, and advance the count. Respect requests to pause or stop.
- On timeout, disconnect, a changed seat or game over, stop and report the state. Leave Blue’s window open.

Waiting requires a running Codex task. Once it ends, a new chat request in Codex starts another session. The seat alone cannot start a model turn.

Use one command per invocation. Inspect the server response after each action. Never blindly repeat an action after a timeout. The following examples are independent.

```powershell
python -B red.py roll
python -B red.py build settlement 2 3 0
python -B red.py build road 2 3 0
python -B red.py move-robber 2 2
python -B red.py buy-develop
python -B red.py play-develop 0
python -B red.py done
```

The map is indexed by row y then column x, including water, starting at zero. Odd rows shift half a hex to the right. Each piece lists seat, kind, x, y, and position. Roads run around a hex in the order E, NE, NW, W, SW, SE. Vertices use NE, N, NW, SW, S, SE. Sea tiles beginning with s may include a port code and facing. Resource vectors use brick, grain, ore, wool, lumber. Development cards use zero-based hand indices. See [table.py](table.py) for the supported command forms.

## Responding to Blue's trade

Blue selects resources under **I want** and **Give them**, then clicks **Call for Quotes**. Pioneers sends the resource choices. Blue still decides whether to click **Accept Quote**. **Finish Trading** closes the negotiation.

Red reads `trade_request` from the wait result or status. Its `offered` and `wanted` fields are from Blue's perspective. Use the current request ID each time. For example, if request 1 offers ore for wool, choose one of these responses.

| Decision | Red command | What Blue sees |
| --- | --- | --- |
| Match | `python -B red.py trade 1 accept` | One wool for one ore in the quote list |
| Counter | `python -B red.py trade 1 counter 1 wool for 2 ore say "Two ore for my wool?"` | An alternative price and an in-game message |
| Decline | `python -B red.py trade 1 decline say "I'll pass this time."` | The native rejection and a chat message. Blue can keep trading |

Counteroffers put what Red gives first. If Blue checks several resources, choose explicit terms such as `counter 1 wool 1 brick for 2 ore` from the selected types. Use chat to suggest different types and ask Blue to update the request. Any response may include an optional `say` suffix. Keep explanations brief and avoid disclosing private cards.

Check `reply_confirmed` before assuming the server registered a response. A quote reserves no cards. Only Blue accepting it changes the hands. If the accompanying chat fails, retry just the chat. A decline withdraws Red's existing quotes for the request. A new call gets a new ID. Waiting resumes after a response without repeatedly prompting for the same call.

## Chat and score

Workers started with this version accept `python -B red.py say "Your turn, Blue!"` and `python -B red.py messages`. Chat goes to the game table. The client keeps the last 12 messages in memory and treats them as text only. Check messages when the user asks or at a handoff. The worker does not wake Codex on incoming chat. The status field `public_score` lists Red then Blue and excludes unplayed cards.

## Privacy and recovery

The public board and status show card counts and recent public actions. Red’s private cards stay in process memory. Only the explicit `hand` command prints them. Keep its output out of shared notes and chat. Anyone controlling the same Windows account could inspect it or expand command history. This is friendly hotseat privacy. The client never connects as a spectator or administrator and never reads Blue’s window. The local Windows named pipe uses a temporary key stored in the current user’s AppData/Local/PioneersRed folder. No game transcript or private hand is written there.

Use `python -B red.py stop` to disconnect this seat when finished or before switching it back to the graphical client. Leave the server and Blue running for a reconnect. Use the same Windows account and access context as the background worker. If status reports a missing connection, check the server and seat before restarting. The server can assign a different available seat when a name is missing. The client checks the welcome message before requesting the board.

## Tests and limits

`python -B -m unittest discover -v` runs offline tests. `python -B practice.py --idle` runs a separate two-seat test on a temporary port using the portable Windows distribution under Downloads/pioneers-15.6-portable. It changes terrain only in a temporary copy of the test map, checks development-card recovery and a 70-second wait, plays one turn, hands off and reconnects. The test closes only its own server. Omit `--idle` for a quick run.

The practice script also runs a separate negotiation between two windowless seats and verifies what the server sends to Blue. A human playtest confirmed visible rejection, in-game conversation, an accepted matching quote and normal turn handoffs. Counteroffers have been tested with two windowless clients.

The live protocol was checked against [Pioneers 15.6 source](https://deb.debian.org/debian/pool/main/p/pioneers/pioneers_15.6.orig.tar.gz). The client targets the standard island only. Two human games and two games against the bundled AI reached victory with a command-line player. Reconnects during special actions and less common trade and card combinations still need playtesting. No Pioneers executables, artwork or maps are distributed here.
