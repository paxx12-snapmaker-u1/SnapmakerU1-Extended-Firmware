# Remote Screen 2 - Simple HTTP Framebuffer Server

A lightweight Python HTTP server that exposes the framebuffer as PNG snapshots and accepts touch input.

## Features

- Reads from `/dev/fb0` and converts to PNG
- Simple web viewer that refreshes at ~2Hz
- Touch input support via the touchscreen resolved by kernel name
  (`tlsc6x_touch`) — see [Touch device lookup](#touch-device-lookup)

## Touch device lookup

The touchscreen's `/dev/input/eventN` number is **not** stable: a USB
HID device that enumerates first at boot takes `event0` and pushes the
touchscreen to `event2` or higher, which used to make remote clicks do
nothing while `/screen/touch` still returned 200 ok
([#857](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/issues/857)).

`fb-http.py` therefore resolves the touchscreen by name on every open:
it scans `/sys/class/input/event*/device/name` for `tlsc6x_touch` and
uses the matching node. If the touchscreen is not found (or sysfs cannot
be read) it falls back to the configured `TOUCH_DEVICE` instead of
refusing to start, and a tap retries the lookup if the device was not
open — so a touchscreen that probes late is picked up without a restart.
`POST /touch` returns 500 `{"status":"error","message":"touch device
not available"}` when no touch device is open, instead of a fake ok.

Patch: `patches/05-resolve-touch-device-by-name.patch` (against the
`fb-http.py` installed by this overlay's pre-script from
`deps/screen-apps`, same as `04-inject-auth-to-fb-http-index.patch`).
Test: `test/test_touch_device_857.py` (stdlib only, no printer;
`--expect-buggy` runs the pristine file as the negative control).
Design note: `docs/design/remote_screen_touch.md`.

## Endpoints

- `GET /` - HTML viewer with auto-refresh and touch support
- `GET /snapshot` - Current framebuffer as PNG image
- `POST /touch?x=&y=` - Send touch event at coordinates

## Configuration

Edit `/etc/init.d/S99fb-http` to change:

- `PORT` - HTTP port (default: 8092)
- `BIND` - Bind address (default: 0.0.0.0)
- `FB_DEVICE` - Framebuffer device (default: /dev/fb0)
- `TOUCH_DEVICE` - Touch input device (default: /dev/input/event0).
  Only a fallback: `fb-http.py` first resolves the touchscreen by
  kernel name (`tlsc6x_touch`, see above) and uses this value only when
  the touchscreen is not found by name.
- `HTML_TEMPLATE` - Path to HTML template file (default: /usr/local/share/fb-http-server/index.html)

## Dependencies

- Python 3
- Pillow (installed via pip)
