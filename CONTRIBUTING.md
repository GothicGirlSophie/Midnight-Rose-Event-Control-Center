# Contributing

Thank you for helping improve Midnight Rose Event Control Center!

1. Fork the repository and create a feature branch.
2. Install the curated development dependencies in a dedicated virtual environment.
3. Keep changes focused, preserve the existing OBS and widget interfaces, and add tests for new behavior.
4. Run `python -m unittest discover -s tests -v`.
5. Test OBS and Twitch changes offline with your own credentials and explain what was actually tested.
6. Open a pull request describing behavior, limitations and any new dependencies.

Do not commit private credentials, OBS exports, copyrighted third-party assets without permission, runtime data, personal logs or local IDE settings. Prefer explicit user confirmation before actions that start or stop streaming, alter an OBS program scene, or modify a Twitch channel.
