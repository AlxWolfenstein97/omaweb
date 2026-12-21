#!/bin/bash
#
# OmaWeb installer. Safe to re-run: rewrites what it owns, leaves the rest alone.
#
# OmaWeb compiles the Catppuccin userstyles bundle for the active Omarchy theme.
# Its own small browser extension paints pages with that CSS, which it gets
# from a native messaging host (bin/omaweb-host) on this machine. Like
# Omarchy's own extensions, it is force-installed through each Chromium-family
# browser's policy directory, which is the one step that needs sudo.
#
# install.sh installs:
#
#   - the LESS compiler (npm, user prefix, no root)
#   - the OmaWeb extension: packed here, host registered, policy written (sudo)
#   - the theme-set hook (rebuild on every theme switch) and the post-update
#     hook (look for a newer Catppuccin bundle at most once a week)
#
# Flags:
#   --quiet             shell service: keep what is armed; no prompts, no packages,
#                       never sudo (a browser missing the policy gets a notification)
#   --yes, -y           non-interactive: arm the hooks and install everything
#   --no-theme-hook     remove the hooks
#   --no-policy         skip the root policy write (load the extension by hand)
#
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Update notice: asked in a terminal; --yes counts as yes; the quiet start-up
# only restores an earlier yes.
case " $* " in
  *" --quiet "*) "$here/bin/oma-update-notice" --restore io.github.alxwolfenstein97.omaweb >/dev/null 2>&1 || true ;;
  *" --yes "*|*" -y "*) "$here/bin/oma-update-notice" --arm io.github.alxwolfenstein97.omaweb || true ;;
  *) "$here/bin/oma-update-notice" --offer io.github.alxwolfenstein97.omaweb || true ;;
esac
plugin_id="io.github.alxwolfenstein97.omaweb"
quiet=0
assume_yes=0
with_hooks=0
no_hooks=0
no_pkgs=0
no_policy=0
for arg in "$@"; do
  case $arg in
    --quiet) quiet=1; no_pkgs=1 ;;
    --yes|-y) assume_yes=1; with_hooks=1 ;;
    --no-theme-hook) no_hooks=1 ;;
    --no-policy) no_policy=1 ;;
  esac
done

note() { (( quiet )) || printf 'omaweb: %s\n' "$1"; }
warn() { printf 'omaweb: %s\n' "$1" >&2; }
omaweb() { python3 "$here/bin/omaweb" "$@"; }

config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
state="$state_home/omarchy/omaweb"
hooks_root="$config_home/omarchy/hooks"
index="$data_home/omaweb/index.json"

mkdir -p "$state" "$hooks_root/theme-set.d" "$hooks_root/post-update.d"
rm -f "$state/uninstalled" 2>/dev/null || true
# Before 1.7.33 OmaWeb wrote Dark Reader extension settings here; nothing
# reads them now.
rm -f "$data_home/omaweb/darkreader.json" 2>/dev/null || true
chmod 755 "$here/bin/omaweb" "$here/bin/omaweb-host" \
  "$here/omarchy/theme-set-hook" "$here/omarchy/post-update-hook" 2>/dev/null || true

# --------------------------------------------------------------- LESS compiler
have_lessc() {
  python3 -c "import sys; sys.path.insert(0, '$here/lib'); from omaweb import util; raise SystemExit(0 if util.lessc_path() else 1)" 2>/dev/null
}

install_lessc() {
  have_lessc && return 0
  (( no_pkgs )) && return 1
  if ! command -v npm >/dev/null 2>&1; then
    # Omarchy 4.6 ships nodejs without npm; npm is its own Arch package.
    note "installing npm (needed once for the LESS compiler)"
    if ! command -v omarchy-pkg-add >/dev/null 2>&1 || ! omarchy-pkg-add npm >/dev/null 2>&1; then
      warn "npm missing — install it (sudo pacman -S npm), then re-run"
      return 1
    fi
  fi
  note "installing the LESS compiler (npm, user prefix)"
  npm install --silent --no-audit --no-fund \
    --cache "$data_home/omaweb/.npm" \
    --prefix "$data_home/omaweb/less" less@4 >/dev/null 2>&1 \
    || { warn "npm install of less failed"; return 1; }
  have_lessc
}

# --------------------------------------------------------------- hooks
arm_hooks=0
[[ -f $hooks_root/theme-set.d/omaweb || -f $state/armed-theme-hook ]] && arm_hooks=1
(( with_hooks )) && arm_hooks=1
(( no_hooks )) && arm_hooks=0

if (( ! quiet && ! assume_yes && ! no_hooks && ! with_hooks && ! arm_hooks )) && [[ -t 0 ]]; then
  printf '%s' "omaweb: follow theme switches and refresh the bundle weekly? [Y/n] "
  read -r _ans || _ans=
  case ${_ans:-Y} in
    [nN]|[nN][oO]) arm_hooks=0 ;;
    *) arm_hooks=1 ;;
  esac
