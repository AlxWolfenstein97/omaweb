# OmaWeb audit

The "trust nothing" pass: each claim in the README was read against the code
and tried on a real Omarchy 4.6 box. Where they disagreed, the code or the
README was fixed. This file says what was checked, how, and how to check it
again. `./check.sh` covers everything marked *(check.sh)*.

Last pass: 2026-12-18, OmaWeb 1.7.32.

## What it touches

| Where | What | Who writes it |
|---|---|---|
| `~/.config/omaweb/config.json` | your settings | OmaWeb, as you |
| `~/.local/share/omaweb/` | the extension, built styles, index, reader data | OmaWeb, as you |
| `/etc/{chromium,opt/chrome,opt/edge,brave}/policies/managed/omaweb.json` | force-install policy | `omaweb browser install`, with sudo, from a terminal only |
| `~/.config/<browser>/NativeMessagingHosts/` | the native host's manifest | install, as you |
| `~/.config/omarchy/hooks/{theme-set,post-update}.d/omaweb` | hooks | install |
| `~/Downloads/omaweb-darkreader.json` | Dark Reader import file | only with Dark Reader installed, an explicit `omaweb darkreader export`, or a `--path` you give |

Nothing else outside OmaWeb's folders.

## Checked

- **Network.** Only GitHub (Catppuccin's userstyles) and npm (Dark Reader).
  The Dark Reader package is checked against npm's sha512 before use, and
  downloads are conditional (ETag).
- **The native host** serves only files listed in the current index, under
  its own root. The extension has no `externally_connectable`, so web pages
  can't message it.
- **Root.** Nothing runs sudo without a terminal *(check.sh)*. Before 1.7.29,
  every theme switch and the shell's start-up run tried `sudo -n` in the
  background. A browser installed later gets a notification whose button
  opens a terminal.
- **Browsers.** Chromium, Chrome, Edge, Brave and Brave Origin (every
  Chromium browser in Omarchy's Install menu), checked by screenshot.
  Firefox and Zen are not supported: Zen ignores `browser.theme.update`, so
  its frame can't follow the theme live the way Omarchy's BrowserThemeColor
  policy does for Chromium.
- **Pause.** `omaweb pause` stops every engine *(check.sh)*. The README used
  to say `disable --all` paused everything, but that only turned the styles
  off and the reader took over. Checked live in Brave.
- **Settings are kept.** `engine modes site` was dropped on every load before
  1.7.30 *(check.sh)*.
- **Updates reach open browsers.** The host exits when its own code changes
  and the extension reconnects in 5 s (1.7.31). Checked live: touching a file
  in `lib/omaweb/` replaced the host within 10 s.
- **Theme switches.** The hook compiles nothing and doesn't reload Hyprland or
  restart anything. Styles compile when a page asks for them.

## How to check again

1. `./check.sh`
2. Open Wikipedia in each Chromium browser and switch between Catppuccin and
   Catppuccin Latte: pages and the frame follow within a second or two.
3. `omaweb pause` makes pages show their own colors; `omaweb resume` brings
   the theme back.
4. `grep -rn "sudo" lib/` should only show the terminal-only paths in
   `webext.py`.

## Not yet

- The uninstaller, in a VM (running it here would remove the real setup).
- A Latte screenshot pass in all five browsers, with the final runs.
