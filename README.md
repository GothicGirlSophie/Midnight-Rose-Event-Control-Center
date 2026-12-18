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
  <img src="https://img.shields.io/badge/Version-0.4.0--alpha-C03893?style=for-the-badge" alt="Version">
  <img src="https://img.shields.io/badge/Status-Alpha-8957E5?style=for-the-badge" alt="Alpha Status">
</p>

<p align="center">
  <a href="https://github.com/GothicGirlSophie/Midnight-Rose-Event-Control-Center/releases"><img src="https://img.shields.io/github/v/release/GothicGirlSophie/Midnight-Rose-Event-Control-Center?include_prereleases&style=for-the-badge&color=ff65bc" alt="Latest Release"></a>
  <a href="https://github.com/GothicGirlSophie/Midnight-Rose-Event-Control-Center/stargazers"><img src="https://img.shields.io/github/stars/GothicGirlSophie/Midnight-Rose-Event-Control-Center?style=for-the-badge&logo=github&color=9146FF" alt="GitHub Stars"></a>
  <a href="https://github.com/GothicGirlSophie/Midnight-Rose-Event-Control-Center/forks"><img src="https://img.shields.io/github/forks/GothicGirlSophie/Midnight-Rose-Event-Control-Center?style=for-the-badge&logo=github&color=a855f7" alt="GitHub Forks"></a>
  <a href="https://github.com/GothicGirlSophie/Midnight-Rose-Event-Control-Center/issues"><img src="https://img.shields.io/github/issues/GothicGirlSophie/Midnight-Rose-Event-Control-Center?style=for-the-badge&logo=github&color=c448a2" alt="GitHub Issues"></a>
</p>

A Gothic-themed desktop control center for Twitch events, featuring OBS integration, EventSub, live audio monitoring, widget management and event statistics.

**Version:** `0.4.0-alpha` · **Platform:** Windows · **Language:** Python / PySide6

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
| Overlay sync | Explicit opt-in JSON synchronization for compatible Goals and Final Midnight Stats widgets |

Other navigation pages, the 24-hour event timeline and scheduled scene automation are still in development. Subscriber event tracking is not implemented. Subscriber totals require an eligible channel and authorization.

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

Enable the OBS WebSocket server at `127.0.0.1:4455` and keep authentication enabled. Enter the password in the app, never in the repository. The alpha permits write actions only in the expected event scene collection (`Midnight Rose | Silvester 2026`). Output and scene changes require deliberate controls.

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

The suite covers HTTP widget routing, OBS protocol and audio sample conversions, Twitch statistic deduplication and synchronization of known JSON fields. Actual OBS/Twitch sessions require local testing and valid credentials.

## Roadmap

- Configurable event schedule and persistent 24-hour timer
- Manual/optional scheduled scene control and emergency override
- Sleep Sanctuary and The Awakening event transitions
- Configurable broadcaster and scene collection
- Standalone documentation and example widget bundle
- Additional Twitch statistics and community tools

## License

The project's original source code is released under the MIT license. Third-party dependencies and separately obtained graphics, audio, overlays and other assets retain their respective licenses. See [LICENSE](LICENSE).

Made by **[GothicGirlSophie](https://github.com/GothicGirlSophie)** · [Twitch](https://www.twitch.tv/gothicgirlsophie)
