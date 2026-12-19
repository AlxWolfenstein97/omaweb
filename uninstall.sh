#!/bin/bash
# OmaWeb uninstaller: remove the extension's browser policy (sudo) and native
# host registrations, the hooks, and generated data. Browsers drop the
# extension on their next start.
#
# Flags:
#   --yes, -y   also remove config and ask Omarchy to remove the plugin
set -euo pipefail

assume_yes=0
for arg in "$@"; do
  case $arg in --yes|-y) assume_yes=1 ;; esac
done

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
"$here/bin/oma-update-notice" --disarm io.github.alxwolfenstein97.omaweb >/dev/null 2>&1 || true
plugin_id="io.github.alxwolfenstein97.omaweb"

config_home="${XDG_CONFIG_HOME:-$HOME/.config}"
state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
cache_home="${XDG_CACHE_HOME:-$HOME/.cache}"
state="$state_home/omarchy/omaweb"

note() { printf 'omaweb: %s\n' "$1"; }

# Tombstone first so a shell-start Service cannot resurrect anything.
mkdir -p "$state"
touch "$state/uninstalled"

if command -v omarchy >/dev/null 2>&1; then
  omarchy plugin disable "$plugin_id" >/dev/null 2>&1 || true
fi

# Policy (sudo), host registrations, packed extension, and any 1.0 flag.
if [[ -f $here/bin/omaweb ]]; then
  python3 "$here/bin/omaweb" browser remove \
    || note "policy left in place — remove it with: sudo rm /etc/*/policies/managed/omaweb.json /etc/opt/*/policies/managed/omaweb.json"
fi

rm -f "$config_home/omarchy/hooks/theme-set.d/omaweb" "$config_home/omarchy/hooks/post-update.d/omaweb"
rm -f "$state/armed-theme-hook"

# Remove the CLI symlink only when it points at this plugin.
cli_link="$HOME/.local/bin/omaweb"
if [[ -L $cli_link ]] && \
   [[ "$(readlink -f "$cli_link" 2>/dev/null)" == "$(readlink -f "$here/bin/omaweb" 2>/dev/null)" ]]; then
  rm -f "$cli_link"
fi

rm -rf "$data_home/omaweb"
rm -rf "$cache_home/omarchy/omaweb"
find "$state" -mindepth 1 ! -name uninstalled -delete 2>/dev/null || true
touch "$state/uninstalled"

if (( assume_yes )); then
  rm -rf "$config_home/omaweb"
fi

note "extension policy, hooks and generated data removed; restart the browser to drop the extension"

if (( assume_yes )); then
  if command -v omarchy >/dev/null 2>&1; then
    cd "${HOME:-/}" || cd /
    omarchy plugin remove "$plugin_id" --yes \
      || note "plugin remove failed — try: omarchy plugin remove $plugin_id --yes"
  else
    note "omarchy CLI missing — delete by hand: $here"
  fi
else
  note "plugin files remain at $here"
  note "  omarchy plugin remove $plugin_id"
fi

exit 0
