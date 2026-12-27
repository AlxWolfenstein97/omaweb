#!/bin/bash
# An upgrade in a real Chromium: a profile that already runs the extension
# from before 1.7.58 (updating from the home) must end up on the new one, from
# the root-owned copy, with the old one gone. Run only inside a throwaway
# container (CI's, or: podman run --rm -v "$PWD":/src:ro archlinux bash
# /src/tests/extension-upgrade-e2e.sh): it writes /etc and /usr/local.
set -u
if [[ $EUID != 0 ]] || [[ -z ${GITHUB_ACTIONS:-} && ! -e /run/.containerenv && ! -e /.dockerenv ]]; then
  echo "extension-upgrade-e2e: only as root inside a throwaway container" >&2
  exit 2
fi
src=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
old_commit=1935ca3e60b987a443d43a005888174c870ca7ef   # 1.7.57, the last one updating from the home
fail=0
is() { local n=$1; shift; if "$@"; then echo "ok  $n"; else echo "FAIL $n"; fail=1; fi; }
isnt() { local n=$1; shift; if ! "$@"; then echo "ok  $n"; else echo "FAIL $n"; fail=1; fi; }

need=(); for p in chromium git python openssl sudo util-linux; do pacman -Q "$p" >/dev/null 2>&1 || need+=("$p"); done
(( ${#need[@]} )) && { pacman -Sy --noconfirm --needed "${need[@]}" >/dev/null 2>&1 || exit 2; }
id webuser >/dev/null 2>&1 || useradd -m webuser
echo 'webuser ALL=(ALL) NOPASSWD: ALL' >/etc/sudoers.d/webuser
h=/home/webuser; plug=$h/plugin; prof=$h/.config/chromium; ext=$prof/Default/Extensions
git config --global --add safe.directory '*'
rm -rf "$plug"; mkdir "$plug"; git -C "$src" archive "$old_commit" | tar -x -C "$plug" || exit 2
chown -R webuser "$plug"

# As the user, in a terminal (OmaWeb only asks sudo in one).
as_user() { su webuser -c "script -qec $(printf %q "$1") /dev/null" 2>&1 </dev/null | tr -d '\r'; }
# Run the browser until <test> holds, 40 seconds at most.
browse_until() {
  su webuser -c "exec chromium --headless=new --no-sandbox --disable-gpu --disable-dev-shm-usage --user-data-dir=$prof about:blank" >/dev/null 2>&1 &
  local i rc=1
  for ((i = 0; i < 80; i++)); do if eval "$1"; then rc=0; break; fi; sleep 0.5; done
  sleep 2; pkill -TERM -u webuser chromium; wait; return $rc
}
omaweb="python3 $plug/bin/omaweb browser"
ident() { su webuser -c "cd $plug/lib && python3 -c 'from omaweb import webext; print(webext.$1())'"; }

as_user "$omaweb install --browser chromium" >/dev/null || true
grep -q "$h" /etc/chromium/policies/managed/omaweb.json 2>/dev/null || as_user "$omaweb install" >/dev/null
is "before: 1.7.57's policy points into the home" grep -q "file://$h/" /etc/chromium/policies/managed/omaweb.json
old=$(ident extension_id)
is "before: the browser installs the old extension" browse_until "[[ -d $ext/$old ]]"
is "before: it updates from the home" grep -rq "file://$h/" "$ext/$old" --include=manifest.json

rm -rf "$plug"; mkdir "$plug"; (cd "$src" && tar --exclude=.git -c .) | tar -x -C "$plug"; chown -R webuser "$plug"
su webuser -c "$omaweb install --quiet" </dev/null >/dev/null 2>&1
is "quiet start: nothing changes without sudo" grep -q "$old" /etc/chromium/policies/managed/omaweb.json
is "quiet start: the host still answers the old one" grep -q "$old" "$prof/NativeMessagingHosts/io.github.alxwolfenstein97.omaweb.json"
as_user "$omaweb install" >/dev/null
new=$(ident extension_id)
isnt "after: the id is new" [ "$new" = "$old" ]
is "after: the policy names only the new one" [ "$(grep -c "$old" /etc/chromium/policies/managed/omaweb.json)$(grep -c "$new;file:///usr/local/share/omaweb/" /etc/chromium/policies/managed/omaweb.json)" = 01 ]
is "after: the same profile installs the new one and drops the old" browse_until "[[ -d $ext/$new && ! -d $ext/$old ]]"
is "after: it updates from the root-owned copy" grep -rq 'file:///usr/local/share/omaweb/updates.xml' "$ext/$new" --include=manifest.json
isnt "after: no installed extension updates from the home" grep -rq "file://$h/" "$ext" --include=manifest.json
isnt "after: the host no longer answers the old one" grep -q "$old" "$prof/NativeMessagingHosts/io.github.alxwolfenstein97.omaweb.json"
is "after: the old key is gone" [ ! -e "$h/.local/share/omaweb/webext/key.pem" ]
is "after: the system copy is root's" [ "$(stat -c '%U %a' /usr/local/share/omaweb/updates.xml)" = "root 644" ]
(( fail )) && { echo "extension-upgrade-e2e: FAILED"; exit 1; }
echo "extension-upgrade-e2e: all good"