fi

if (( arm_hooks )); then
  install -m 755 "$here/omarchy/theme-set-hook" "$hooks_root/theme-set.d/omaweb"
  install -m 755 "$here/omarchy/post-update-hook" "$hooks_root/post-update.d/omaweb"
  touch "$state/armed-theme-hook"
  note "hooks: theme-set (rebuild) and post-update (weekly bundle check)"
else
  rm -f "$hooks_root/theme-set.d/omaweb" "$hooks_root/post-update.d/omaweb" "$state/armed-theme-hook"
  note "hooks not armed — run install.sh again and say yes, or with --yes"
fi

# --------------------------------------------------------------- build
theme_name() { cat "$state_home/omarchy/current/theme.name" 2>/dev/null || true; }
built_theme() {
  python3 -c "import json,sys; print(json.load(open(sys.argv[1])).get('theme') or '')" \
    "$state/state.json" 2>/dev/null || true
}
index_current() {
  python3 -c "import json,sys; d=json.load(open(sys.argv[1])); raise SystemExit(0 if d.get('cssRoot') else 1)" \
    "$index" 2>/dev/null
}

if ! index_current || [[ "$(built_theme)" != "$(theme_name)" ]]; then
  if (( quiet )); then
    # A first run may need the bundle; a later one must not block a shell
    # start on the network.
    if [[ -f $index ]]; then
      omaweb apply --quiet --no-fetch >/dev/null 2>&1 || warn "apply failed — see: omaweb doctor"
    else
      omaweb apply --quiet >/dev/null 2>&1 || warn "first apply failed — run: omaweb apply"
    fi
  else
    install_lessc || warn "continuing without lessc; run: omaweb doctor"
    omaweb apply || warn "apply failed — run: omaweb doctor"
  fi
elif (( ! quiet )); then
  note "build is current for $(theme_name)"
fi

# --------------------------------------------------------------- reader engine
# Dark Reader's engine for pages no style covers; packed into the extension.
if (( ! quiet )); then
  omaweb engine fetch --quiet || warn "Dark Reader's engine not fetched — run: omaweb engine fetch"
fi

# --------------------------------------------------------------- extension
policy_remind() {
  local stamp="${XDG_RUNTIME_DIR:-/tmp}/omarchy-omaweb/policy-reminded"
  if [[ -e $stamp ]] || ! command -v omarchy-notification-send >/dev/null 2>&1; then
    return 0
  fi
  omarchy-notification-wait >/dev/null 2>&1 || true
  if omarchy-notification-send --app-name OmaWeb -u normal --sticky --transient -g "󰖟" \
    "OmaWeb's browser extension needs your password" \
    "An OmaWeb update or a browser installed since: the extension and its policy go in root-owned, with sudo." \
    --action "Set it up" omarchy-launch-floating-terminal-with-presentation \
    --with omaweb browser install >/dev/null 2>&1; then
    { mkdir -p "${stamp%/*}" && : >"$stamp"; } 2>/dev/null || true
  fi
  return 0
}

install_args=(--quiet)
(( no_policy )) && install_args+=(--no-policy)
if (( quiet )); then
  # The shell's start-up run never asks sudo for anything. A browser
  # installed since (Omarchy's Install > Browser) has no policy yet, and an
  # OmaWeb update's extension build isn't in the root-owned copy yet; say so
  # with a notification, once per login, the way Omarchy announces pending
  # migrations: a click opens a terminal that writes it and asks for the
  # password there.
  omaweb browser install "${install_args[@]}" </dev/null >/dev/null 2>&1 || policy_remind
else
  if (( ! no_policy )); then
    note "installing the OmaWeb extension (browser policy needs sudo once)"
  fi
  omaweb browser install "${install_args[@]}" \
    || warn "extension policy not written — run: omaweb browser install"
fi

# --------------------------------------------------------------- CLI link
bindir="$HOME/.local/bin"
mkdir -p "$bindir"
if [[ -e $bindir/omaweb && ! -L $bindir/omaweb ]]; then
  warn "not replacing existing $bindir/omaweb"
else
  ln -sfn "$here/bin/omaweb" "$bindir/omaweb"
fi

if command -v omarchy >/dev/null 2>&1; then
  omarchy plugin enable "$plugin_id" >/dev/null 2>&1 || true
fi

if (( ! quiet )); then
  note "done"
  echo
  omaweb browser status || true
  echo
  echo "  Restart the browser once so it installs the OmaWeb extension."
  echo "  Sites no style covers get Dark Reader's engine in your theme's colors."
  echo "  Switch either engine: omaweb engine"
  echo "  check: omaweb doctor    status: omaweb status"
fi
exit 0
