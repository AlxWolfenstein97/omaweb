# OmaWeb

**Your desktop follows your Omarchy theme, but websites don't. OmaWeb paints
them in your theme's colors, whichever theme you're on. Sites Catppuccin has
a style for (GitHub, Wikipedia, YouTube, Reddit, Hacker News and over a
hundred more) get that style in your colors. Sites built on color variables,
as many modern ones are, can get those variables pointed at your theme. Every
other site gets Dark Reader's engine, run by OmaWeb in the same colors, with
links on your accent. Per-site fixes update by themselves. Switch themes and
open tabs repaint, no reload needed.**

Catppuccin-inspired: the colors follow [Catppuccin's userstyles](https://github.com/catppuccin/userstyles), and it works with every Omarchy theme.

![OmaWeb on Hackerman: Wikipedia, MDN, Project Gutenberg and OpenStreetMap](preview.png)

## Install

OmaWeb works in Google Chrome, which Omarchy installs, and in the other
browsers of **Install > Browser** built on Chromium: Chromium, Brave, Brave
Origin and Edge. Firefox and Zen aren't supported (see Good to know).

Paste this into a terminal:

```bash
omarchy plugin add https://github.com/AlxWolfenstein97/omaweb.git --enable
~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaweb/install.sh
```

The second line asks before it keeps the sites in step with theme switches.
It installs the small style compiler it needs (`npm`, then LESS in your home
folder), downloads Dark Reader's engine, builds the styles for your current
theme, and asks for your password once to tell your browser about OmaWeb's
extension. Add `--yes` to answer yes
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

- **Mix themes.** Give the web a different theme than your desktop (a light
  one for long reading, say), like the other Oma plugins:

  ```bash
  omaweb theme use tokyo-night    # the web stays Tokyo Night
  omaweb theme auto               # follow the desktop again
  ```

  Using your desktop's own theme follows the desktop again too.
- **Pause everything** with `omaweb pause`, and bring it back with
  `omaweb resume`: every switch comes back as it was.
- **Your own server.** Some styles are for apps you host yourself
  (OpenMediaVault, Syncthing) and only know a placeholder or default
  address. Point one at yours:

  ```bash
  omaweb address add openmediavault nas.lan                # that host, any port
  omaweb address add syncthing http://192.168.1.5:8384/    # just that address
  omaweb address list                                      # remove works the same
  ```

Every style is on from the start, including sites behind a login, like
Gmail and ChatGPT.

![The same four pages on Tokyo Night](preview-tokyo-night.png)

![The same four pages on Catppuccin Latte](preview-latte.png)

## Every other site: the reader

Sites no Catppuccin style covers get Dark Reader's engine, run by OmaWeb
itself in your theme's colors. Nothing to install or import: theme switches
repaint these tabs too. OmaWeb keeps Dark Reader's engine and its list of
per-site fixes up to date on the same weekly schedule as the styles.

OmaWeb also adds the Catppuccin way of placing colors on top: links and other
blues land on your accent, a site's reds, greens and yellows on your theme's
own, and tinted panels keep Dark Reader's darkness in your theme's hues. Grays
land on your theme's own steps: text on its text and subtext shades, panels on
its base, mantle and surfaces, borders on its surfaces. Filled buttons (Log In,
Sign up) stay filled: your accent, or your theme's color for their hue, with
dark text on it. QR codes stay black on white, so your phone can read them.

A Catppuccin style gets checked once its page loads: if most of the page
is still off your theme (a logged-out front page the style wasn't written
for, say), that page goes to the reader instead of staying white.

## A few sites: the remap

Many sites keep their palette in CSS variables. On the sites a fix picks,
OmaWeb reads those variables as the page loads and points each one at your
theme, the way Catppuccin places colors: grays by where they sit between
the page and its text, colors by hue, pale tints as tints of your
background. Across the 650 or so sites OmaWeb's test runs check (popular
sites, Linux distros and the ones I use) Dark Reader did as well or better
on nearly every page, so the remap only runs where it measured better. If
a remapped page doesn't land on your theme, OmaWeb backs the remap out and
the reader takes the page. `omaweb engine remap on` tries the remap first
on every site that keeps color variables; `off` never uses it.

