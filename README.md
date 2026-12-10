# OmaWeb

**Your desktop follows your Omarchy theme, but websites don't. OmaWeb paints
GitHub, Wikipedia, YouTube, Reddit, Hacker News and many more sites in your
theme's colors, using Catppuccin's well-loved website styles. Switch themes
and open tabs repaint by themselves, no reload needed.**

![OmaWeb on Hackerman: catppuccin/userstyles, crates.io, Hacker News and Wikipedia](preview.png)

## Install

OmaWeb works in Google Chrome, which Omarchy installs, and in Chromium, Brave
and Edge. Firefox, Zen and LibreWolf aren't supported (see Good to know).

OmaWeb is on the [Omarchy plugin marketplace](https://plugins.omarchy.org/plugin.html?id=io.github.alxwolfenstein97.omaweb)
as a manual setup. Paste this into a terminal:

```bash
omarchy plugin add https://github.com/AlxWolfenstein97/omaweb.git --enable
~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaweb/install.sh
```

The second line asks before it keeps the sites in step with theme switches.
It installs the small style compiler it needs (`npm`, then LESS in your home
folder), builds the styles for your current theme, and asks for your password
once to tell your browser about OmaWeb's extension. Add `--yes` to answer yes
to everything.

Then **restart your browser once.** That's it: the styled sites now follow
your theme.

## Use it

- **Switch themes as usual.** Open tabs repaint within a second or two.
- **A site looks wrong?** Turn its style off:

  ```bash
  omaweb match https://example.com    # which style paints this page
  omaweb disable <style>              # turn it off; enable turns it back on
  ```

- **Mix themes.** Give the web a different theme than your desktop, like the
  other Oma plugins:

  ```bash
  omaweb theme use tokyo-night    # the web stays Tokyo Night
  omaweb theme auto               # follow the desktop again
  ```

  Using your desktop's own theme follows the desktop again too.
- **Pause everything** with `omaweb disable --all`, and bring it back with
  `omaweb enable --all`.

Every style is on from the start, including sites behind a login, like
Gmail and ChatGPT.

![OmaWeb on Tokyo Night: docs.rs, go.dev, PyPI and MDN](preview-tokyo-night.png)

![OmaWeb on Catppuccin Latte: Wikipedia, GitHub, crates.io and docs.rs](preview-latte.png)

## Sites OmaWeb doesn't know: Dark Reader

Sites with no Catppuccin style stay as the site made them. For those, you can
add [Dark Reader](https://chromewebstore.google.com/detail/dark-reader/eimadpbcbfnmbkopoojfekhnkhdbieeh)
from the Chrome Web Store, and give it your theme's colors:

1. Install Dark Reader. (If the store asks how it should look, pick **Device
   default**.)
2. Make a settings file from your theme:

   ```bash
   omaweb darkreader export
   ```

3. In Dark Reader, open **Settings > Advanced > Import Settings** and pick
   `omaweb-darkreader.json` in your Downloads folder.

The file also tells Dark Reader to stay off every site OmaWeb already paints,
so the two never fight. Dark Reader has no way for other programs to change
its settings, so after a theme switch OmaWeb makes a fresh file and sends you
a notification: import it again when you see it. With more than one browser
profile, import it in each.

**Dark Reader pages look close to OmaWeb's, but not the same.** Dark Reader
only takes your theme's background, text and selection colors, and shifts
each site's own colors toward them. On archlinux.org under Hackerman, for
example, the links stay light blue where GitHub's are Hackerman green. That's
expected: Dark Reader has no setting for link or accent colors.

**Choosing per site:**

| You want | Run this, then import the file again |
|----------|--------------------------------------|
| Dark Reader to paint a site OmaWeb covers | `omaweb darkreader take <site>` |
| OmaWeb to paint it again | `omaweb darkreader restore <site>` |
| Neither to touch a site | `omaweb darkreader unthemed <site>` |
| Start over: every style on, no exceptions | `omaweb reset` |

`omaweb darkreader list` shows the sites you left unthemed.

## Turn it off or remove it

| You want to | Do this |
|-------------|---------|
| Stop painting, keep it installed | `omaweb disable --all` |
| Remove OmaWeb completely | `~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaweb/uninstall.sh --yes` |

Removing it asks for your password to take the extension back out of your
browser; a running browser drops it within seconds. Dark Reader is never
touched.

## Good to know

- **The browser says OmaWeb is "installed by your organization"** and won't
  let you switch it off on the extensions page. That's how Omarchy installs
  its own Chrome extensions too: it's the only way to add an extension that
  isn't from the store. Use `omaweb disable --all` or the uninstaller instead.
- **Firefox, Zen and LibreWolf** refuse extensions that aren't signed by
  Mozilla, and Omarchy doesn't theme their window either.
- **WhatsApp Web is left alone on purpose:** Omarchy's own WhatsApp extension
  already themes it.
- **Theme switches work offline.** The styles are downloaded once and checked
  for updates at most once a week, after `omarchy update`.
- **A style broken by a site's redesign** gets fixed upstream by Catppuccin.
  Turn it off with `omaweb disable <style>` until then.
- **If pages stay plain after installing,** restart the browser and run
  `omaweb doctor`: it checks every piece and says what's missing.

## Siblings

Same idea for desktop apps: [Chroma](https://github.com/AlxWolfenstein97/chroma)
(GTK apps), [OmaOffice](https://github.com/AlxWolfenstein97/omaoffice),
[OmaOBS](https://github.com/AlxWolfenstein97/omaobs),
[OmaCursor](https://github.com/AlxWolfenstein97/omacursor),
[OmaHud](https://github.com/AlxWolfenstein97/omahud),
[OmaBoot](https://github.com/AlxWolfenstein97/omaboot) and
[OmaVT](https://github.com/AlxWolfenstein97/omavt). Chroma's README tells the
longer story of the family.

<details>
<summary><strong>How it works</strong> (for marketplace review and the curious)</summary>

### Three pieces

1. **The compiler.** `omaweb apply` downloads Catppuccin's `import.json`
   bundle of [userstyles](https://github.com/catppuccin/userstyles) once
   (into `~/.cache/omarchy/omaweb/bundle/`), compiles every style with
   `lessc` against the theme's colors, and writes the CSS plus an
   `index.json` (which style matches which addresses) to
   `~/.local/share/omaweb/`. The theme-set hook runs this on every switch.
2. **A native messaging host,** `bin/omaweb-host`, a short Python script the
   browser starts when the extension asks. It sends the index, serves the CSS
   files named in it and nothing else, and tells the extension when a
   rebuild rewrites the index.
3. **The extension,** `extension/` in this repository (about 200 lines of
   JavaScript). It matches each page against the index the way Stylus does,
   and adds the CSS after the page's own stylesheets, as Stylus does, so the
   style wins ties. When the host reports a new index, it swaps the CSS in
   every open tab: that's the live repaint.

The extension is packed and signed on your machine with a key that never
leaves it (`~/.local/share/omaweb/webext/key.pem`, mode 0600), so its id is
per-machine. A browser policy points at a local `updates.xml`: the browser
installs the extension on its next start, and a newer pack on a later start.

### What it writes

- **One policy file per browser, with `sudo`:** `omaweb.json` holding a single
  `ExtensionInstallForcelist` entry, in `/etc/opt/chrome/policies/managed`,
  `/etc/chromium/policies/managed`, `/etc/brave/policies/managed` or
  `/etc/opt/edge/policies/managed`. Omarchy's own
  `omarchy-extensions.json` isn't touched. Nothing else goes into `/etc`.
  `install.sh --no-policy` skips this; then load
  `~/.local/share/omaweb/webext/OmaWeb` by hand (Developer mode, Load
  unpacked).
- **A native host registration** in each browser's config folder.
- **Two hooks:** `~/.config/omarchy/hooks/theme-set.d/omaweb` runs
  `omaweb sync` (rebuild, then refresh the Dark Reader file) on every theme
  switch, and `~/.config/omarchy/hooks/post-update.d/omaweb` runs
  `omaweb refresh --if-older 7` after `omarchy update`. The download is
  conditional (`If-None-Match` / `If-Modified-Since`), so an unchanged bundle
  costs one small request.
- **`lessc`** under `~/.local/share/omaweb/less`, installed with npm (npm
  itself via `omarchy-pkg-add` if missing: Omarchy ships Node without it).
- **`~/.config/omaweb/config.json`:** your choices (see below).
- **A link** to `omaweb` in `~/.local/bin`.
- **With Dark Reader installed,** `~/.local/share/omaweb/darkreader.json` and
  a visible copy for its file picker, by default
  `~/Downloads/omaweb-darkreader.json` (`omaweb darkreader copy-to` moves it
  or turns it off). Without Dark Reader, nothing is written outside OmaWeb's
  own folders.

### Your settings

```json
{
  "version": 1,
  "theme": "auto",
  "overrides": { "twitter": false },
  "darkreader": { "unthemed": [] }
}
```

- `theme`: `auto` follows the desktop; a theme name pins the web to it.
- `overrides`: per-style on or off. Missing styles are on.
- `darkreader.unthemed`: sites both engines stay off. It's merged into every
  export, so a Dark Reader import can't wipe it.

`omaweb state export` writes these choices to one JSON file and
`omaweb state import FILE [--replace]` merges them on another machine. It
holds no credentials, but it does name sites you care about.

### The Dark Reader file

- the theme's background and text, its muted shade for selection (the
  surface2 slot Catppuccin's own Dark Reader recipe uses) and `surface1` for
  the scrollbar, with Dark Reader's dynamic mode;
- `mode` 1 for dark themes and 0 for light ones, so a light theme gets a
  light web;
- `disabledFor`: every site an enabled OmaWeb style paints, plus your
  unthemed sites. Regular expressions stay regular expressions, and path
  prefixes keep their path, so Dark Reader isn't turned off for a whole
  domain when OmaWeb only paints part of it;
- `detectDarkTheme: true`, so sites with their own dark mode are left alone.

The import replaces Dark Reader's theme and site lists, and keeps its other
settings. Catppuccin's manual Dark Reader recipe works the same way, with the
colors copied by hand instead of from `colors.toml`.

### Colors

`tests/catppuccin_parity.py` feeds Omarchy's Catppuccin and Catppuccin Latte
themes through the palette mapping and compares all 26 slots with the
official [catppuccin/palette](https://github.com/catppuccin/palette). Every
slot Omarchy has (surfaces, text, the main accents) must come out exact; the
shades Omarchy lacks are blends kept within a recorded error. Mauve is the
theme accent on purpose, so your accent shows wherever a Catppuccin style
uses its own.

### Security

- **No server, no port, no certificate.** CSS travels over the browser's
  native messaging pipe.
- **The host answers only OmaWeb.** Its registration allows exactly one
  extension, and it serves only CSS files named in the current index, inside
  the build folder.
- **Nobody else can publish an update** to your OmaWeb extension: the
  signing key stays on this machine.
- **Small permissions:** `nativeMessaging`, `scripting` and `webNavigation`,
  plus host access to add CSS. No content scripts, network requests or
  storage.
- **The bundle is data, not code.** The palette library is inlined instead of
  imported, and OmaWeb rejects `@plugin`, inline JavaScript, file-reading
  functions (`data-uri()`, `image-size()`) and any import that isn't plain
  CSS, checked on the raw text so a comment can't hide one. A tampered bundle
  can change CSS; it can't run code or read local files.

### Older installs

OmaWeb 1.0 used Stylus as the injector, through a helper loaded with
`--load-extension`; Google Chrome stopped honoring that flag in version 137.
Installing over 1.0 removes the old flag and folder. Your own Stylus install
stays; its `OmaWeb · …` styles no longer do anything and can be deleted.

### Setup, consent and removal

`omarchy plugin add` only copies the code. The hooks change your Omarchy
config, so `install.sh` asks first; `--yes` answers yes, and
`--no-theme-hook` leaves both hooks out. `omaweb browser status` shows, per
browser, whether the policy is current, the host is registered and the
extension installed. The policy covers every profile of a browser.

`uninstall.sh` removes the policy files (`sudo`), host registrations, both
hooks, the packed extension and key, the built styles and the `omaweb` link,
and keeps your config. `--yes` also removes `~/.config/omaweb` and the plugin.

`omarchy plugin disable` stops the shell service only: the theme hook keeps
the styles current until you uninstall.

### Command line

```
omaweb                              # the current state
omaweb status | doctor [--json]
omaweb apply [--force] [--no-fetch] [--quiet] [--jobs N] [--timeout S]
omaweb sync [--no-notify]
omaweb fetch [--force] [--json] [--quiet]
omaweb refresh [--if-older DAYS] [--quiet]
omaweb scan [--offline] [--json] [--quiet]   # what changed upstream
omaweb list [--enabled|--disabled] [--json]
omaweb enable | disable <style>... | --all
omaweb match <url> [--all]
omaweb reset [--dry-run] [--yes] [--json] [--path FILE]
omaweb theme show | list | use <name> | auto
omaweb state export [FILE] | import FILE [--replace]
omaweb darkreader export | take | restore | unthemed <site> [--remove] | list | copy-to [PATH] [--off] [--default]
omaweb browser detect | status [--json] | install [--no-policy] [--quiet] | remove [--keep-files]
bash ~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaweb/check.sh
```

`omaweb scan` compares the cached bundle with Catppuccin's current one and
lists what was updated, added, removed or changed, marking styles you use. It
writes `scan.json` and `scan.md` to `~/.local/state/omarchy/omaweb/`, and
never changes a style on its own.

`check.sh` builds into a temporary folder and never writes a real policy: it
covers the compiler, the LESS guard, the host protocol (index, chunked CSS,
refused paths, live push), the extension pieces (key, id, policy, host
registration), the 1.0 cleanup, the Dark Reader export, enable and disable,
the bundle diff, theme pinning and the state file. CI runs it on every push.

### Credits

- [Catppuccin userstyles](https://github.com/catppuccin/userstyles): the
  styles themselves. OmaWeb only recolors them.
- [Stylus](https://github.com/openstyles/stylus): OmaWeb matches addresses
  the way Stylus does, so Catppuccin's sections behave the same.
- [Dark Reader](https://github.com/darkreader/darkreader): the optional
  engine for everything else.
- [Omarchy](https://omarchy.org/): the theme pipeline and hooks.

</details>

## License

MIT, see [LICENSE](LICENSE).
