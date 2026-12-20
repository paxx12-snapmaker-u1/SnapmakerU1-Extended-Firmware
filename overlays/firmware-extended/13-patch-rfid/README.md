# 13-rfid-support (Internal API)

This overlay extends U1 RFID behavior in Klipper extras and is intended as an **internal integration API**.

## Scope

Patch set in `overlays/firmware-extended/13-rfid-support/patches`:

- `01-add-ntag215-support.patch`
  - Extends `fm175xx_reader.py` card handling for NTAG cards.
- `02-add-ndef-protocol.patch`
  - Extends `filament_detect.py` parsing to support NDEF payloads.
- `03-fm175xx-reader-enabled-guard.patch`
  - Adds `self.enabled = config.getboolean('enabled', True)` and early `return` in `FM175XXReader.__init__`.
  - Set `enabled: false` in `[fm175xx_reader]` to skip all hardware init and event registration.
- `04-filament-detect-reader-enabled-guard.patch`
  - Guards `filament_detect.py` against a disabled reader:
    - `_ready`: sets `_fm175xx_reader = None` when `enabled` is false.
    - `request_update_filament_info`: moves state update before the reader `None` check.
    - `request_clear_filament_info`: falls back to clearing via `_filament_info_update` when reader is `None`.
    - `cmd_FILAMENT_DT_SELF_TEST`: raises early error when reader is disabled.
- `05-add-filament-detect-set-endpoint.patch`
  - Adds webhook endpoint `filament_detect/set`.
- `08-pass-uid-on-m1-auth-failure.patch`
  - When M1 auth fails, sets `card_data` to the UID bytes from the anticollision/SELECT phase
    (`self.__picc_a.UID[0:4]`) so that `CARD_UID` and `CARD_TYPE` are still populated via the
    existing patch-07 handler in `filament_detect.py`.
- `09-add-card-event-time.patch`
  - Adds `CARD_EVENT_TIME` (`self.reactor.monotonic()`, `float`) to `FILAMENT_INFO_STRUCT`,
    stamped in `_filament_info_update` and directly in `_handle_filament_detect_set` on every
    write to a channel's record.
- `10-add-ntag-raw-tag-access.patch`
  - Adds a raw tag job slot to `fm175xx_reader.py`. `raw_job_submit(channel, func)` queues
    one job; the background thread runs it between scans and never calls the card info
    callback. Inside a job, `raw_activate`, `raw_get_version`, `raw_read_pages` and
    `raw_write_page` reach the tag on the job channel or the other channel of the same chip.
    `raw_activate` retries only when the chip's timer ends the wake-up with no answer and
    no error, and returns a collision, a wake-up that ends on the host-side limit of
    `__command_exe`, a timeout after the wake-up was answered, or any other error at once.
    `__command_exe` marks its host-side limit in the command (`host_timeout`) and reads the
    error register when the timer and error flags are set together; the raw transfers then
    return the error, such as a collision, instead of the timeout. `raw_read_pages` returns `(err, data)` and `raw_write_page` its error, so a
    collision is told from a NAK or no answer. `raw_write_page` refuses every page outside
    4..127. The carrier is switched off when the job ends. On shutdown, or when the
    background thread exits, a queued job fails; a running job fails at its next `raw_*`
    call, and the pins and SPI are released once, only after it has ended: by shutdown,
    which waits 5 s at most, else by the background thread when it exits.
  - Loads `filament_tag_writer` (in `root/`), also with the reader disabled, which adds
    `FILAMENT_TAG_PEEK`, `FILAMENT_TAG_WRITE` and `FILAMENT_TAG_CANCEL`. See
    [Writing tags](../../../docs/design/rfid.md#writing-tags).

## Tests

`test/tag_writer_test.py` is an isolated test of the tag logic in `filament_tag_writer.py`:
NDEF encoding, the empty check, refusals, the sibling and reselection checks, errors during
a page write, the guard during inspection, the parser's TLV checks, and a tear at every
write, with short and long records, over UIDs that look like a capability container and
over empty tags with a stale record behind the terminator. Also the page being retried,
NTAG216 data past page 127, records cut by the end of the data read, no tag told apart from
other read failures, and the point where the page writes start. It answers the reader's
`raw_*` interface with an NTAG memory model. Run it from `test/` with `python3 tag_writer_test.py`
(representative tear and stop cases, a few seconds); `--full` runs every case (about a minute).

## API Contract

See [docs/design/filament_detect.md](../../../docs/design/filament_detect.md) for the full field
reference, endpoint contract, and OpenSpool mapping.

`filament_detect.state[channel] == 1` signals that the printer is requesting an update for that
channel. Clients read state via `/printer/objects/query?filament_detect`.

## Compatibility Notes

- Target files in this tree are often CRLF. Patch application is expected after LF normalization.
- `pre-scripts/01_klippy_fix_lf.sh` is used to run `dos2unix` on relevant files before patching.

## Stability

- This is internal and may change without backward-compatibility guarantees.
- Clients are expected to understand and track the running software version.
- Command names, endpoint shape, and strict typing are tied to the overlay version in use.