Each page gets one engine, never two: a Catppuccin style if one covers it,
the remap on the sites a fix picks, the reader otherwise.

**Choosing per site:**

| You want | Run this |
|----------|----------|
| The reader to paint a site a Catppuccin style covers | `omaweb darkreader take <site>` |
| The Catppuccin style back | `omaweb darkreader restore <site>` |
| Neither to touch a site | `omaweb darkreader unthemed <site>` |
| Start over: every style on, no exceptions | `omaweb reset` |

`omaweb darkreader list` shows the sites you left unthemed. Open tabs follow
within a second or two.

### The engines

`omaweb engine` shows them all. Each has its own switch:

```bash
omaweb engine styles off    # no Catppuccin styles; the remap and reader paint every site
omaweb engine remap on      # try the remap first on every site with color variables
omaweb engine reader off    # styles and remap only; other sites stay as they are
omaweb engine reader auto   # the default (see below), and the same for remap
omaweb engine modes site    # a site set to the other mode (YouTube on light, say)
                            # gets a twin of the theme made in that mode
omaweb engine modes theme   # the default: every site follows the theme
```

**Already use Dark Reader or Stylus?** On `auto`, the remap and the reader stay off while
the Dark Reader extension is installed in your browser, so the two never
paint the same page, and come on by themselves if you remove it. Dark
Reader keeps its own colors; remove it to get your theme's. If Stylus has
Catppuccin styles of its own, turn one side off: `omaweb engine styles off`,
or the styles in Stylus. `omaweb doctor` points it out.

### Fixes for broken sites

