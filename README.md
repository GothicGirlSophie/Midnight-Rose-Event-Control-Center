# 🥀 Midnight Rose Event Control Center

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/PySide6-Qt_6-41CD52?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/OS-Windows-0078D4?style=for-the-badge" alt="Windows">
  <img src="https://img.shields.io/badge/OBS_Studio-33-53265F?style=for-the-badge&logo=obsstudio&logoColor=white" alt="OBS Studio">
  <br>
  <img src="https://img.shields.io/badge/Twitch-Helix-9146FF?style=for-the-badge&logo=twitch&logoColor=white" alt="Twitch">
  <img src="https://img.shields.io/badge/EventSub-WebSocket-A13EC3?style=for-the-badge&logo=twitch&logoColor=white" alt="EventSub">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-BD4C8C?style=for-the-badge" alt="MIT License"></a>
  <br>
  <img src="https://img.shields.io/badge/Version-0.5.2--alpha-C03893?style=for-the-badge" alt="Version">
  <img src="https://img.shields.io/badge/Status-Alpha-8957E5?style=for-the-badge" alt="Alpha Status">
</p>

<p align="center">
  <a href="https://github.com/GothicGirlSophie/Midnight-Rose-Event-Control-Center/releases"><img src="https://img.shields.io/github/v/release/GothicGirlSophie/Midnight-Rose-Event-Control-Center?include_prereleases&style=for-the-badge&color=ff65bc" alt="Latest Release"></a>
  <a href="https://github.com/GothicGirlSophie/Midnight-Rose-Event-Control-Center/stargazers"><img src="https://img.shields.io/github/stars/GothicGirlSophie/Midnight-Rose-Event-Control-Center?style=for-the-badge&logo=github&color=9146FF" alt="GitHub Stars"></a>
  <a href="https://github.com/GothicGirlSophie/Midnight-Rose-Event-Control-Center/forks"><img src="https://img.shields.io/github/forks/GothicGirlSophie/Midnight-Rose-Event-Control-Center?style=for-the-badge&logo=github&color=a855f7" alt="GitHub Forks"></a>
  <a href="https://github.com/GothicGirlSophie/Midnight-Rose-Event-Control-Center/issues"><img src="https://img.shields.io/github/issues/GothicGirlSophie/Midnight-Rose-Event-Control-Center?style=for-the-badge&logo=github&color=c448a2" alt="GitHub Issues"></a>
</p>

A Gothic-themed desktop control center for Twitch events, featuring OBS integration, EventSub, live audio monitoring, widget management and event statistics.

**Version:** `0.5.2-alpha` · **Platform:** Windows · **Language:** Python / PySide6

> Development alpha: built for GothicGirlSophie's Midnight Rose — 24 Hours of Darkness — New Year's Eve event. This repository contains the desktop application source, not a standalone distribution of the stream overlays, private graphics or event files.

## Features

| Module | Current state |
| --- | --- |
| Dashboard | System monitor, Twitch metrics, connection states |
| Server Manager | Start, stop and monitor six local event services |
| OBS Studio | Local WebSocket connection, scene control, recording/stream controls and browser refresh |
| Audio mixer | Automatic source discovery, actual OBS audio peaks, stored source shortcuts and manual mute/fader controls |
| Twitch | Device Code OAuth for a public client, optional OS keyring storage, channel details, follower and viewer metrics |
| EventSub | Follower notifications with deduplication and reconnect handling |
| Event statistics | Local collection sessions, net follower change, session archive |
| Event Control | Persistent 24-hour event clock, fixed CET timeline, guarded automatic scene transitions and offline timeline simulation |
| Overlay sync | Explicit opt-in JSON synchronization for compatible Goals and Final Midnight Stats widgets |

Other navigation pages and a fully configurable event schedule are still in development. Subscriber event tracking is not implemented. Subscriber totals require an eligible channel and authorization.

## Installation (development)

Requirements: Windows, Python 3.13 recommended, Git. OBS Studio with the local WebSocket server enabled is needed for OBS controls.

```powershell
git clone https://github.com/GothicGirlSophie/Midnight-Rose-Event-Control-Center.git ControlCenter
cd ControlCenter
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-public.txt
.\.venv\Scripts\python.exe main.py
```

The curated dependency list is independent of the author's local environment. The full integration has been used on Windows; a clean clone is not yet a tested, standalone release.

### Event directory

The application expects sibling widget directories outside the source repository:

