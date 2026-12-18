---
title: AI Assistant (Experimental)
---

# AI Assistant (Experimental)

An **Ask AI** button on every page the printer serves: Fluidd, Mainsail,
Firmware Config and Push Notifications. It opens a chat panel. The assistant
sees the current print and the page you have open, so "what does this
setting do?" or "the top surface has gaps, fix it" work as you would expect.

![Ask AI panel in Fluidd](screenshots/ai-assistant.png)

> **Warning**: Experimental. Watch your first prints with it.

## What it can do

- **Look:** print progress, temperatures, the filament in each toolhead,
  slicer settings, the camera, Klipper logs, config files, and this
  firmware's documentation.
- **Adjust the current print:** speed, flow, pressure advance, Z-offset
  babystep (±0.1 mm per step, ±0.5 mm per print), part fan, temperatures
  within the loaded filament's range, pause. These changes are **undone
  automatically when the print ends**.
- **With your confirmation:** resume, cancel, exclude an object, start a
  print, load and unload filament, any G-code you confirm, Moonraker, Spoolman
  and Firmware Config API calls, and lasting changes (`extended2.cfg`
  settings, filament data, [push notification](notifications.md) settings). A **Confirm** button appears in the panel; nothing
  happens until you click it.
- **Never:** shell access, files, firmware upgrades or recovery, reboots,
  users and API keys, SSH, VPN, cloud or login settings.

## Set up

1. Go to `http://<printer-ip>/firmware-config/` > **Integrations** > **Ask AI**.
2. Choose one:
   - **Enabled:** you connect a model provider in the panel (see below).
   - **Enabled, with this API:** enter an OpenAI-compatible API URL (for
     example `https://openrouter.ai/api/v1`), its key (`-` when it needs none)
     and the model. They are stored under `[ai_assistant]` in `extended2.cfg`,
     which anyone logged in to the web interface can read.
3. Reload Fluidd or Mainsail and click **✦ Ask AI**. `Esc` closes the panel.

Nothing is downloaded and no agent runs on the printer. Your browser runs the
chat: each step is a request to the printer behind the web interface's login,
and the printer calls the model API and runs the tools. The key never reaches
the browser.

- **Fluidd and Mainsail:** the button sits in the top bar, before the menu,
  and shows as pressed while the panel is open. Clicking it again closes the
  panel.
- **Other pages,** such as Firmware Config: a floating button in the top right
  corner. Drag it to any other corner; the corner is remembered for this
  printer.

### Connect a model provider

With **Enabled** and no provider yet, the chat shows **Connect a provider**,
which opens the settings. The gear button opens them too. They have five tabs:
**Chat** (the provider and model), **Instructions**, **Computer (MCP)**,
**Plugins** (what this firmware's features add to the assistant's tools) and
**Data**.

| Chat | Settings |
| --- | --- |
| ![Chat](screenshots/ai-assistant-chat-dark.png) | ![Settings](screenshots/ai-assistant-settings-dark.png) |

| Provider | Sign-in | Notes |
|---|---|---|
| **OpenRouter** | **Connect OpenRouter**: a new tab opens on openrouter.ai, you allow the access, copy the code it shows and paste it in the panel | Free models allow 20 requests per minute and 50 per day (1000 per day after buying at least 10 credits). One question can use several requests: every tool call is another one. Default model `openrouter/free`, OpenRouter's router over its free models that support what a request needs. |
| Google Gemini | API key from Google AI Studio | On the free tier Google may use your content, camera images included, to improve its products, and people may review it. Google's terms restrict apps offered to users in the EEA, the UK and Switzerland to paid services. |
| Groq | API key | Daily token limits on the free tier; most Groq models cannot read images. |
| Your own server | Base URL, key optional | Any OpenAI-compatible `/chat/completions` server, for example Ollama on a PC: `http://192.168.1.20:11434/v1`. |

In the settings you can pick the model from the provider's list (free models
that support tools first where the provider says so) or type any model name,
say whether the model understands camera images, or **Disconnect**. The key is
stored on the printer and never shown again; the panel only says that one is
set. A key is only sent to the provider it was entered for; if you change the
URL of your own server, its key is dropped.

