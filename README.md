# Pioneers Companion · Windows playtest 0.1

Play a two-player game of Pioneers against Codex. You play Blue in the usual game window. Codex plays Red through a separate client. Trade, talk and click **Finish** without switching windows during an active session.

This independent experiment uses your existing Codex session to make decisions. The download contains Python source and instructions. It includes no model, API key, Pioneers software, artwork or board files. A session can use Codex allowance and may require permission to launch local programs.

## First game

1. Use a Windows PC with [Pioneers 15.6 portable](https://pio.sourceforge.net/), [Python 3.13 for Windows](https://www.python.org/downloads/windows/) including pythonw, and Codex with permission to run local commands. Extract both ZIPs. The easiest layout puts `pioneers.exe` directly inside `Downloads\pioneers-15.6-portable`. The launcher also checks for that folder inside or beside the Companion project.
2. Open the extracted folder containing `play.py` as a project in Codex. Review the files before running them. If you installed Pioneers elsewhere, include its folder path in your request.
3. Send this request in Codex.

> Read AGENTS.md and play Pioneers with me. Check the installation and start a new game. You play Red. Wait up to five minutes between turns and answer me in game chat.

You can substitute another whole number of minutes. Leave the Codex task running.

**Maximize the game window** when it opens. Look for your blue player panel and the score under **Player summary** on the left. Chat and the game log are on the right. If you see “Error starting beep”, the audible turn alert failed. You can keep playing. Follow the prompts at the bottom of the window.

Red greets you and opens. When the game asks you to place pieces, build **two settlements and two adjoining roads**, one road at each settlement. Click **Finish**. On normal turns roll, trade and build, then click **Finish** again. First to ten points wins.

## At the table

- **Trade** by selecting what you want and what you can offer, then clicking **Call for Quotes**. A quote is an offer. Click **Accept Quote** to exchange cards, then **Finish Trading** to return. A chat promise alone moves no cards.
- **Ask for the score** in game chat. Red can report public points. Unrevealed cards may change the outcome.
- **Pause** by saying “pause” in game chat or in Codex. After an idle timeout, the game can stay open. Return to the same Codex project and say “Resume our Pioneers game.” A paused Codex task cannot hear the game.
- **End** by closing the Blue game window. This ends the local match and stops its helper processes. There is no saved game. Keep the window open if you want to resume.

## What to expect

The test configuration is one Windows PC, a randomized Default island, ten points, and Red opening. The launcher starts an unlisted server on a fresh port. Clients use 127.0.0.1. The server may also listen on other interfaces. Use a trusted network and leave inbound firewall rules unchanged.

The Red client sees its own hand and public play, without reading your screen. Codex receives game events, chat and Red's cards as task context. Tool output can reveal Red's cards to anyone following the Codex session. Stay in Pioneers for a fair game and keep personal information out of chat.

## Acknowledgments

Pioneers Companion builds on the work of the developers and contributors of [Pioneers](https://pio.sourceforge.net/), a free and open-source implementation of the classic settlement and trading board game.

Special thanks to Dave Cole, Roland Clobus, Bas Wijnen, and all the developers, maintainers, translators, artists, and contributors who have made Pioneers available to the community.

Pioneers Companion is an independent project and is not affiliated with or endorsed by the Pioneers development team.

## License

Pioneers Companion is released under the [MIT License](LICENSE).

Pioneers is distributed separately under the GNU General Public License. All rights in Pioneers remain with their respective copyright holders.

This is an early playtest. Moves may take time. If play stalls, ask Codex to inspect status before repeating a move. Report the game phase, expected behavior, observed behavior and any error, omitting private cards, chat, account details and local paths. In particular, please tell us whether you finished a game without manually prompting Red each turn.

For a setup check without starting a game, run `python -B play.py check` in this folder. A custom location works with `python -B play.py --folder "D:\Games\pioneers-15.6-portable" check`. The optional `python -B play.py test` uses a temporary server and two windowless seats. See [technical notes](TECHNICAL.md) for protocol and test details.
