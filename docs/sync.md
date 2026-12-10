# Sync and the MCP server

Two optional pieces, for when you use workbook on more than one computer or want agents elsewhere (your phone, another machine) to read the notebook.

## Sync across computers

To have the same notes on several computers, the notebook is a git repo that
pushes to a bare repo on a server of yours, reachable over SSH.

```bash
# on the server, once: create the repo and a copy updated on every push
sh deploy/pi/setup-remote.sh            # ~/workbook.git and ~/workbook-live
# on each computer, once
workbook sync --init <user>@<server>:workbook.git
```

Then you don't need to think about it:

- after every write, a push starts in the background;
- the TUI syncs when it opens and when it closes;
- when you are offline, the TUI retries on its own.

You can see the state in the TUI, with `workbook sync --status` and with
`workbook doctor`.

**Conflict** (the same note changed on two computers before syncing): `sync`
stops without touching the notes, and your changes stay local until you
resolve it.

```bash
cd ~/workbook
git pull --rebase                    # shows the <<<<<<< markers in the listed files
# keep the right text and remove the <<<<<<< ======= >>>>>>> markers
git add <file>
git -c core.editor=true rebase --continue
workbook sync
```

## MCP server

`workbook serve` exposes the notebook to agents, read-only: search (`kind` can
be `chapter`), show notes, a project's overview, a project's book
(`workbook_book`: the chapters in reading order, their state, the next one to
study) and the questions to review. Every request needs a token
(`Authorization: Bearer …`) and an allowed Host.

`deploy/pi/` installs it on a Raspberry Pi with Coolify, next to a Tailscale
container: the server becomes a node of your tailnet and opens nothing on your
home network or on the internet.

1. On the Pi, from the copy of the repo, `sudo ./deploy/pi/install-mcp.sh`
   builds the image and creates the token in `/etc/workbook-mcp/token`.
2. In Coolify, create a Docker Compose service with `deploy/pi/compose.yaml` and
   three variables:
   - `TS_AUTHKEY`: a Tailscale key with a tag;
   - `WORKBOOK_ALLOWED_HOSTS`: `workbook:*,workbook.<tailnet>.ts.net:*`;
   - `WORKBOOK_NOTEBOOK_DIR`: the notebook copy the server reads, the one
     `deploy/pi/setup-remote.sh` keeps up to date (`~/workbook-live` of the
     user that ran it, as an absolute path).
3. Connect the clients:

   ```bash
   claude mcp add --transport http --scope user workbook http://workbook:8765/mcp \
     --header "Authorization: Bearer <token>"
   ```

To update it: copy the repo, run the script again and restart the service.
