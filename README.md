# OmaWeb

**Omarchy themes your browser. OmaWeb reshapes the official Catppuccin
userstyles bundle to the active theme and paints it with a small extension of
its own. Theme switches repaint open tabs live: no import, no reload.**

![OmaWeb on Hackerman — catppuccin/userstyles, crates.io, Hacker News and Wikipedia](preview.png)

Stock Catppuccin userstyles are beautiful, but they are *Catppuccin*: a fixed
palette chosen by hand. Your desktop is Hackerman neon, Tokyo Night blue or
Catppuccin Latte cream; your browser is still pastel. OmaWeb closes that gap.

It compiles the official [Catppuccin userstyles](https://github.com/catppuccin/userstyles)
bundle against your active Omarchy `colors.toml`. A small OmaWeb extension
injects the result into matching pages. It is force-installed the same way
Omarchy installs its own browser extensions, through the browser's policy
directory, so it works in Google Chrome as well as Chromium, Brave and Edge.

Sites that no Catppuccin style covers stay as the site ships them. For those
there is an optional Dark Reader settings file generated from the same theme.

## What you get

- **The whole Catppuccin userstyle set**, reshaped to *your* palette,
  covering GitHub, Wikipedia, Hacker News, YouTube, Reddit, ChatGPT,
  Gmail, docs.rs, crates.io, MDN, Go, PyPI, search engines and more.
- **Live theme switches.** `omarchy theme set` rebuilds the CSS and every open
  tab repaints within a second or two. Nothing to import, nothing to reload.
- **Live per-style toggles.** `omaweb disable <id>` and `omaweb enable <id>`
  repaint open tabs the same way. Every style is on by default, including the
  login-walled ones.
- **Theme mixing, like the other Oma plugins.** Pin the browser to any
  installed theme while the desktop stays where it is: `omaweb theme use
  tokyo-night`, the same move as `omahud set`, `omacursor set` or `omavt set`.
  Using the desktop's own theme unpins, so OmaWeb follows the next switch again.
- **Fresh styles without effort.** After `omarchy update`, OmaWeb checks for a
  newer Catppuccin bundle at most once a week and rebuilds when it changed.
- **An optional Dark Reader bridge** for sites Catppuccin does not cover, in
  the same palette, and told which sites to leave to OmaWeb.
- **A portable state bundle.** Config only, no credentials.

![OmaWeb on Tokyo Night — docs.rs, go.dev, PyPI and MDN](preview-tokyo-night.png)

![OmaWeb on Catppuccin Latte — Wikipedia, GitHub, crates.io and docs.rs](preview-latte.png)

## How it works

There are three pieces.

First, `omaweb apply` downloads the Catppuccin `import.json` bundle once,
compiles every style with `lessc` against the theme palette, and writes the CSS
plus an `index.json` (which style matches which URLs) to
`~/.local/share/omaweb/`. The theme-set hook runs this on every theme switch.

Second, a native messaging host (`bin/omaweb-host`, a short Python script) is
started by the browser when the extension asks for it. It sends the extension
the style index, serves CSS for the files in that index and nothing else, and
watches `index.json`: when a rebuild rewrites it, the host tells the extension.

Third, the OmaWeb extension (`extension/` in this repository, about 200 lines
of JavaScript) matches each page against the index the way Stylus does, and
adds the CSS as a stylesheet placed after the page's own, as Stylus does, so
the style wins ties. When the host reports a new index, the extension swaps
that stylesheet in every open tab. That is the live repaint.

The extension is packed and signed on your machine with a key that never leaves
it (`~/.local/share/omaweb/webext/key.pem`), so its id is per-machine. The
policy file points the browser at a local `updates.xml`; the browser installs
the extension on its next start, and installs a newer pack on a later start
after an OmaWeb update.

**WhatsApp Web is deliberately not themed.** Omarchy ships a WhatsApp Slim
extension that already makes WhatsApp Web follow the system theme. OmaWeb
skips the Catppuccin WhatsApp style and tells Dark Reader to leave
`web.whatsapp.com` alone. This is a hard exclusion, not a toggle.

## Requirements

- Omarchy (any theme with `colors.toml`)
- Python 3.9+
- `lessc`. The installer puts it under `~/.local/share/omaweb/less` with npm,
  and installs npm first if it is missing.
- Google Chrome, Chromium, Brave, Brave Origin or Edge. Vivaldi works if you
  load the packed extension by hand; it has no known policy directory.
- sudo once, to write the browser policy file into `/etc`.
- optionally, [Dark Reader](https://chromewebstore.google.com/detail/dark-reader/eimadpbcbfnmbkopoojfekhnkhdbieeh)
  for sites no style covers.

OmaWeb supports the Chromium family only. Firefox, Zen and LibreWolf refuse
unsigned extensions, and Omarchy does not theme their outer shell either. The
installer detects them and says so.

Stylus is no longer needed. OmaWeb 1.0 used it as the injector, through an
unpacked helper loaded with `--load-extension`; Google Chrome stopped honoring
that flag in version 137. If you installed 1.0, the installer removes the old
flag and folder. Your Stylus install is yours and stays; you can delete its
`OmaWeb · …` styles, which no longer do anything.

## Install

Installing the plugin from the Omarchy marketplace only drops the code. Run the
installer in a terminal (it asks before arming the hooks):

```bash
~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaweb/install.sh
```

`--yes` arms everything without asking. The installer:

1. installs `lessc` if needed;
2. arms two hooks: `theme-set.d/omaweb` rebuilds on every theme switch, and
   `post-update.d/omaweb` checks for a newer Catppuccin bundle after `omarchy
   update` when the last check is over a week old (`--no-theme-hook` removes
   both);
3. compiles the bundle for the current theme;
4. runs `omaweb browser install`: packs the extension, registers the native
   host for each Chromium-family browser config folder, and writes
   `omaweb.json` into each browser's managed policy directory with sudo;
5. links `omaweb` into `~/.local/bin`.

Then restart the browser once. `omaweb browser status` shows, per browser,
whether the policy is current, the host is registered, and the extension is
installed. The policy reaches every profile of the browser, so a second Chrome
profile gets OmaWeb too, the first time you open it; there is nothing to set
up per profile.

The policy is a single `ExtensionInstallForcelist` entry, so it does not touch
Omarchy's own `omarchy-extensions.json`. The browser shows OmaWeb as installed
by your organization and does not let you disable it from the extensions page;
use `omaweb disable --all` to stop painting, or the uninstaller to remove it.
`--no-policy` skips the root step; load `~/.local/share/omaweb/webext/OmaWeb`
by hand instead, with Developer mode and Load unpacked on the extensions page.
Its manifest carries the same key, so the id matches the host registration.

On a new box the CSS does not come from git. The repository holds the compiler
and the extension; the bundle is downloaded into
`~/.cache/omarchy/omaweb/bundle/` and the build goes to `~/.local/share/omaweb/`.
A cached bundle is reused offline, so a theme switch never needs the network.

To refresh the bundle by hand instead of waiting for the weekly check:

```bash
omaweb scan       # what changed upstream since the cached bundle
omaweb refresh    # download a newer bundle if there is one, and rebuild
```

The download is conditional (`If-None-Match` / `If-Modified-Since`), so an
unchanged bundle costs one small request. New styles, removed styles and fixes
all land through the live repaint; nothing needs importing.

Your enable, disable, `take`, `restore` and `unthemed` choices live in
`~/.config/omaweb/config.json` and survive every rebuild.

## Dark Reader (separate, optional)

OmaWeb styles the sites it knows. Dark Reader is the fallback for everything
else: a full JS theming engine that handles shadow DOM and background images
better than a page repaint. It is **not** installed by `install.sh` and is not
part of the automatic theme hook, because Dark Reader keeps its settings in
private extension storage and has no external control API. Its settings import
is a manual step.

Dark Reader pages look close to OmaWeb's but not the same. Dark Reader only
takes your theme's background, text and selection colors, and shifts each
site's own colors toward them. On archlinux.org under Hackerman, for example,
the links stay a light blue where GitHub's are Hackerman's green, and the text
comes out slightly bluer. Dark Reader has no setting for accent or link colors,
so that difference is expected.

### Install Dark Reader

Install
[Dark Reader](https://chromewebstore.google.com/detail/dark-reader/eimadpbcbfnmbkopoojfekhnkhdbieeh)
from the Chrome Web Store. OmaWeb does not install or modify it. The Arch
`extra/dark-reader` package trails the store release.

If the Chrome Web Store asks about themes or its look while you're on Dark
Reader's page, pick **Device default**. The store follows Omarchy's light or
dark mode like the rest of Chrome, and no extension can change store pages,
Dark Reader and OmaWeb included. Inside Dark Reader, leave theme options at their defaults too: OmaWeb's
import sets its colors to the same Catppuccin recipe that paints everything
else, and extra Dark Reader themes would drift from the rest of your desktop.

### Generate and import the theme

```bash
omaweb darkreader export
```

This writes `~/.local/share/omaweb/darkreader.json` and a visible copy at
`~/Downloads/omaweb-darkreader.json`. In Dark Reader, open
**Settings → Advanced → Import Settings** and pick the visible copy. The import
applies immediately; no browser restart is needed. It replaces Dark Reader's
theme and its enabled/disabled site lists, so exclusions you added inside Dark
Reader are replaced; OmaWeb's own `unthemed` opt-outs are merged into the file
and survive. The rest of Dark Reader's settings are kept. `--json` prints the
payload instead of writing files, and `--path FILE` writes an extra copy.
`omaweb status` shows whether an export exists.

Dark Reader keeps its settings per browser profile. If you use more than one
profile, import the file in each one you want themed.

The file contains:

- the active theme's `base` background and `text` colour, the theme's raw
  muted shade for selection (the same surface2 slot Catppuccin's own recipe
  uses, rather than a derived blend) and `surface1` for the scrollbar, with
  Dark Reader's dynamic-theme engine;
- `mode: 1` for a dark theme and `mode: 0` for a light one, so a Latte-style
  theme gets a light web instead of a dark one;
- `disabledFor`: every site that an enabled OmaWeb style already paints, plus
  every site in `darkreader.unthemed`. A disabled style is skipped too. Regexp
  matches stay regexps, and path prefixes keep their path, so Dark Reader is
  not switched off for a whole host when OmaWeb only themes one path.
  Duplicate entries and paths already covered by a bare host are dropped;
- `detectDarkTheme: true`, so sites with their own dark mode are left alone.

### After a theme switch

Dark Reader cannot watch Omarchy's theme, and it has no policy or external
settings API to push colors into. So the theme hook does the part that can be
automated: it regenerates the settings on every switch, and when Dark Reader is
installed and its colors actually changed, it refreshes the importable copy and
sends one desktop notification saying so. Import the file again when you see
it. Without Dark Reader installed, nothing is written outside OmaWeb's own
folder.

### Where the file goes

The real file is `~/.local/share/omaweb/darkreader.json`. Dark Reader's file
picker hides dot folders, so OmaWeb also keeps an importable copy, by default
`~/Downloads/omaweb-darkreader.json`. To move it or turn it off:

```bash
omaweb darkreader copy-to ~/Documents/darkreader.json   # somewhere else
omaweb darkreader copy-to --off      # no copy; in the picker, press Ctrl+L
                                     # and type ~/.local/share/omaweb/darkreader.json
omaweb darkreader copy-to --default  # back to ~/Downloads
omaweb darkreader copy-to            # show the current setting
``` The import applies live
and replaces Dark Reader's theme and site lists. This is the same model as
Catppuccin's manual Dark Reader recipe, but the colours come from the live
`colors.toml` instead of being copied by hand.

### Letting Dark Reader take a site

Dark Reader is disabled on every site an enabled OmaWeb style paints. If a
covered site looks broken — or you simply prefer Dark Reader there — hand it
over:

```bash
omaweb darkreader take wiki.archlinux.org
```

That disables the OmaWeb style(s) that paint the site, clears any `unthemed`
opt-out for it, and regenerates the settings file. Import
`~/Downloads/omaweb-darkreader.json` in Dark Reader. The command prints the
style ids it disabled.

To hand the site back to Catppuccin, use the inverse:

```bash
omaweb darkreader restore wiki.archlinux.org
```

That re-enables every OmaWeb style that covers the site, removes any `unthemed`
opt-out, rebuilds, and regenerates the settings file, so import it once more.
`omaweb enable arch-wiki` (or whichever id) works too, but `restore` takes the
site rather than the id and keeps Dark Reader in sync.

If a style paints several sites, `take` prints a note, because handing one site
to Dark Reader also disables that style everywhere else. `omaweb match <url>
--all` lists the styles that cover a page including disabled ones, marked
`(disabled)`, which is the quickest way to find what `take` turned off.

### Leaving a site unthemed

If Dark Reader's result is worse than the raw page, keep both engines off:

```bash
omaweb darkreader unthemed moddb.com
```

This disables any OmaWeb style that covers the site and adds it to the generated
`disabledFor` list, so Catppuccin and Dark Reader both stay out. The opt-out
lives in `~/.config/omaweb/config.json` under `darkreader.unthemed` and is
merged into every export, so a Dark Reader settings import does not wipe it.

`omaweb darkreader list` shows the opt-outs. `omaweb darkreader unthemed <site>
--remove` lets Dark Reader theme the site again, and `omaweb darkreader restore
<site>` hands it back to Catppuccin. `omaweb status` also shows the opt-outs.

> `archlinux.org` has no OmaWeb style; `arch-wiki` covers only
> `wiki.archlinux.org`. If the main Arch site looks themed, that is Dark
> Reader's dynamic theme, not Catppuccin.

### Resetting exclusions

If you lose track of what you turned off, clear every per-site choice at once:

```bash
omaweb reset --dry-run   # show what would be cleared
omaweb reset             # ask first, then rebuild
```

That removes every style override and every `darkreader.unthemed` opt-out, so
all styles are on again, and regenerates the Dark Reader settings. A pinned
theme is kept. `--yes` skips the prompt, and `--path FILE` writes the settings
somewhere other than `~/Downloads`.

## Commands

```
omaweb apply [--force] [--no-fetch] [--quiet] [--jobs N] [--timeout S]
omaweb fetch [--force] [--json] [--quiet]
omaweb refresh [--if-older DAYS] [--quiet]
omaweb sync [--no-notify]
omaweb scan [--offline] [--json] [--quiet]
omaweb status [--json]
omaweb doctor [--json]
omaweb list [--enabled|--disabled] [--json]
omaweb enable  <style-id>... | --all
omaweb disable <style-id>... | --all
omaweb reset   [--dry-run] [--yes] [--json] [--path FILE]
omaweb match   <url> [--all]
omaweb state   export [FILE] | import FILE [--replace]
omaweb darkreader export [--json] [--path FILE]
omaweb darkreader take <site> [--json] [--path FILE]
omaweb darkreader restore <site> [--json] [--path FILE]
omaweb darkreader unthemed <site> [--remove] [--json] [--path FILE]
omaweb darkreader list [--json]
omaweb darkreader copy-to [PATH] [--off] [--default]
omaweb browser detect|status [--json]
omaweb browser install [--no-policy] [--quiet] | remove [--keep-files]
omaweb theme   show|list|use <name>|auto
```

`omaweb sync` is what the theme hook runs: rebuild, then refresh the Dark
Reader file. `omaweb refresh` is what the post-update hook runs.
`omaweb` with no arguments prints the current state. `omaweb match <url>` shows
which enabled styles match a page, which is the quickest way to find the id to
disable or hand to Dark Reader. Add `--all` to include disabled styles, marked
`(disabled)`.

## Configuration

`~/.config/omaweb/config.json` (created on first run):

```json
{
  "version": 1,
  "theme": "auto",
  "overrides": {
    "twitter": false
  },
  "darkreader": {
    "unthemed": []
  }
}
```

- `theme` — `auto` follows the desktop theme. An installed Omarchy theme name
  (for example `tokyo-night`) paints the browser in that theme instead, while the
  desktop stays where it is. See [Mixing themes](#mixing-themes).
- `overrides` — explicit per-style on/off. Missing keys are on, including the
  login-walled styles. `omaweb disable <id>` opts one out; `omaweb disable
  --all` opts the whole set out, and `omaweb enable --all` turns it back on.
  Both are live and write overrides.
- `darkreader.unthemed` — sites where Dark Reader must stay off because the raw
  page is better than its approximation (`["moddb.com"]`). `omaweb darkreader
  unthemed <site>` manages this; the list is merged into every generated
  `disabledFor`, so importing Dark Reader settings does not wipe it.

Styles that need an account (Gmail, ChatGPT, Instagram, LinkedIn, …) are
enabled like everything else, so a fresh box exercises the whole set. Use
`omaweb disable <id>` if a half-painted login page bothers you in normal use.

## Mixing themes

OmaWeb can render in a different installed theme than the desktop. This is the
same idea as the other Oma appearance plugins: `omahud set tokyo-night` pins the
HUD palette, `omacursor set tokyo-night` repaints the pointer, `omavt set
tokyo-night` rewrites the TTY drop-in — each paints one surface from a chosen
palette without flipping the whole machine.

```bash
omaweb theme list              # installed Omarchy themes
omaweb theme use tokyo-night    # pin OmaWeb to Tokyo Night
omaweb theme show              # what OmaWeb is rendering, and why
omaweb theme auto              # follow the desktop again (so does using the desktop's own theme)
```

The pin lives in `config.json` as `"theme": "tokyo-night"`. A theme switch still
runs the hook, but `omaweb apply` keeps the pinned palette until you clear it.
`omaweb theme show` names both the pinned theme and the desktop theme, so the
state is never ambiguous.

## Bundle changes

`omaweb scan` answers one question: has Catppuccin changed anything since the
bundle OmaWeb compiled? It downloads the current `import.json` next to the
cached copy, compares style versions and source digests, and lists what is
updated, added, removed or changed in place. Styles enabled here are marked, so
you can see whether a change affects your setup before refreshing.

```bash
omaweb scan
omaweb scan --offline          # compare against the last downloaded copy
```

It writes `scan.json` and `scan.md` to `~/.local/state/omarchy/omaweb/`. The
upstream copy and its ETag live in `~/.cache/omarchy/omaweb/scan/`, so the next
scan is a conditional request rather than a full download.

The scan is advisory. OmaWeb never disables or patches a style on its own; you
decide what to turn off with `omaweb disable`, and `omaweb fetch && omaweb
apply` picks up the newer bundle.

## Portable state

`omaweb state export` writes one JSON bundle with the config: theme pin,
per-style overrides and Dark Reader opt-outs. `omaweb state import` merges it
into another box:

```bash
omaweb state export                  # ~/omaweb-state.json
omaweb state import ~/omaweb-state.json
omaweb state import ~/omaweb-state.json --replace
```

Merging keeps existing overrides, adds the incoming ones, and unions the
`unthemed` lists. `--replace` replaces the config instead. The bundle contains
no credentials, but it does name the sites you care about, so treat it like a
dotfile.

The bundle itself is still downloaded and compiled on each box; the state file
only carries the choices. Scan data is not portable: it is a cache of what
upstream looked like at one moment, so a fresh box runs `omaweb scan` instead.

## Limits, honestly

- **Firefox, Zen and LibreWolf are out of scope.** They refuse unsigned
  extensions, and Omarchy does not theme their outer shell either.
- **The extension is policy-installed.** The browser labels it as managed by
  your organization. That is the mechanism Omarchy uses for its own extensions
  in Google Chrome; it is the only way to install a non-store extension there.
- **A new OmaWeb version reaches the browser on its next start**, or at its
  own periodic extension update check, whichever comes first. CSS and
  theme changes are live; only a change to the extension code itself waits for
  a restart.
- **OmaWeb is CSS only.** A site that needs scripted theming is left to Dark
  Reader or the site's own dark mode.
- **A theme switch does not update Dark Reader by itself.** OmaWeb rewrites the
  file and notifies you; the import is yours.
- **Login walls are enabled like everything else.** A public login page can
  look half-painted; disable that style or hand it to Dark Reader.
- **Catppuccin styles are upstream.** When a site breaks its style, the fix
  comes from the Catppuccin bundle. OmaWeb does not patch individual styles.
- **Some styles are skipped.** The Stylus manager's own style and WhatsApp Web
  have no use here; `omaweb status` counts them as skipped.

## Troubleshooting

Start with `omaweb doctor`. It checks Python, `lessc`, the theme, the cached
bundle, the build, the packed extension, each browser's policy and host, and
the config.

Common cases:

- Pages are unstyled after install: restart the browser once, then run `omaweb
  browser status`. If the policy reads `missing` or `outdated`, run `omaweb
  browser install`.
- In Chrome, `chrome://policy` lists `ExtensionInstallForcelist` with the
  OmaWeb id when the policy is in place.
- Theme changed but tabs did not: run `omaweb apply`; the tabs repaint when it
  finishes. If they still do not, run `omaweb browser status` and check that
  the host is registered.
- `omaweb` not found: re-run the installer, or add `~/.local/bin` to `PATH`.
- Dark Reader ignores the import: run `omaweb darkreader export` and import the
  visible copy in `~/Downloads`.
- A covered site looks broken: `omaweb darkreader take <site>`. To give it back
  to Catppuccin: `omaweb darkreader restore <site>`.
- You lost track of takes and opt-outs: `omaweb reset --dry-run`, then `omaweb
  reset`.
- A style is broken upstream: `omaweb disable <id>` until the next refresh.

`omaweb status` is the one-screen summary: theme, styles, bundle age,
extension id and per-browser state, and the Dark Reader export.

## Security

- **No server, no port, no certificate.** CSS travels from the native host to
  the extension over the browser's native messaging pipe.
- **The host answers only OmaWeb.** Its registration lists exactly one allowed
  extension origin, and it serves only CSS files named in the current index,
  inside the build folder. Any other path gets an empty answer.
- **The signing key stays on this machine**, mode 0600. Nobody else can
  publish an update to your OmaWeb extension id.
- **Small permissions.** The extension asks for native messaging, scripting
  and navigation events, plus host access to inject CSS. It has no content
  scripts, no network requests and no storage.
- **One root write.** `omaweb.json` in each browser's managed policy folder,
  installed with sudo, removed by the uninstaller. Nothing else touches `/etc`.
- **The bundle is data, not code.** The palette library is inlined into the
  stylesheet instead of imported, so no LESS import survives to open a nested
  parser. OmaWeb rejects `@plugin`, inline JavaScript, file-reading functions
  (`data-uri()`, `image-size()`) and every import that is not plain CSS, on the
  raw stylesheet text, so a string or comment cannot hide one. A replaced
  Catppuccin export can change CSS; it cannot run Node code or embed local
  files.
- **No patched third-party extension.** Dark Reader is the store build.
- **No credentials.** The portable state contains config only.

## Disable vs remove

`omarchy plugin disable` stops the shell service only. The theme hook still
runs, so the CSS stays current on every theme switch.

`omaweb disable --all` keeps everything installed but paints nothing.

`./uninstall.sh` removes the policy files (sudo), the host registrations, both
hooks, the packed extension and key, generated data and the CLI link. A
running browser notices the policy is gone and removes the extension within
seconds; otherwise it goes on the next start. Config is kept.

`./uninstall.sh --yes` does the same, removes `~/.config/omaweb`, and asks
Omarchy to remove the plugin. Dark Reader is never touched.

## Check

```bash
bash ~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaweb/check.sh
```

The check is hermetic: it builds into a temporary config and exercises the
compile path, the LESS guard, the native host protocol (index, chunked CSS,
refused paths, live index push), the extension install pieces (key, id,
policy, host registration), removal of the 1.0 flag, the Dark Reader export,
enable and disable, the bundle diff, the theme override, and the config-only
state bundle. It never writes a real policy. CI runs it on every push.

`tests/catppuccin_parity.py` feeds Omarchy's Catppuccin and Catppuccin Latte
themes through the palette mapping and compares all 26 slots with the official
[catppuccin/palette](https://github.com/catppuccin/palette). Every slot Omarchy
has (surfaces, text, the main accents) must come out exact; the shades Omarchy
lacks are blends kept within a recorded error. Mauve is the theme accent on
purpose, so your theme's accent shows wherever a Catppuccin style uses its
accent.

## Credits

- [Catppuccin userstyles](https://github.com/catppuccin/userstyles) — the
  styles themselves. OmaWeb only recolours them.
- [Stylus](https://github.com/openstyles/stylus) — OmaWeb matches URLs the
  way Stylus does, so the Catppuccin sections behave identically.
- [Dark Reader](https://github.com/darkreader/darkreader) — the optional engine
  for everything Catppuccin does not cover.
- Sibling extenders: [Chroma](https://github.com/AlxWolfenstein97/chroma),
  [OmaOBS](https://github.com/AlxWolfenstein97/omaobs),
  [OmaCursor](https://github.com/AlxWolfenstein97/omacursor),
  [OmaBoot](https://github.com/AlxWolfenstein97/omaboot),
  [OmaVT](https://github.com/AlxWolfenstein97/omavt),
  [OmaHud](https://github.com/AlxWolfenstein97/omahud),
  [OmaMenu](https://github.com/AlxWolfenstein97/omamenu),
  [OmaOffice](https://github.com/AlxWolfenstein97/omaoffice).
- Theme previews: Hackerman, Catppuccin Latte and Tokyo Night, all from the
  Omarchy theme set.
- [Omarchy](https://omarchy.org/) — the theme pipeline and `theme-set` hooks
  OmaWeb stays aligned with.

## License

MIT — see [LICENSE](LICENSE).