Sometimes a site's redesign slips past the Catppuccin style, or Dark
Reader's engine guesses a part wrong. OmaWeb fills gaps like that with small
fixes from [omaweb-fixes](https://github.com/AlxWolfenstein97/omaweb-fixes),
its own repository. A fix names theme roles (background, text, accent)
instead of colors, so it works in every theme. Sites that keep renaming
their colors get a fix rebuilt every day from their live stylesheet, so the
next reshuffle is followed within a day.

New fixes arrive with the weekly refresh, or right away with
`omaweb engine fetch`. `omaweb engine fixes off` turns them off.

### Ports from other plugins

Some sites deserve a whole Catppuccin port, not the reader: a busy app like
Discord, which [OmaChat](https://github.com/AlxWolfenstein97/omachat) builds
from Catppuccin's Discord port. A plugin that builds such a port in your theme's colors drops it in
`~/.local/share/omaweb/ports/`, and OmaWeb serves it like any Catppuccin style,
repainting open tabs when the plugin rebuilds it. A port is built for its app,
so the check that hands a missed page to the reader leaves it alone (an app's
loading screen would fail that check). `omaweb disable
port:<name>` turns one off. OmaWeb never writes that folder: the plugin that
made a port removes it.

## Turn it off or remove it

| You want to | Do this |
|-------------|---------|
| Stop painting, keep it installed | `omaweb pause` (`omaweb resume` undoes it) |
| Remove OmaWeb completely | `~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaweb/uninstall.sh --yes` |

Removing it asks for your password to take the extension back out of your
browser; a running browser drops it within seconds. Dark Reader is never
touched.

## Good to know

- **Updating:** `omarchy update` doesn't update plugins; `omarchy plugin
  update` does. So none slips by, the end of `omarchy update` tells you
  (in the terminal and as a notification) when OmaWeb or my other plugins
  have a newer version. It only looks, from a post-update hook at
  `~/.config/omarchy/hooks/post-update.d/io.github.alxwolfenstein97.omaweb-update-notice`.
  `install.sh` asks first (`--yes` counts as yes); the quiet start-up never
  turns it on by itself, and it leaves alone any hook of that name it didn't
  write.
  On its own, once a week after `omarchy update`, OmaWeb refreshes
  Catppuccin's site styles, Dark Reader's engine and its fixes, and its own
  site fixes; OmaWeb's code is what `omarchy plugin update` brings.
  After updating there's nothing to run: the next theme switch uses the new
  version, and the rest follows at your next login, where a notification
  tells you if the browser extension needs your password.
- **The browser says OmaWeb is "installed by your organization"** and won't
  let you switch it off on the extensions page. That's how Omarchy installs
  its own Chrome extensions too: it's the only way to add an extension that
  isn't from the store. Use `omaweb pause` or the uninstaller instead.
- **Firefox and Zen aren't supported.** Omarchy colors the window of every
  Chromium browser to match your theme, and OmaWeb colors the pages inside;
  it's both or neither. Zen draws its window in its own colors and ignores
  the colors an extension sets, and Firefox runs only extensions Mozilla has
  signed.
- **A browser you install later** gets OmaWeb at your next login: a
  notification asks you to set it up, and its **Set it up** button opens a
  terminal that asks for your password. `omaweb browser install` does the
  same. OmaWeb never asks `sudo` for anything in the background.
- **Brave Origin asks once** whether you'd like to buy it or carry on for
  free on Linux. Pages are styled after that choice.
- **WhatsApp Web gets its Catppuccin style** next to Omarchy's WhatsApp
  Slim: Slim sets the narrow layout and WhatsApp's own dark or light mode,
  the style only colors (checked logged in, chat list and an open chat).
- **"Process crashed: chrome" right after a theme switch** isn't OmaWeb, and
  your browser and tabs are fine. On every switch Omarchy starts a second,
  short-lived browser to tell the running one its new window color, and now
  and then a helper of that second one dies while closing. It happens without
  OmaWeb too; Omarchy has it as
  [issue 17207](https://github.com/omacom/omarchy/issues/17207). The report
  is about this one if the crashed command line says `--type=zygote`.
- **Theme switches work offline.** The styles are downloaded once and checked
  for updates at most once a week, after `omarchy update`.
- **Theme switches are quick.** A switch compiles nothing: which sites each
  style covers is the same for every palette, so the new theme's index is
  written at once (about 0.4 s for a theme never used, 0.1 s for one used
  before; it was six seconds on every core). The native host compiles a
  style the first time a page asks for it (a fifth of a second for the
  first, then a fiftieth each) and keeps it. Open tabs repaint the ones in
  view first, then the rest one at a time; sleeping tabs wait until opened.
  A full build (`omaweb apply`, the first after a new Catppuccin bundle)
  compiles everything in a few long-lived compilers, with icon filter colors
  and the safety scan remembered between builds.
- **Some sites can't be recolored by the reader.** A site whose
  stylesheets sit on another address behind a bot check (Cloudflare) answers
  the reader's request for them with a refusal, so the reader never reads
  them. A dark site like that stays in its own dark look on a light theme.
- **A Google Docs page you have open keeps its old colors after a theme
  switch** until Docs draws it again; reload it to recolor the whole page.
  The rest of the site switches right away.
- **A style broken by a site's redesign** gets fixed upstream by Catppuccin.
  Turn it off with `omaweb disable <style>` until then; the reader takes
  that site over.
- **Sites with their own dark mode** get a light touch from the reader:
  Dark Reader's extension can leave those alone, but its engine can't tell.
  `omaweb darkreader unthemed <site>` leaves one as the site made it.
- **Sites with their own theme switch** (Light, Dark, or follow the
  device): set them to follow the device or system. They then match your
  desktop's light or dark, and OmaWeb paints that in your colors. Forced
  the other way, a site can't always be won back: a page forced dark
  under a light theme counts as the site's own design and stays dark.
  Checked on both sides: YouTube (Appearance, in the account menu) looks
  right whatever it's set to, as its Catppuccin style covers both modes;
  Google Search (Search settings, Other settings, Dark theme: device
  default) left dark blocks on light themes when set to On; GitHub
  (Settings, Appearance, Sync with system), ChatGPT (Settings,
  Appearance, System), Wikipedia (Appearance, Automatic), Modrinth
  (Settings, Sync with system) and regex101 (Settings, Site theme,
  System) all follow the desktop that way. omarchy.org is left to its own
  theme picker (press T).
- **Updates reach open browsers by themselves.** The native host notices
  when OmaWeb's code changes, steps aside, and the extension starts the new
  one within a few seconds.
- **If pages stay plain after installing,** restart the browser and run
  `omaweb doctor`: it checks every piece and says what's missing.

## Siblings

Same idea for other parts of the desktop, one plugin each:
[Chroma](https://github.com/AlxWolfenstein97/chroma) (GTK apps, matched to
Qt), [OmaBoot](https://github.com/AlxWolfenstein97/omaboot) (the Limine boot
menu), [OmaVT](https://github.com/AlxWolfenstein97/omavt) (the text console),
[OmaOBS](https://github.com/AlxWolfenstein97/omaobs) (OBS Studio),
[OmaOffice](https://github.com/AlxWolfenstein97/omaoffice) (LibreOffice),
[OmaHud](https://github.com/AlxWolfenstein97/omahud) (MangoHud),
[OmaCursor](https://github.com/AlxWolfenstein97/omacursor) (the mouse
pointer), [OmaSteam](https://github.com/AlxWolfenstein97/omasteam) (Steam) and
[OmaChat](https://github.com/AlxWolfenstein97/omachat) (Discord).
[OmaMenu](https://github.com/AlxWolfenstein97/omamenu) makes long names in the
Omarchy menu scroll. None of them needs another. [Chroma's
README](https://github.com/AlxWolfenstein97/chroma#why-these-plugins-exist-no-reason-left-for-gray)
tells the longer story.

<details>
<summary><strong>How it works</strong> (for marketplace review and the curious)</summary>

### Six pieces

In plain words: the **compiler** turns Catppuccin's styles into your
theme's colors; the **host** carries them from your files to the browser;
the **extension** paints each page with them; the **reader** (Dark Reader's
engine, with OmaWeb's patches) paints the sites no style covers, Google
Docs' canvas included; the **fixes** are small patches it downloads for
sites that need a nudge; and the **remap** points a site's own color
settings at your theme. The details:

1. **The compiler.** `omaweb apply` downloads Catppuccin's `import.json`
   bundle of [userstyles](https://github.com/catppuccin/userstyles) once
   (into `~/.cache/omarchy/omaweb/bundle/`), compiles every style with
   `lessc` against the theme's colors and the icon filters made from them
   (see Colors below), and writes the CSS plus an `index.json` (which style
   matches which addresses) to `~/.local/share/omaweb/`. The theme-set hook
   runs this on every switch.
2. **A native messaging host,** `bin/omaweb-host`, a short Python script the
   browser starts when the extension asks. It sends the index, serves the CSS
   files named in it and nothing else, and tells the extension when a
   rebuild rewrites the index.
3. **The extension,** `extension/` in this repository (one script,
   JavaScript). It matches each page against the index the way Stylus does,
   and adds the CSS after the page's own stylesheets, as Stylus does, so the
   style wins ties. When the host reports a new index, it swaps the CSS in
   every open tab: that's the live repaint.
4. **The reader,** Dark Reader's dynamic engine, pinned to the release
   OmaWeb's patches were checked against. `omaweb engine fetch` downloads
   that release of the `darkreader` package from npm into
   `~/.local/share/omaweb/reader/`, keeps it only if its sha512 matches the
   one OmaWeb ships, and (with the weekly refresh) takes Dark Reader's
   `dynamic-theme-fixes.config` from its GitHub repository, as Dark Reader's
   own extension does. The engine is packed into the extension next to its
   license. On a page no style covers, the extension runs it with the
   theme's colors and the site's fix, which the host picks the way Dark
   Reader does. A new engine version goes out as a new extension build
   (1.2.0.1, 1.2.0.2, ...), so the browser updates it on its own. On a
   single-page app's in-app navigation (opening a mail in Outlook), a page
   already painted with the same theme and fix is left as it is:
   restarting the reader would rebuild all its stylesheets and show the
   site's own colors for a second or two.
   Likewise a style that claimed a page but painted nothing on it isn't
   tried again on that page's in-app navigations; a new page load
   checks afresh. A site that asks Dark Reader to stay away
   (`<meta name="darkreader-lock">`, as Spamhaus does) gets neither the
   reader nor the band and picture touches OmaWeb lays over it.
   On a dark theme, a big strongly colored band the reader only darkened (a
   brand-blue hero) gets the theme's tint for that hue, as Catppuccin's
   styles tint large surfaces; one drawn as a gradient does too,
   and a pale fade the reader left light (a white veil over a headline)
   fades into the theme's base instead. Below a short page, the window
   is filled in the body's color, as browsers do when a page leaves
   `<html>` uncolored, rather than the reader's base: a site in its own
   dark mode (GitLab's 404) doesn't end in a seam halfway down.
   A page that was dark to begin with (a gaming forum, black with light
   gray text) has its grays mirrored on a light theme: its black goes to
   the theme's base, its white text to text, and the grays between to the
   theme's steps between them, so a light button holding dark text turns
   dark holding light. Dark Reader's own light mode keeps every
   color's lightness order, which left such a page dark, or its panels light
   under text left pale. The page's own background is read with the
   reader's stylesheets off for that moment, so nothing flickers.
   On a light theme, words on a dark backdrop the reader left dark (a
   forced-dark hero, a dark photo or video poster behind a headline) get the
   theme's base, as Catppuccin puts text on its accents, where they'd
   otherwise be dark on dark. Pictures are measured to tell,
   and a gradient running down the box is read where the words are; a
   mostly see-through picture (a dotted overlay) is looked through to what's
   under it. A page fetches its own site's pictures itself, as it loaded
   them, since a site behind a bot check refuses the extension's request.
   Words changed this way get their color back if their backdrop later turns
   light, looked at again once the page has settled; a faint
   gradient over a box's own color reads as that color.

   **The accent patch.** Dark Reader only takes a background and a text
   color. While packing, OmaWeb wraps Dark Reader's three color functions
   (text, background, border): a colored text becomes the theme's color for
   its hue (blues and purples the accent, as Catppuccin's styles put links),
   and a colored background or border keeps Dark Reader's lightness with the
   theme's hue. A weekly GitHub job tries every patch on the newest Dark
   Reader (`tests/darkreader_newest.py`): a moved spot shows up there, and
   when everything fits, the pin moves in the next OmaWeb update. If a pin
   ever moves onto a release that renamed those functions, the engine ships
   unpatched and `omaweb doctor` says so.

   A few smaller patches ride with it, each hooked into a line or two of
   Dark Reader and dropped on its own if an update changes them:
   `light-dark()` written with hex colors, a small SVG logo's colors by hue,
   a picture held in a variable, and two for what Dark Reader
   left as written: a gradient clipped to the letters (`background-clip:
   text`) is converted as text, not as a background, and a color written
   beside a variable in a `background` is converted like any other
   background color. A color built from variables in
   `oklch()`, `lab()` and the other modern color functions is filled in and
   converted the way Dark Reader already does `rgb()` and `hsl()` (IPS
   forums build their whole palette that way; on a light theme the page
   stayed dark under bars made light). A rule for a button
   (its element named `btn`, `button`, `cta` or `primary`) keeps a real
   color as a fill, with the theme's base for its text, through variables
   too, also when the text and the fill come from two rules on the same
   button or the fill is a `background: var()` shorthand; and
   bare HSL parts (`hsl(var(--x, 0 0% 0%) / 0.12)`, as Discord
   writes its fields) convert as HSL instead of turning into no color.

5. **Fixes,** from
   [omaweb-fixes](https://github.com/AlxWolfenstein97/omaweb-fixes), kept
   apart so a new fix is data, not a new release of this plugin. The weekly
   refresh downloads the repository's `fixes/` folder (a conditional request,
   so a quiet week costs one small reply) into `~/.local/share/omaweb/fixes/`.
   A fix is CSS written against `--omaweb-*` role variables (and
   `--omaweb-<role>-filter` for an icon only a filter can recolor); the host
   serves it after every style with the theme's roles defined in front, and the
   extension adds it on pages a Catppuccin style or the remap paints (the
   remap's fixes ride in its own stylesheet). A fix for reader pages rides
   along with Dark Reader's own fix for that site. A fix that says
   `@remap on` picks its sites for the remap, and `@remap off` keeps the
   remap off them even with the remap `on`. A site a fix picks gets the
   remap even when its page has fewer plain color variables than the remap
   asks for (looking through see-through layers such as a login dim when it
   checks the page took the theme): LuCI, OpenWrt's router pages, builds nearly all of its
   colors with `calc()`, and its fix pins those to roles. `@styles off` keeps the
   Catppuccin styles off its pages, for a page a style claims but wasn't
   written for, so the reader paints it. `@reader on` hands its
   pages to the reader while the reader is on, for a site whose style paints
   only part of it (Gmail's leaves an opened mail white); with the reader off,
   the style stays. `@reader off` keeps the reader and the remap off its
   pages, as a site you keep unthemed does: for a site that ships its own
   themes and draws them as meant (omarchy.org's picker has every Omarchy
   theme). `@canvas on` recolors what a page draws on 2D canvases as
   it draws it (Google Docs' pages): the canvas's paper on base, whether the
   page draws it light or dark, grays from there to text, colors to
   their role. What's already drawn keeps its colors until the page draws it
   again: after a theme switch, reload the page to recolor all of it.

6. **The remap,** in the extension. On a page no style covers whose site a
   fix picks (`@remap on`), or on every such page with the remap `on`, once the
   page's HTML is in, it reads the root's computed custom properties, keeps
   the ones that are colors (any CSS color, read through a canvas), finds
   whether the page is light or dark from the backgrounds under a grid of
   points, and maps each color the way `omaweb-fixes`' generator does:
   grays onto the Catppuccin ramp by position between page and text, colors
   by hue, near-page colors as `color-mix` tints, transparency kept. The
   result is one constructed stylesheet of `--name: var(--omaweb-role)`
   declarations on the root, with the theme's roles (from the host) in front;
   it reads and sets colors and nothing else. It runs again
   when the page finishes loading and on every theme switch, and looks once
   more 1.5 seconds after load: if most of the background under the grid
   isn't a theme color by then, it takes itself back out. Fewer than 15
   color variables, or a remap that didn't take, and the page goes to the
   reader. The worker remembers which sites have
   variables, so a second visit skips the reader without waiting.

The extension is packed and signed on your machine with a key that never
leaves it (`~/.local/share/omaweb/webext/system-key.pem`, mode 0600), so its id is
per-machine. The policy is machine-wide, so what it points at is too: the
packed extension and its `updates.xml` are copied root-owned into
`/usr/local/share/omaweb` with `sudo`, and nothing in your home can change
what the browsers load. The browser installs the extension on its next
start. Only an OmaWeb update makes a new build (Dark Reader is pinned); it
waits until `omaweb browser install` copies it over, and a notification
offers a terminal for that. The browser takes it on its next start.

Browsers update an extension from the address inside the installed copy, and
before 1.7.58 that address was in your home. So 1.7.59 has a new key and id:
when `omaweb browser install` writes the policy, browsers remove the old
extension from every profile and install the new one from the system copy.

### What it writes

- **The system copy, with `sudo` from a terminal:** `OmaWeb.crx` and
  `updates.xml` in `/usr/local/share/omaweb`, root-owned.
- **One policy file per browser, with `sudo` from a terminal:** `omaweb.json`
  holding a single `ExtensionInstallForcelist` entry, in
  `/etc/opt/chrome/policies/managed`, `/etc/chromium/policies/managed`,
  `/etc/brave/policies/managed` (Brave and Brave Origin) or
  `/etc/opt/edge/policies/managed`, pointing at the system copy. Omarchy's
  own `omarchy-extensions.json` isn't touched. Nothing else goes into `/etc`.
  `install.sh --no-policy` skips this; then load
  `~/.local/share/omaweb/webext/OmaWeb` by hand (Developer mode, Load
  unpacked).
- **A native host registration** in each browser's config folder.
- **Two hooks:** `~/.config/omarchy/hooks/theme-set.d/omaweb` runs
  `omaweb sync` (rebuild, and repack the extension if OmaWeb changed) on every theme
  switch, and `~/.config/omarchy/hooks/post-update.d/omaweb` runs
  `omaweb refresh --if-older 7` after `omarchy update`, then builds the
  current theme in full if it isn't built yet (so later switches compile
  nothing). The download is
  conditional (`If-None-Match` / `If-Modified-Since`), so an unchanged bundle
  costs one small request.
- **`lessc`** under `~/.local/share/omaweb/less`, installed with npm (npm
  itself via `omarchy-pkg-add` if missing: Omarchy ships Node without it).
- **`~/.config/omaweb/config.json`:** your choices (see below).
- **A link** to `omaweb` in `~/.local/bin`.
- **Dark Reader's engine and fixes** in `~/.local/share/omaweb/reader/`.

### Your settings

```json
{
  "version": 1,
  "theme": "auto",
  "overrides": { "twitter": false },
  "engines": { "styles": true, "reader": "auto", "fixes": true, "remap": "auto",
               "modes": "theme", "paused": false },
  "darkreader": { "unthemed": [] }
}
```

- `theme`: `auto` follows the desktop; a theme name pins the web to it.
- `overrides`: per-style on or off. Missing styles are on.
- `engines`: the switches `omaweb engine` sets; `fixes` is OmaWeb's own
  per-site fixes. `reader` and `remap` are `true`, `false` or `auto` (on
  unless the Dark Reader extension is installed in a browser profile; for
  `remap`, `auto` means only on the sites a fix picks with `@remap on`).
  `modes` is `theme` or `site` (see `omaweb engine modes`), and `paused` is
  what `omaweb pause` and `omaweb resume` set: while true, nothing paints.
- `darkreader.unthemed`: sites both engines stay off.

`omaweb state export` writes these choices to one JSON file and
`omaweb state import FILE [--replace]` merges them on another machine. It
holds no credentials, but it does name sites you care about.

### Colors

`tests/catppuccin_parity.py` feeds Omarchy's Catppuccin and Catppuccin Latte
themes through the palette mapping and compares all 26 slots with the
official [catppuccin/palette](https://github.com/catppuccin/palette). They
must come out exact, except where Omarchy's theme file names its own color
(peach is its orange; Latte's mantle and crust are its darker backgrounds),
so websites match the rest of your desktop. A theme whose colors are a
Catppuccin flavor gets that flavor's exact shades for the ones Omarchy's file
has no key for (rosewater, sky, lavender and the rest); any other theme gets
blends of its own colors. Light themes use Catppuccin's surface ladder, as
OmaOBS does: selection, a step, then muted. Mauve is the theme accent on
purpose, so your accent shows wherever a Catppuccin style uses its own.

Some icons are pictures, which a style can only recolor with a CSS filter.
Catppuccin's library carries one filter per color, for its own four flavors
only, which would leave such icons in Catppuccin's tints under every theme.
`lib/omaweb/filters.py` makes the same kind of filter for each of the
theme's colors: a role that still has Catppuccin's stock color keeps
Catppuccin's filter, value for value, and any other color is solved (the
usual search over the filter's six numbers, seeded by the color, so a theme
always builds the same CSS; about a second for a new theme, then cached with
the build). `check.sh` holds the color math against Catppuccin's own filters
and checks that every filter paints the color it was made for.

### Security

- **No server, no port, no certificate.** CSS travels over the browser's
  native messaging pipe.
- **The host answers only OmaWeb.** Its registration allows exactly one
  extension, and it serves only CSS files named in the current index, inside
  the build folder.
- **Nobody else can publish an update** to your OmaWeb extension: the
  signing key stays on this machine.
- **Small permissions:** `nativeMessaging`, `scripting` and `webNavigation`,
  plus host access to add CSS, the remap and the reader. No storage, no remote code
  loading: the reader is the engine packed into the extension on this
  machine.
- **The reader's one network path.** Dark Reader reads cross-site
  stylesheets and images to recolor them, which a page itself may not
  fetch. The page's copy of the engine asks OmaWeb's background worker,
  which fetches only `http`, `https` and `data` addresses, without cookies,
  and hands back the bytes. Only OmaWeb's own scripts can ask it; pages
  can't.
  Every download for recoloring, the site's own files included, is counted
  as it arrives and cancelled past 5 MiB or after 15 seconds, with nothing
  of it kept, and only a few run at once: six for a tab, 18 for all tabs
  together in the worker, and six in each page.
- **The engine is checked.** The npm download must match npm's published
  sha512 integrity value, or it's thrown away and the last good copy stays.
- **Fixes can only recolor.** OmaWeb checks every fix before it keeps it and
  again before it uses it, the same checks the fixes repository runs on every
  push: no `url()`, `image-set()`, `@import` or `@font-face` (nothing that
  loads a file or reveals which pages you visit), nothing that runs code
  (`expression()`, `behavior`, `-moz-binding`, `javascript:`), no backslash
  escapes that could hide either, at most 256 KiB. A fix that fails is
  refused and `omaweb doctor` names it.
- **The bundle is data, not code.** The palette library is inlined instead of
  imported, and OmaWeb rejects `@plugin`, inline JavaScript, file-reading
  functions (`data-uri()`, `image-size()`) and any import that isn't plain
  CSS, checked on the raw text so a comment can't hide one. A tampered bundle
  can change CSS; it can't run code or read local files.

### Setup, consent and removal

`omarchy plugin add` only copies the code. The hooks change your Omarchy
config, so `install.sh` asks first; `--yes` answers yes, and
`--no-theme-hook` leaves both hooks out. `omaweb browser status` shows, per
browser, whether the policy is current, the host is registered and the
extension installed, and whether the system copy is current. The policy
covers every profile of a browser.

`uninstall.sh` removes the policy files and the system copy (`sudo`), host registrations, both
hooks, the packed extension and key, the built styles, Dark Reader's engine
and the `omaweb` link,
and keeps your config. `--yes` also removes `~/.config/omaweb` and the plugin.

`omarchy plugin disable` stops the shell service only: the theme hook keeps
the styles current until you uninstall.

### Command line

```
omaweb                              # the current state
omaweb status | doctor [--json]
omaweb apply [--force] [--no-fetch] [--quiet] [--jobs N] [--timeout S]
omaweb sync
omaweb fetch [--force] [--json] [--quiet]
omaweb refresh [--if-older DAYS] [--quiet]
omaweb scan [--offline] [--json] [--quiet]   # what changed upstream
omaweb list [--enabled|--disabled] [--json]
omaweb enable | disable <style>... | --all
omaweb pause | resume
omaweb match <url> [--all]
omaweb reset [--dry-run] [--yes] [--json]
omaweb theme show | list | use <name> | auto
omaweb engine [show] [--json] | styles on|off | remap on|off|auto | reader on|off|auto | fixes on|off | modes theme|site | fetch
omaweb address add <style> <address> | remove <style> <address> | list
omaweb state export [FILE] | import FILE [--replace]
omaweb darkreader take | restore | unthemed <site> [--remove] | list
omaweb browser detect | status [--json] | install [--no-policy] [--quiet] | remove [--keep-files]
bash ~/.config/omarchy/plugins/io.github.alxwolfenstein97.omaweb/check.sh
```

`omaweb scan` compares the cached bundle with Catppuccin's current one and
lists what was updated, added, removed or changed, marking styles you use. It
writes `scan.json` and `scan.md` to `~/.local/state/omarchy/omaweb/`, and
never changes a style on its own.

`check.sh` builds into a temporary folder and never writes a real policy: it
covers the compiler, the icon filters, the LESS guard, the host protocol (index, chunked CSS,
refused paths, live push), the extension pieces (key, id, policy, host
registration), that no Dark Reader settings file is written, the reader (fixes parsing and
picking, Dark Reader's site patterns, the engine patches, engine switches,
skipped sites), the remap's switches and skipped sites, the fixes (the security checks, refused fixes, role
variables, styles and reader pages), enable and disable,
the bundle diff, theme pinning and the state file. CI runs it on every push.

### Credits

- [Catppuccin userstyles](https://github.com/catppuccin/userstyles): the
  styles themselves. OmaWeb only recolors them.
- [Stylus](https://github.com/openstyles/stylus): OmaWeb matches addresses
  the way Stylus does, so Catppuccin's sections behave the same.
- [Dark Reader](https://github.com/darkreader/darkreader) (MIT): the engine
  and the per-site fixes for everything else. OmaWeb runs them unchanged
  apart from the accent patch and the few small ones beside it.
- [Omarchy](https://omarchy.org/): the theme pipeline and hooks.
- [catppuccin/userstyles#2341](https://github.com/catppuccin/userstyles/pull/2341)
  works on the same YouTube redesign upstream; OmaWeb's fix covers it until
  that lands.

</details>

## License

MIT, see [LICENSE](LICENSE).
