# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 0.1.x | Yes |
| Older | No |

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it privately through GitHub instead:
open the repository's **Security** tab and choose **Report a vulnerability**
([direct link](https://github.com/amenne5/Govee-Music-Assistant-Sync/security/advisories/new)).

Include what you found, how to reproduce it, and which version you used. You should get a reply within a
week. Once a fix is out, the advisory is published and you are credited unless you ask not to be.

## Scope

The plugin runs inside Music Assistant and talks to Govee lights over the local network with Govee's LAN
API (UDP ports 4001 to 4003), which has no authentication. Anyone on the same network can control the lights
whether or not this plugin is installed, so that is not treated as a vulnerability in the plugin. Problems in
Music Assistant itself belong with the [Music Assistant project](https://github.com/music-assistant/server).
