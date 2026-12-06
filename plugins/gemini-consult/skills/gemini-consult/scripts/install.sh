#!/bin/sh
# Install `gconsult` once: copy the launcher (scripts/gconsult_launcher.py) to ~/.local/bin/gconsult. The launcher runs
# the newest installed copy of the plugin each time, so plugin updates need no reinstall. Replaces an older symlink.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin="${HOME}/.local/bin"
mkdir -p "$bin"
rm -f "$bin/gconsult"
sed "s|@FALLBACK@|$here|" "$here/gconsult_launcher.py" > "$bin/gconsult"
chmod +x "$bin/gconsult"
echo "installed: $bin/gconsult (runs: $("$bin/gconsult" --which))"
case ":$PATH:" in
  *":$bin:"*) ;;
  *) echo "warning: $bin is not on PATH; add it to your shell profile" >&2 ;;
esac
