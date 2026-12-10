#!/bin/sh
# Install or update workbook on macOS and Linux:
#   curl -LsSf https://raw.githubusercontent.com/ontech7/workbook/main/install.sh | sh
# Safe to run again: it installs the latest version and runs `workbook setup`.
set -eu
ORIGINAL_PATH="$PATH"

SOURCE="${WORKBOOK_SOURCE:-git+https://github.com/ontech7/workbook}"

say() { printf 'workbook: %s\n' "$*"; }

# `git --version`, not `command -v git`: on a Mac without the Command Line Tools /usr/bin/git is only a stub.
if ! git --version >/dev/null 2>&1; then
    say "git is needed: install it (on macOS: xcode-select --install), then run this again."
    exit 1
fi

if ! command -v uv >/dev/null 2>&1; then
    say "installing uv, the Python tool installer (https://docs.astral.sh/uv/)"
    curl -LsSf https://astral.sh/uv/install.sh | sh
    PATH="${XDG_BIN_HOME:-$HOME/.local/bin}:$HOME/.cargo/bin:$PATH"
    export PATH
    if ! command -v uv >/dev/null 2>&1; then
        say "uv is installed but not on PATH yet: open a new terminal and run this again."
        exit 1
    fi
fi

receipt="$(uv tool dir)/workbook/uv-receipt.toml"
if [ -f "$receipt" ] && grep -q 'editable' "$receipt"; then
    say "workbook is installed from a development checkout: there, run git pull, then workbook setup."
    exit 1
fi

say "installing workbook"
uv tool install --quiet --python 3.13 --reinstall --force "$SOURCE"

bin_dir="$(uv tool dir --bin)"
workbook="$bin_dir/workbook"
case ":$ORIGINAL_PATH:" in
    *":$bin_dir:"*) ;;
    *) say "$bin_dir is not on your PATH: run uv tool update-shell, then open a new terminal." ;;
esac

# Under `curl … | sh` stdin is this script: setup's question reads from the terminal instead.
status=0
if (exec </dev/tty) 2>/dev/null; then
    "$workbook" setup </dev/tty || status=$?
else
    "$workbook" setup || status=$?
fi
if [ "$status" -ne 0 ]; then
    say "workbook is installed, but setup did not finish (see above): run workbook setup again."
    exit "$status"
fi
say "installed $("$workbook" --version). Update it later with: workbook update"
