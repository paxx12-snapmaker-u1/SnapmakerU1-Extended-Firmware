---
title: Cameras
summary: internal and USB camera, snapshot, photo, timelapse, WebRTC and RTSP streaming, resolution, camera not working
requires: camera.internal != none
---
# Cameras

Hardware-accelerated camera stack (Rockchip MPP) with WebRTC streaming. Settings
are in extended2.cfg `[camera]` and firmware-config > Camera.

| What | URL (on the printer) |
|---|---|
| Internal camera page | `/webcam/` |
| Snapshot (JPEG) | `/webcam/snapshot.jpg` |
| WebRTC / iframe player | `/webcam/webrtc`, `/webcam/player` |
| Controls (paxx12 service) | `/webcam/control` |
| USB camera: same, under | `/webcam2/` |

get_camera_snapshot(camera="internal" | "usb") fetches the snapshot for you;
`api_request GET /webcam/snapshot.jpg` is the same picture.

## Settings (`[camera]`)

- `internal`: `paxx12` (default), `snapmaker` (stock service) or `none` (no
  camera and no timelapses).
- `usb`: `paxx12` or `none` (default). Needs a reboot; the Moonraker webcam
  config is `extended/moonraker/03_usb_camera.cfg`.
- `internal_resolution`: `1080p30`, `1080p25` (default), `1080p15`, `1080p5`
  (always 1080p, AI detection needs it). `usb_resolution`: `1080p30..5`,
  `720p30..5`, `360p30..5`.
- `rtsp: true` enables RTSP: `rtsp://<printer>:8554/stream` (internal),
  `:8555/stream` (USB). `logs: syslog` for camera logging.
- Apply with a reboot or by restarting `S99v4l2-mpp-mipi` / `S99v4l2-mpp-usb`.
  The assistant changes them with set_extended_config (the user confirms).
- Control settings persist in `/oem/printer_data/config/extended/camera/case.json`
  and `usb.json`; deleting one and rebooting restores the defaults.

## Troubleshooting

- Snapshot fails: the camera may be disabled (`internal: none`) or the service
  stopped; USB camera: `usb` must be `paxx12` and the camera plugged in.
- Black or laggy picture: lower the framerate/resolution; MJPEG streaming
  (`mjpegstreamer-adaptive`) is the most CPU-hungry mode.
- Only one camera service and streaming mode can run per camera.
