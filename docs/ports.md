# Ports and instance selection

| Instance | HTTP/dashboard | Dashboard state WebSocket (`/state`) |
| --- | --- | --- |
| Installed native app | 9765 | 9766 |
| Source development (`scripts/dev_daemon.sh`) | 7765 | 7766 |
| Dashboard hot reload (Vite) | 5173, proxies explicitly to 7765 | `/state` proxied to 7766 |

The WebSocket carries dashboard state only, never audio: a full snapshot on
connect, then patches on change (protocol in
`src/noisy_studio/listener/state_stream.py`). The dashboard polls GET /status
only while it is down; other clients keep using GET /status.

Claude MCP uses stdio through the bundled engine; normal installation needs
no separate MCP network port. Hooks and MCP must select the same daemon.
The packaged integration defaults to 9765 and respects an explicit
`NOISY_STUDIO_LISTENER_PORT`. The Codex preview stores its selected endpoint;
see [codex.md](codex.md). Do not scan ports and silently choose an instance.

Direct source entry points retain 8765 as a compatibility default. Prefer the
dev launcher, which sets 7765 and an isolated configuration explicitly.
An optional source HTTP MCP transport can be configured separately; it is not
part of the desktop installation.

## Who may call the API

The HTTP API and the state stream answer this computer's own pages and
programs. A request that a browser sends for another web page is refused with
403, and so is a request under a host name the daemon does not know
(`src/noisy_studio/listener/web_guard.py`). Addresses and `localhost` are
always known.

To reach the daemon under a name, for example the phone app through a proxy,
list the names before starting it:

```sh
NOISY_STUDIO_ALLOWED_HOSTS=machine.tailnet.ts.net,studio.lan
```

This is not a login. Anyone who can reach the port can use it, so never put it
on a public address.
