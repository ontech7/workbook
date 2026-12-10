#!/bin/sh
# Run ON THE PI, once, as the user that owns the notebook repo (only with the user's yes).
# Creates the bare repo the computers push to, and a read-only working copy that the
# MCP server (step 4) reads, kept up to date by a post-receive hook.
set -eu
REPO="${1:-$HOME/workbook.git}"
LIVE="${2:-$HOME/workbook-live}"

if [ ! -d "$REPO" ]; then
  git init -q --bare "$REPO"
  git -C "$REPO" symbolic-ref HEAD refs/heads/main
fi
mkdir -p "$LIVE"
cat > "$REPO/hooks/post-receive" <<HOOK
#!/bin/sh
git --work-tree="$LIVE" --git-dir="$REPO" checkout -q -f main
HOOK
chmod +x "$REPO/hooks/post-receive"
echo "repo: $REPO"
echo "copy the server reads: $LIVE"
