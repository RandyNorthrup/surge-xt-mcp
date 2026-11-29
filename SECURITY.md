# Security

## Supported versions

Security fixes go into the latest release.

## Report a vulnerability

Please use [GitHub private vulnerability reporting](https://github.com/RandyNorthrup/surge-xt-mcp/security/advisories/new). Do not open a public issue for a security problem. You can expect a first reply within a week.

## What the server touches

- **Network.** The server sends OSC over UDP to the configured Surge XT host and listens for replies on one UDP port. Both default to `127.0.0.1`. Servers on one machine share that port: its owner sends copies of Surge XT's replies to any program on the same machine that asks for them the way this server does, and ignores a request from anywhere else. The replies hold patch names, patch file paths and parameter values. The optional Streamable HTTP transport also binds `127.0.0.1` by default and checks the `Host` and `Origin` headers. If you expose it beyond your machine, put it behind TLS and authentication of your own.
- **Files.** The server reads Surge XT patch and tuning libraries. It writes a patch only when `save_patch` is called and a WAV only when `render_preview` is called. An existing patch is replaced only with `overwrite=true`. User-library names cannot escape the user patch directory.
- **Processes.** No shell commands are run. The optional renderer starts one Python child process that loads the `surgepy` bindings.
- **Data.** No telemetry, no accounts and no update checks. Patch names, paths and parameter values stay on your machine.

OSC has no authentication. Anyone who can send UDP packets to the Surge XT OSC port can control the synth, whether or not this server is running. Keep that port on a network you trust.
