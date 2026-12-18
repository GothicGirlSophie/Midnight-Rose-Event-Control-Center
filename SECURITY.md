# Security policy

This project is an early development alpha, intended for a local streaming PC.

## Reporting
If you discover a security concern, use GitHub's private vulnerability reporting feature if available, or open a general issue asking the maintainer to establish a private reporting channel. Never include a live password, refresh token, access token, client secret, personal file path or event log in a public issue.

## Operational guidance
- Keep the OBS WebSocket server authenticated and restrict external access.
- Use your own Twitch application and grant only necessary permissions.
- Keep credentials in the OS keyring, not in source files or Git.
- Runtime statistics and logs are private by default.
- Test changes offline before using them during a stream.
- If a token or password is exposed, revoke or rotate it immediately. Deleting a committed secret in a later commit does not remove it from Git history.