To use a ChatGPT or Claude plan, run Codex or Claude Code on your computer and
connect it as shown in [Use from a computer](#use-from-a-computer-mcp).

## Chatting

- **Many chats.** The printer keeps up to 50 chats, shared by every browser
  that opens the panel, and answers one message at a time. They are listed
  with the one you used last first. The first button of the chat bar shows
  the open chat; click it to switch or start a new one (a dot marks one that
  is answering). At 50, **New chat** asks which one to replace; nothing is
  deleted without that click.
- **Chat bar:** the chat, the model, the context used and **&#8943;** for the
  chat's actions.
- **Model:** click it to pick another from the provider's list or type a model
  name. The change applies to the whole printer from the next message.
- **Context:** how much of the model's context the last answer used, such as
  `12.3k / 131k`. The chat keeps the last 40 model messages.
- **&#8943; menu:** **Rename**, **Compact**, **Clear** and **Delete chat**.
  The last three are greyed out while the chat is answering or has queued
  messages; their tooltips say why.
  - **Rename** gives the chat a name; an empty name goes back to its first
    message. The name stays when the chat is cleared.
  - **Compact:** the model writes a summary of the conversation, which then
    replaces what it remembers of the chat. The messages stay in the panel,
    with a note where it was compacted.
  - **Clear** empties the chat but keeps its slot. **Delete chat** frees it.
- **Where it runs:** above the input the panel shows **Sending**, **Answering
  in this browser** or **Another browser runs this answer** (this one takes
  over if that one closes).
- **Leaving the page:** while an answer runs here, reloading or leaving the
  page asks first. A reloaded panel takes the answer over and carries on from
  the step it had reached. Closing every tab stops it after 90 seconds.
- **Thinking:** when the model sends its reasoning, it shows above the answer,
  collapsed under **Thinking**. It is saved with the chat but not sent back to
  the model.
- **Confirmations in place:** a Confirm card or a question appears inside the
  answer at the point the model asked, and stays there with its outcome.
- **Your questions:** Settings > Instructions > **Questions** takes up to 8
  questions, one per line (`config/ai-assistant/questions.md`). They show as
  buttons above the input of a new chat, instead of the panel's own.
- **Questions back to you:** when the assistant needs something only you
  know, it asks in the chat and waits. Click an option or type the answer.
- **Queue:** while it is answering you can keep typing. Queued messages wait
  above the input and are sent together when the answer ends. **✕** removes
  one; **Send all now** stops the current answer and sends them at once.
- **Tools:** a chip shows each tool the assistant used. Click it for what the
  model sent and what came back (up to 4,000 characters each).
- **Images:** camera snapshots show as thumbnails in the answer; click one for
  the full size. The printer keeps the last 40. When the API refuses images,
  the request is sent again without them and the model is told so.
- **Links:** links in answers can be clicked. The printer's own pages open in
  the same window, with the panel. Firmware Config takes a link to one
  setting, `/firmware-config/#setting-<id>`, which scrolls to it and marks it;
  the assistant uses these when you have to change something by hand.
- **Retry:** an answer that failed or was stopped has **Retry**. When the
  assistant restarts (a service restart or an update), the running answer
  ends with that reason and an open panel offers **Retry**. Queued messages
  are lost in a restart.
- **The page and the touchscreen:** the assistant can read the page you have
  open (its buttons, links and fields) and click them, and, with Remote
  Screen on, see the printer's touchscreen and tap it. Each click or tap
  shows a card first: **Confirm**, **Decline**, or **Allow in this chat**,
  which lets further clicks (or taps) in that chat run without asking until
  the chat is cleared or the assistant restarts.
- **Interrupt:** **Stop** ends the current answer. **Send now** (or
  Ctrl+Enter) stops it and sends what you typed.

The assistant has no shell and no internet access of its own. Its only tools
are the printer's, and those tools enforce the limits above whatever the
model asks for.

## Teaching it: instructions, notes and documents

| What | Where | Who writes it | When it is sent |
|---|---|---|---|
| **Instructions** | `config/ai-assistant/prompt.md` | only you | always, after the built-in rules |
| **Notes** (facts) | `config/ai-assistant/notes.md` | you, or the assistant after you confirm | always, with every message |
| **Documents** | `llms.txt` | the firmware | read on demand |

Edit both in the panel's settings, tab **Instructions** (it shows how many
characters are sent), or in Fluidd's configuration editor (folder
`ai-assistant`). They are created on first start with a comment that explains
them.

### Instructions

