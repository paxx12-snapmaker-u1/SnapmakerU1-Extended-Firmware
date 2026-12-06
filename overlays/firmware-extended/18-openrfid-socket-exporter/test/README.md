# 18-openrfid-socket-exporter tests

`test_openrfid_socket_exporter.py` (stdlib `unittest`, run via `run.sh`)
verifies the fix for #660 without a printer:

- the vendor patch applies cleanly with the repo's exact patch command
  (`patch -F 0`) to the real pinned OpenRFID source and the patched tree
  compiles and imports;
- `main.py` registers the `moonraker_socket_exporter` entity type;
- the exporter delivers `printer.filament_detect.set` over a fake
  Moonraker unix socket (skipping interleaved notifications) and reports
  — rather than raises — a Moonraker RPC error;
- every shipped exporter section uses the socket exporter with the right
  socket path and RPC method, and no `webhook_exporter` section remains
  in the shipped configs;
- the rendered socket params are identical to the old webhook bodies
  (same payload, only the transport changed);
- negative control: the old webhook exporter against an HTTP stub that
  enforces auth logs a 401 failure and sets nothing, exactly as reported
  in #660, and succeeds once the `X-Api-Key` header is present.

Run:

```bash
overlays/firmware-extended/18-openrfid-socket-exporter/test/run.sh
```

`run.sh` clones upstream OpenRFID at the SHA pinned by the
`64-app-openrfid` pre-script (so the test tracks the pin), builds a
throwaway venv if `jinja2`/`requests`/`cryptography` are missing, and
runs the suite. It needs network for the clone; no live printer is
involved.
