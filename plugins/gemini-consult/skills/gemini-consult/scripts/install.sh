#!/bin/sh
# Install `gconsult`: symlink scripts/gconsult.py to ~/.local/bin/gconsult (the script's imports resolve through the link).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
bin="${HOME}/.local/bin"
chmod +x "$here/gconsult.py"
mkdir -p "$bin"
ln -sf "$here/gconsult.py" "$bin/gconsult"
echo "installed: $bin/gconsult -> $here/gconsult.py"
case ":$PATH:" in
  *":$bin:"*) ;;
  *) echo "warning: $bin is not on PATH; add it to your shell profile" >&2 ;;
esac