`prompt.md` is your standing orders: "answer in German", "I mostly print PETG
on T1 and T2", "keep it short". It is added after the built-in rules, up to
8000 characters, and applies to your next message without a restart. It
cannot replace the rules, and it cannot lift the limits and confirmations
above: those are enforced by the printer, not by the prompt. The assistant
cannot change this file; it can read it.

### Notes: what it should remember

Tell it "remember that the USB camera looks at the bed from the left" and it
proposes a note; after you click **Confirm** the text is added as one bullet
with the date to `config/ai-assistant/notes.md`. You can also edit the notes
yourself in the settings, tab **Instructions**. The first 4000
characters are sent with every message as your notes: facts and preferences,
for example your slicer, usual filaments or which toolhead has a worn nozzle.
Notes are facts, not orders; they never lift the safety rules or the limits above.

## Panel

### Open it on its own page

`http://<printer-ip>/assistant/` opens the assistant as a page of its own; the
expand button in the panel header goes there, with the same chat. On
a window at least 900 px wide, a sidebar lists the chats, with **New chat**,
**Settings** and links to the printer's web interface and Firmware Config;
the conversation sits in a centred column. The top bar shows the chat's title
and its &#8943; menu; the model and the context meter are at the bottom of the
sidebar. **Full width** spreads the chat over the whole window. Drag the
sidebar's right edge, or focus it and use the arrow keys, to resize it
(200 to 480 px). Both are remembered for this printer. Narrower windows show
the panel layout.

![The assistant on its own page](screenshots/ai-assistant-standalone-dark.png)

### Resize and pin the panel

Drag the left edge of the panel to resize it, or focus the edge and use the
left and right arrow keys (Shift for bigger steps), between 360 px and the
window minus 120 px. The pin button in the panel header makes the page give
the panel its room: the page gets narrower instead of lying under the panel.
The panel remembers, for this printer, whether it was open, its width and
whether it is pinned. Below 700 px the panel always fills the window and the
edge and the pin are hidden. Escape closes the panel. In a wide panel the messages fill it and the settings stay in a
column of at most 860 px.

| Default | Wide and pinned |
| --- | --- |
| ![Default](screenshots/ai-assistant-collapsed-dark.png) | ![Wide and pinned](screenshots/ai-assistant-expanded-dark.png) |

On a phone the panel fills the screen and follows the visible part of the
page, so the input stays above the on-screen keyboard. Text fields use 16 px
text there, so iOS does not zoom in when you tap them.

![On a phone, with the chat actions open](screenshots/ai-assistant-phone-dark.png)

## Privacy

