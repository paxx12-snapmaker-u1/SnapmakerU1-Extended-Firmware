# 18-openrfid-socket-exporter

Fixes #660: with Moonraker `force_logins: true`, OpenRFID could not set
filament types — every tag read, parse error, and tag removal was lost.

## The bug

OpenRFID's three exporter sections in the `64-app-openrfid` configs posted
filament data to Moonraker over plain HTTP with no auth header:

```ini
[webhook_exporter success_exporter]
url = http://localhost/printer/filament_detect/set
```

Once Web Authentication is enabled (`[authorization] force_logins: true`,
`32-feature-klipper-tweaks/.../moonraker/authorization.cfg`), Moonraker
rejects unauthenticated requests with 401, `WebhookExporter.export_data`
raises on `response.raise_for_status()`, and the filament type is never set.
The same 401 is why Filament Manager cannot load (tracked separately in
#659, which passes an access token to its websocket instead).

The upstream OpenRFID project has two mitigations, neither of which fixes
this firmware on its own:

- PR #25 parses a `headers` JSON map from the cfg file, so an `X-Api-Key`
  header *can* be configured — but the key would have to be hardcoded in
  `openrfid_user.cfg` and refreshed by hand whenever Moonraker rotates it.
  The reporter flagged exactly that problem in #660.
- PR #45 adds a `moonraker_socket_exporter` that calls Moonraker over its
  unix socket (`/oem/printer_data/comms/moonraker.sock`) with JSON-RPC.
  Moonraker treats socket connections as trusted, so no API key, token, or
  `trusted_clients` entry is needed at all. That PR is still open upstream.

## The fix

Vendor PR #45's exporter into this firmware and switch all three exporter
sections to it — the same approach Links2004 proved on his fork, but kept
on the upstream OpenRFID pin instead of pointing the installer at a
personal fork:

- `vendor/moonraker_socket.py` — PR #45's exporter, unchanged apart from
  the repo SPDX header and a provenance comment.
- `vendor/01-register-moonraker-socket-exporter.patch` — registers the
  `moonraker_socket_exporter` entity type in OpenRFID's `main.py`
  (byte-identical to PR #45's `main.py` change).
- `64-app-openrfid/pre-scripts/01-install-openrfid.sh` — after
  `make install`, copies the vendored exporter into the installed tree and
  applies the registration patch (failing the build if either vendor file
  is missing). The hook lives there because this overlay runs *before*
  overlay 64, so an `18-.../patches/` entry could not touch files that
  only exist once 64's pre-script has installed OpenRFID.
- `64-app-openrfid/.../openrfid_u1_base.cfg` (`parse_error_exporter`,
  `not_present_exporter`) and `openrfid_u1_generic.cfg` /
  `openrfid_u1_vendor.cfg` (`success_exporter`) — each section now reads:

```ini
[moonraker_socket_exporter success_exporter]
moonraker_socket_path = /oem/printer_data/comms/moonraker.sock
event = tag_read
rpc_method = printer.filament_detect.set
params_json_template = { ... }   # same payload as before, key for key
```

Only the transport changes (HTTP webhook → unix-socket JSON-RPC). The
`params_json_template` bodies are unchanged from the old
`body_json_template` bodies, so the `printer.filament_detect.set` payload
is identical. The socket path is not new: OpenRFID's own
`moonraker_on_property_change` controller and `moonraker_remote_method`
controller in the same base config already use it.

Nothing here weakens authentication: the socket is a local, filesystem-
permission-gated channel that Moonraker itself trusts, and no endpoint is
exempted from HTTP auth. `force_logins` keeps working exactly as before
for every HTTP client.

Note: a user who hand-added their own `[webhook_exporter ...]` sections
to `openrfid_user.cfg` (the reporter's own workaround in #660) keeps
whatever behaviour those sections have — they are user config, not
shipped config. Such a section should be retyped to
`moonraker_socket_exporter` the same way to stop logging 401s; it cannot
break the shipped sections, which live under a different section name.

## Removal

When the pinned OpenRFID SHA is bumped past the merge of upstream PR #45,
delete `vendor/` and the install hook in `64-app-openrfid`'s pre-script;
the config sections then work against the upstream exporter unchanged.

## Verification

`test/test_openrfid_socket_exporter.py` (`test/run.sh`) runs against the
real pinned OpenRFID source (cloned at the pinned SHA, same as the build)
with the vendor patch applied exactly as the pre-script applies it:

- the patched tree imports and `main.py` registers
  `moonraker_socket_exporter`;
- the exporter delivers `printer.filament_detect.set` over a fake
  Moonraker unix socket, skipping interleaved notifications, and reports
  (rather than raises) a Moonraker RPC error;
- every shipped exporter section parses to the socket exporter with the
  right socket path and RPC method, and no `webhook_exporter` section
  remains in the shipped configs;
- the rendered `params_json_template` payloads are byte-identical in
  content to the old webhook `body_json_template` payloads;
- negative control: the old webhook exporter against an HTTP stub that
  enforces auth logs a 401 failure and sets nothing, exactly as reported
  in #660, and succeeds once the header is present — proving the harness
  catches the bug and that auth, not the payload, was the failure.

No live printer test was possible.
