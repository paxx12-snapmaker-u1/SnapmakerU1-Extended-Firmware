<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<!-- SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware -->
<!-- SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12 -->

# Agent guide

Rules for coding agents working on the Snapmaker U1 Extended Firmware. See [`docs/development.md`](docs/development.md) for the overlay layout and the build, and [`CONTRIBUTING.md`](CONTRIBUTING.md) for the contribution terms.

## Firmware changes

- Change the firmware through overlays in `overlays/`: new files in `root/`, changes to stock files as `.patch` files in `patches/`, build steps in `scripts/`. See [overlay structure](docs/development.md#overlay-structure)
- Keep patches minimal, with only the hunks the change needs
- Never edit extracted stock files by hand. Read them after `./dev.sh make extract`, in `tmp/extracted-<version>/`
- Update `docs/` in the same change when user-facing behavior changes

## Before handing off

Check that your patches apply and that the affected profile builds. The build stops on a patch that does not apply.

```bash
./dev.sh make build PROFILE=extended OUTPUT_FILE=firmware/U1_extended.bin
```

For a change in `overlays/mods/<name>/`, use `PROFILE=extended-<name>`. If you did not check something, tell the human you hand off to. Keep that out of PR text.

## Licensing

Do not commit stock firmware binaries, or third-party code with a license incompatible with this project's GPL-3.0 or with the license of the component it goes into. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Pull requests

Never create a pull request yourself, whether with `gh`, the API or a browser. Push your branch and ask a human to create the PR by hand in the GitHub repository. Give them:

- the compare URL, with `develop` as the base branch
- a title
- a description with the [AI disclosure](#ai-disclosure)

## Tests

Add a test only when it catches a failure that matters. Do not write unit tests for their own sake. Test sizeable features; small changes usually need none.

Write tests in Python, keep them minimal and put them in the overlay's `test/` directory.

### Isolated tests

Run on the development machine. Use them when a component works on its own and talks to the rest through a narrow boundary, such as files, HTTP or a socket. Fake only that boundary. If you have to fake Klipper internals or hardware, test on a printer instead, or not at all.

### Printer tests

Run on a real printer (the device under test).

- Ask a human before running one, and say what it will do
- Never move, heat or flash without that approval
- Take the printer address from an environment variable, and keep it out of the code and PR text
- Restore any settings and files the test changed
- Prefer read-only checks, such as querying Moonraker

## Writing style

Write code comments, docs, commit messages, PR text and replies in the plain style of [unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky (CC BY 4.0). It is a UI design skill. The rules below adapt its copy rules to text, and add backticks for code names:

- Say what the thing does, in plain and specific words
- No hype words such as "seamless", "unlock" or "revolutionize"
- No exclamation marks, emoji or greetings, except the emoji in the [AI disclosure](#ai-disclosure) footer
- Sentence case, and short headings and labels with no trailing period
- State only facts you have checked. A change in a number says what it is compared to
- Put code names in backticks, in docs, commit messages, PR text and replies

## Review comments

Draft a reply and show it to a human before posting it.

## AI disclosure

Every PR description and every reply to a comment has a one-line footer naming the tool and model, with the prompt used in a `<details>` block below it. The footer replaces any footer the tool adds by default. Copy this and fill it in:

````markdown
🤖 Generated with [TOOL](TOOL_URL) and MODEL_NAME

<details>
<summary>Prompt</summary>

```text
PROMPT
```

</details>
````

For example, the footer with Claude Code:

```markdown
🤖 Generated with [Claude Code](https://claude.com/claude-code) and Claude Sonnet 5.5
```

## Secrets

Never put tokens, passwords, keys, private addresses or personal data in code comments, PR text or replies. This includes the prompt quoted in the `<details>` block. Replace each one with `[redacted]`.