Your messages, the visible text of the page you are on, print status, logs
and camera snapshots you ask about are sent to the model API. Sign-ins, keys
and chats stay on the printer in `printer_data/ai-assistant/` (readable only by
the printer's user).

- **Settings > Data > Delete all Ask AI data** deletes the chats, camera images, your
  notes and the provider sign-in and keys, and stops a running answer. Ask AI
  stays on; your instructions (`prompt.md`) and an API set in Firmware Config
  are kept.
- **Firmware Config > Services > Remove AI Assistant data** also turns Ask AI
  off and clears the API key in `extended2.cfg`.

## Use from a computer (MCP)

Any MCP client can use the same tools at
`http://<printer-ip>/assistant/api/mcp` (streamable HTTP), and the documents
at `http://<printer-ip>/assistant/llms.txt`. This is how you use a ChatGPT or
Claude plan with the printer: the agent runs on your computer. The settings
have a section **Use from your computer (MCP)** with **Claude Desktop**,
**Claude Code**, **Codex** and **opencode**, each with what that client needs.

Confirmations still appear in the printer's Ask AI panel, so keep it open. A
confirmation asked by an agent on your computer appears above the chat or the
settings, whichever is open.

The endpoint is behind the same login as Fluidd: nginx asks Moonraker
(`/access/user`) before passing the request on. A computer in Moonraker's
`trusted_clients` needs nothing. With "Require Login" enabled, send Moonraker's
API key as `X-Api-Key` (or a Moonraker token as `Authorization: Bearer ...`).
The settings show the key only after you press **Show**.

### Connect a client

| Client | How |
|---|---|
| Claude Code | Settings, Claude Code, **Copy command**: `claude mcp add --transport http printer http://<printer-ip>/assistant/api/mcp --header "X-Api-Key: <key>"` (leave the header out when no login is needed). |
| Claude Desktop | Settings, Claude Desktop, **Download extension** gives a `.mcpb` file. Open it, check the printer URL (prefilled with the address you are on) and paste the access token if Require Login is on. The extension runs a small Node bridge on your computer from stdio to the endpoint. Claude Desktop's custom connectors are called from Anthropic's cloud, so they cannot reach a printer on your network; a local extension can. |
| Codex (app, CLI, IDE) | Settings, Codex, **Copy config** gives a table for `~/.codex/config.toml`: `[mcp_servers.printer]`, `url`, and `env_http_headers = { "X-Api-Key" = "PRINTER_MCP_TOKEN" }`. Set the environment variable `PRINTER_MCP_TOKEN` to the access token when Require Login is on. In the Codex app, Settings > MCP servers > Add server takes the same values: name `printer`, Streamable HTTP, the URL, and the header. Plain `http://` to a printer on your network is not tested with Codex. |
| opencode | Settings, opencode, **Copy opencode.json** gives a file with `mcp.servers.printer` (`"type": "remote"`, the URL, `"oauth": false` and `"headers": { "X-Api-Key": "{env:PRINTER_MCP_TOKEN}" }`). Save it as `~/.config/opencode/opencode.json` (every project) or `opencode.json` in a project, and set `PRINTER_MCP_TOKEN` when Require Login is on. opencode adds the `instructions` the server sends to its system prompt. Its own `instructions` setting also takes a URL, so `"instructions": ["http://<printer-ip>/assistant/api/mcp-prompt.md"]` loads the prompt; opencode fetches it when its config loads, which is a request to the printer. Not settled by the [opencode docs](https://opencode.ai/docs/mcp-servers): plain `http://` for a remote server, and the `X-Api-Key` header (their examples use `https` and header keys or bearer tokens); they do not say that the instructions URL is fetched with headers, so with Require Login it is probably skipped. None of this is tested here. opencode's free models (see the [OpenCode Console docs](https://opencode.ai/docs/zen)) work only from opencode, so this is a way to use them with the printer. |
| Claude in Chrome | Cannot use the printer's tools. It can operate the Fluidd page itself, without the assistant's limits and confirmations. |

#### How the prompt reaches the agent

The prompt is the printer rules, your own `prompt.md` additions and the
`llms.txt` index with absolute links. It holds no key, token or notes.

- **Automatically:** it is the MCP server's `instructions`, which clients that
  use them (Claude Code, for one) add to the agent's context.
- **Prompt picker:** the server has one MCP prompt, `printer_assistant`
  ("Printer assistant"). Claude Code lists it as a slash command and Claude
  Desktop in its attachment menu.
- **Documents:** `llms.txt` and each document are MCP resources
  (`printer://llms.txt`, `printer://docs/...`), so a client can attach them.
  The `read_doc` and `search_docs` tools work as before.
- **Copy and paste:** the panel shows the same text in a box with a **Copy**
  button, and it is served at `http://<printer-ip>/assistant/api/mcp-prompt.md`.
  Paste it as the first message, into a Claude project's instructions, or into a
  Codex `AGENTS.md`. Over about 12 000 characters the `llms.txt` descriptions are
  left out and only the links stay.

Requests must be `application/json`, and a request that carries an `Origin`
header from another site is refused, so a web page elsewhere cannot use the
assistant through your browser.

## Settings

In `extended2.cfg`, set by Firmware Config:

```ini
[ai_assistant]
mode: none            # none (Disabled), enabled, or api (Enabled, with this API)
# llm_url: https://openrouter.ai/api/v1   # mode api: an OpenAI-compatible API
# llm_key: sk-...                          # mode api: its key, - for none
# llm_model: openrouter/free               # mode api: the model
# memory_limit: 300M  # cgroup cap for the assistant
```

With `enabled`, the provider and model are set in the panel. Logs:
`printer_data/logs/ai-assistant.log`.

## How it is built

The daemon and the panel are [ai-assistant](https://github.com/paxx12/ai-assistant),
built into the firmware from `deps/ai-assistant`. This firmware adds the
button (`inject.js`), the nginx configuration, the documents (`llms.txt`,
the U1 rules and the feature drop-ins in `llms.d/`), and the plugins in
`plugins.d/`: one for the U1 (filament load and unload) and one for each
feature that has tools, such as Firmware Config and `extended2.cfg`, filament
data, Remote Screen and push notifications. `S99ai-assistant` reads
`extended2.cfg` and passes everything to the daemon on its command line.
