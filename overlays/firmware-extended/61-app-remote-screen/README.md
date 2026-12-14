# Remote Screen 2 - Simple HTTP Framebuffer Server

A lightweight Python HTTP server that exposes the framebuffer as PNG snapshots and accepts touch input.

## Features

- Reads from `/dev/fb0` and converts to PNG
- Simple web viewer that refreshes at ~2Hz
- Touch input support via `--touch` (proper device resolved by
  kernel name at start — see [Touch device lookup](#touch-device-lookup))

## Touch device lookup

The touchscreen's `/dev/input/eventN` number is **not** stable: a USB
HID device that enumerates first at boot takes `event0` and pushes the
touchscreen to `event2` or higher, which used to make remote clicks do
nothing ([#857](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/issues/857)).

`S99fb-http` therefore resolves the touchscreen by kernel name
(`/sys/class/input/event*/device/name` == `tlsc6x_touch`) at start and
passes the proper device to `fb-http.py` via `--touch`, falling back
to `/dev/input/event0` when not found. Test:
`test/test_touch_device_857.py`. Design note:
`docs/design/remote_screen_touch.md`.

## Endpoints

- `GET /` - HTML viewer with auto-refresh and touch support
- `GET /snapshot` - Current framebuffer as PNG image
- `POST /touch?x=&y=` - Send touch event at coordinates

## Configuration

Edit `/etc/init.d/S99fb-http` to change:

- `PORT` - HTTP port (default: 8092)
- `BIND` - Bind address (default: 0.0.0.0)
- `FB_DEVICE` - Framebuffer device (default: /dev/fb0)
- `TOUCH_DEVICE` - Fallback touch device (default: /dev/input/event0),
  used only when the touchscreen is not found by kernel name.
- `HTML_TEMPLATE` - Path to HTML template file (default: /usr/local/share/fb-http-server/index.html)

## Dependencies

- Python 3
- Pillow (installed via pip)