```text
Midnight_Rose_Event/
├── ControlCenter/       # this repository
├── Assets/              # optional event logo and private stream assets
├── Arena/
├── ChallengeWheel/
├── DarkChronicle/
├── Countdown/
├── FinalMidnightStats/
└── Widgets/
    └── Goals/
```

These separate widget servers and visual assets are not included. Missing widget files are reported by the Server Manager. Its configured local ports are 8765–8770. The optional logo is loaded from `Assets/Logo/event_logo.png`.

### OBS integration

Enable the OBS WebSocket server at `127.0.0.1:4455` and keep authentication enabled. Enter the password in the app, never in the repository. The alpha permits write actions only in the expected event scene collection (`Midnight Rose | Silvester 2026`). Output changes require deliberate controls; scene changes may also follow explicitly authorized Event Control automation.

### Event Control (Silvester 2026)

The built-in schedule is fixed to 31 December 2026 12:00 CET through 1 January 2027 12:00 CET, including Sleep Sanctuary 02:00–09:00. Other segments are a proposed schedule. Check scene assignments against the actual OBS collection before starting. Start is available only within the event window and activates scene automation after confirmation. A late start does not move the scheduled end.

Manual scene switches from Event Control pause automation. Changes directly in OBS are not immediately overridden: automation applies at phase transitions. Resume requires confirmation and applies the current phase. Restart, loss of OBS connection, missing scenes and detected clock/time gaps disarm automation. The elapsed clock persists independently in ignored `data/event_state.json`. Ending the event does not stop the OBS broadcast. Automated scene changes can expose active cameras and microphones; verify both sleep and awakening scenes and arrange moderation before using this feature. No automatic changes to inputs, recording or streaming, no automatic countdown/fireworks trigger, and no automatic Twitch statistics collection.

The Global Event Test Mode synchronizes a scrub-able and playable preview clock with the timer, goals, statistics, countdown and fireworks. The offline-only test can optionally switch OBS scenes; the app blocks its own stream/record start actions during preview. Do not start a broadcast directly in OBS while testing. A detected connection loss or active output ends the test; preview heartbeat expires after four seconds. Test values are written only to separate widget state files, never to live statistics or the production event state. Transient file sharing violations are retried; JSON responses are buffered before transmission so the Widget and Stats servers release file handles early. A continuing synchronization failure stops preview safely rather than silently using stale data.

Install the compatible widget updates through Event Control (automatic backup of six existing files). Existing widget URLs remain unchanged. The countdown and fireworks use the fixed New Year midnight rather than the old independent countdown dock. The widget servers are still required. Other private assets and widget servers are not bundled.

### Twitch integration

Register your own **Public** Twitch developer application and enter its Client ID in the Twitch page. The application uses the Device Code flow. No client secret is needed.

This alpha is configured for the channel `gothicgirlsophie`. Other channel owners must adapt the explicit channel check and event collection in the source; a configurable multi-channel setup is planned. The app does not ship a shared Twitch Client ID or access token.

The overlay synchronization assumes a compatible local Goals JSON file and Final Midnight Stats JSON file. Make backups before enabling it. EventSub gaps are recorded; live follower events are not replayed after outages. Event capture is independent from starting or stopping a Twitch broadcast.

## Authentication and data

- OBS credentials and Twitch tokens can optionally be stored in the user's OS keyring.
- Runtime configurations, event statistics, private graphics and logs are excluded from Git.
- The alpha stores follower-event user IDs, message IDs and event timestamps locally when statistics capture is enabled.
- All integration services are local to the streaming machine except Twitch's official services.
- Test offline before the event; never expose tokens or private logs when filing an issue.

## Testing

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The suite covers HTTP widget routing, OBS protocol and audio sample conversions, Twitch statistic deduplication and synchronization of known JSON fields. Event clock and schedule boundary tests are also included. Actual OBS/Twitch sessions require local testing and valid credentials.

## Roadmap

- Editable schedules and reusable event dates
- Expanded dry-run automation and OBS integration tests
- Optional countdown, statistics and audio automation
- Configurable broadcaster and scene collection
- Standalone documentation and example widget bundle
- Additional Twitch statistics and community tools

## License

The project's original source code is released under the MIT license. Third-party dependencies and separately obtained graphics, audio, overlays and other assets retain their respective licenses. See [LICENSE](LICENSE).

Made by **[GothicGirlSophie](https://github.com/GothicGirlSophie)** · [Twitch](https://www.twitch.tv/gothicgirlsophie)
