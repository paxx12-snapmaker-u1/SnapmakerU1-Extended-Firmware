---
title: Moonraker configfile Subscription Cache (#883)
---

# Moonraker configfile Subscription Cache (#883)

## The bug

Setting any temperature by typing it into Mainsail fails with
`Panels.TemperaturePanel.TempTooHigh`, even for a bed at 35 °C being set
to 60 °C. Presets work, console G-code (`M140 S70`) works, and Fluidd
works. Three users confirmed it (issue #883).

## Mechanism

1. **Mainsail's guard.** Mainsail v2.19.0 reads heater limits only from
   `configfile.settings` (`src/components/panels/Temperature/TemperaturePanelListItem.vue`:
   `max_temp` is `parseInt(this.printerObjectSettings.max_temp ?? 0)`).
   When `settings` is absent it falls back to **max_temp 0**, so every
   typed temperature is rejected before any G-code is sent. Preset
   dropdown items call `doSend` directly and skip the check, which is
   why presets work.
2. **Moonraker's cache starves later subscribers.** Stock Moonraker
   deliberately excludes configfile's `config` and `settings` from its
   subscription cache (`CACHE_EXCLUSIONS = {"configfile": ["config",
   "settings"]}` in `moonraker/components/klippy_connection.py`).
   When a second client subscribes to printer objects, Moonraker's
   "covered" shortcut serves the response from that cache, so the
   second client gets a `configfile` object with **no `settings`**.
   The first client gets the full status from Klippy; every later
   client gets the pruned cache. The cache is only cleared when the
   Klippy connection drops, so the bug is order-dependent and
   intermittent -- which matches the reports ("this isn't the first
   time this has happened").
3. **Fluidd is immune.** Fluidd reads the same `configfile.settings`
   but falls back to `maxTemp: 500` when it is absent
   (`src/store/printer/getters.ts`), so it works even on the pruned
   cache.

The most likely first subscriber on the reporters' printers is another
browser client -- Fluidd left open (the Paxx default UI) or a second
Mainsail tab -- since both Fluidd and Mainsail subscribe to all printer
objects. Moonraker's own components, SpoolLink, the Filament UI,
OctoEverywhere and HelixScreen were all checked and do not subscribe
to `configfile`.

A separate display symptom -- the toast showing the raw key
`Panels.TemperaturePanel.TempTooHigh` instead of "Temperature too high
for {name}!" -- is because Mainsail v2.19.0's `en.json` lost those
locale keys in a Weblate sync. Upstream Mainsail PR #2715 restores
them (merged 2026-11-14, in no release yet) but does not change the
guard logic, so a Mainsail pin bump cannot fix the blocking behaviour.

## The fix

`overlays/firmware-extended/12-patch-moonraker/patches/home/lava/moonraker/04-configfile-subscription-cache.patch`
adds one condition to the cache-served shortcut in `_request_subscripton`:

```python
if covered and not missing_cache and "configfile" not in requested_sub:
```

Whenever a new subscription asks for `configfile` (any fields -- `config`
is cache-excluded too), Moonraker re-queries Klippy instead of serving
the pruned cache. The cache optimisation is preserved for every other
object, and for subscriptions that do not include `configfile`.

### Why Moonraker, not Mainsail

- No Mainsail release contains upstream PR #2715, and that PR only
  restores toast text, not the `max_temp` guard.
- Patching the installed (minified) Mainsail bundle is fragile and not
  a repo convention.
- Klipper already reports `max_temp` in `configfile.settings`; the
  data is lost between Klippy and Mainsail, in Moonraker.

### Why not remove `configfile` from CACHE_EXCLUSIONS

That would cache the (large, static) `config`/`settings` for every
object forever, fighting a deliberate upstream design decision. The
targeted bypass costs one extra Klippy RPC per configfile
(re)subscribe -- subscribes happen on page load / reconnect -- and
leaves the rest of the optimisation intact.

## Verification

`overlays/firmware-extended/12-patch-moonraker/test/test_configfile_subscription_cache_883.py`
drives the real `_request_subscripton` (Moonraker internals stubbed)
through the Fluidd-first, Mainsail-second scenario:

- Patched: 11/11 pass -- Mainsail gets full settings (bed 100 /
  extruder 300 / chamber 75), 60 °C bed / 250 °C extruder / 50 °C
  chamber all pass Mainsail's check, subscriptions without configfile
  are still served from cache (no extra Klippy query).
- Unpatched, default mode: 8 failures -- Mainsail gets no settings,
  max_temp 0 for every heater, 60 °C rejected.
- Unpatched, `--expect-buggy`: 8/8 pass -- the bug is reproduced
  exactly (negative control).
- Patched, `--expect-buggy`: fails, as it should.

The patch applies cleanly with the repo's exact patch command
(`patch -F 0 --no-backup-if-mismatch -p1`, patches in filename order,
01 then 04) against the stock 2.1.2.159 Moonraker, and the patched
file passes `py_compile`. No live printer test was done.

## Reproducing (for the parent's Pass 3 / live check)

1. Open Fluidd, then open Mainsail in a second tab on an unpatched
   build.
2. In Mainsail, type any temperature (e.g. bed 60 °C) and press Enter.
3. Expected on unpatched: `Panels.TemperaturePanel.TempTooHigh`
   toast, nothing sent. On patched: the temperature is set.
