# Install or update workbook on Windows (PowerShell):
#   irm https://raw.githubusercontent.com/ontech7/workbook/main/install.ps1 | iex
# Safe to run again: it installs the latest version and runs `workbook setup`.
# It runs inside your shell (iex): everything lives in one script block, so nothing is left in your
# session, and it stops with `return`, never `exit`, so the window stays open.

& {
    $Source = if ($env:WORKBOOK_SOURCE) { $env:WORKBOOK_SOURCE } else { "git+https://github.com/ontech7/workbook" }
    $OriginalPath = $env:Path
    function Say([string]$Text) { Write-Host "workbook: $Text" }

    if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
        Say "Git for Windows is needed (Claude Code uses its Git Bash): https://git-scm.com/download/win, then run this again."
        return
    }

    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        Say "installing uv, the Python tool installer (https://docs.astral.sh/uv/)"
        powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
        $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
        if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
            Say "uv is installed but not on PATH yet: open a new terminal and run this again."
            return
        }
    }

    $Receipt = Join-Path (uv tool dir) "workbook\uv-receipt.toml"
    if ((Test-Path $Receipt) -and (Select-String -Path $Receipt -Pattern "editable" -Quiet)) {
        Say "workbook is installed from a development checkout: there, run git pull, then workbook setup."
        return
    }

    Say "installing workbook"
    uv tool install --quiet --python 3.13 --reinstall --force $Source
    if ($LASTEXITCODE -ne 0) {
        Say "the install failed (see above)."
        return
    }

    $BinDir = (uv tool dir --bin)
    $Workbook = Join-Path $BinDir "workbook.exe"
    & $Workbook setup
    if ($LASTEXITCODE -ne 0) {
        Say "workbook is installed, but setup did not finish (see above): run workbook setup again."
        return
    }

    $OnPath = ($OriginalPath -split ";") | Where-Object { $_.TrimEnd("\") -eq $BinDir.TrimEnd("\") }
    if (-not $OnPath) {
        Say "$BinDir is not on your PATH: run uv tool update-shell, then open a new terminal."
    }
    Say "installed $(& $Workbook --version). Update it later with: workbook update"
}
