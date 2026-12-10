"""Regenerate the README screenshots from a made-up notebook.

    uv run python docs/img/capture.py

Builds a demo notebook and a tiny code repo in a temporary folder (never the real
~/workbook) and drives the TUI with Textual's pilot, one SVG screenshot per state.
Headless Google Chrome turns them into the PNGs in docs/img/, ffmpeg into
docs/img/tour.gif. Needs both (the Chrome path is the macOS one).
"""

import asyncio
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIZE = (120, 44)
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

TASK = """## Goal

Invoices still unpaid 15 days after their due date get a late fee, shown on the
invoice and in the reminder email.

## Who it's for

Accounts receivable, who today add the fee by hand in a spreadsheet.

## What it touches

- the nightly dunning job
- the invoice PDF and the reminder email
- the `Money` rounding helper

## Cases to cover

- an invoice paid during the grace period: no fee
- a partial payment: the fee is computed on what is still open
- a credit note issued after the fee: the fee is reversed

## Decisions

- The fee is a separate line on the invoice, never folded into the total.
- Rounding goes through the existing `Money` helper: no new rounding code.
- The grace period is per customer, 15 days by default.

## Questions for colleagues

- Does finance want the fee capped at a maximum amount?

## Open questions

## Sources

- LDG-142
"""

DUNNING = """## Summary

Dunning is the sequence of reminders a business sends to collect an overdue
invoice: a polite email first, then firmer ones, then a late fee or a stop.

## Analogy

A library: first a reminder that the book is due, then a daily fine.

## Real example

A SaaS invoice due on 1 March: reminder on day 1, second on day 7, fee on day 15.

## In the project

The nightly `dunning` job walks the overdue invoices and decides the next step
from `last_reminder_at`.

## Questions and answers

- **Q:** Why does the fee wait for the grace period instead of the due date? · **A:** Payments in transit would otherwise get a fee they do not deserve, and support would refund it by hand. · ✅
- **Q:** Which field decides the next dunning step? · **A:** `last_reminder_at` on the invoice. · ✅

## Sources

- LDG-142
"""

GRACE = """## Summary

The grace period is how many days after the due date an invoice can stay
unpaid before any penalty applies.

## Analogy

The few minutes a parking ticket waits after the meter runs out.

## Real example

Due 1 March, 15-day grace period: the fee can apply from 16 March.

## In the project

Stored per customer in `customers.grace_days`, 15 by default.

## Questions and answers

- **Q:** Where is the grace period stored, and what is the default? · **A:** On the customer, `customers.grace_days`, 15 days. · ✅

## Sources
"""

IDEMPOTENCY = """## Summary

An idempotency key lets the nightly job run twice without charging the late fee
twice: the second insert with the same key is ignored.

## Analogy

A ticket stub: once torn, the same ticket cannot get in again.

## Real example

`fee:<invoice id>:<date>` as a unique key on the fee lines.

## In the project

The dunning job sets the key on every fee line it writes.

## Questions and answers

## Sources
"""

MONEY = """## What it does

Rounds amounts to the currency's minor unit with banker's rounding, so totals
match the accounting export to the cent.

## Where it lives

`src/money.py`, function `round_money`.

## Why it is built this way

The accounting export rounds half to even; rounding half up in one place made
monthly totals drift by a cent.

## Where it comes from

The VAT rework.

## Limits

Currencies with three decimals are not covered.

## Where it could be reused

## Questions and answers

- **Q:** Why half to even and not half up? · **A:** To match the accounting export, which rounds half to even. · ✅

## Sources
"""

BADGE = """## What it does

The coloured status pill on every invoice row: draft, sent, overdue, paid.

## Where it lives

`src/ui/status_badge.py`

## Why it is built this way

One place decides the colours, so the list and the PDF never disagree.

## Where it comes from

## Limits

## Where it could be reused

## Questions and answers

## Sources
"""

REFUNDS = """## Goal

Refund part of a paid invoice without cancelling it.

## Who it's for

## What it touches

## Cases to cover

## Decisions

## Questions for colleagues

## Open questions

- Does a partial refund reopen dunning?

## Sources
"""

NOTES = [
    ("task", "Late fee on overdue invoices", None, ["ticket=LDG-142", "status=ready", "level=medium-high",
     "concepts=ledger/dunning,ledger/grace-period", "pieces=ledger/money-rounding"], TASK),
    ("task", "Partial refunds", None, ["ticket=LDG-150"], REFUNDS),
    ("concept", "Dunning", "billing", ["tags=billing,collections", "links=ledger/grace-period", "bookmark=true"], DUNNING),
    ("concept", "Grace period", "billing", ["tags=billing", "understanding=solid"], GRACE),
    ("concept", "Idempotency keys", "billing", ["tags=jobs", "origin=ai"], IDEMPOTENCY),
    ("piece", "Money rounding", "billing", ["tags=billing", "files=src/money.py"], MONEY),
    ("piece", "Invoice status badge", "ui", ["tags=ui", "files=src/ui/status_badge.py"], BADGE),
]


# The book of `ledger`: three chapters, written to match what /learn would have left (see skill/learn/references/book.md).
CH_WHY = """## Scope

Why Ledger exists and who pays for it: small businesses that invoice on credit
and chase late payers by hand. How the invoices are produced is in «How
invoicing works today»; the reminders, in «Dunning and late fees».

## Explanation

A small business sells on credit, so cash arrives weeks after the work. Ledger
issues the invoices and tells the owner, every morning, who has not paid.

## In the project

The product is a web app with a nightly job; the owner never edits an invoice
after it is sent.

## Questions and answers

- **Q:** Who is Ledger's customer, and what hurts them most? · **A:** The owner of a small business, who loses hours chasing unpaid invoices. · ✅

## Sources

- [doc: docs/product-brief.md]
"""

CH_INVOICING = """## Scope

How an invoice is made, numbered and sent today, and how the amounts are
rounded. What happens when it is not paid is left to «Dunning and late fees».

## Explanation

An invoice is built from the order lines, rounded to the cent by `round_money`,
numbered in sequence and sent as a PDF.

## In the project

`src/money.py` rounds half to even, to match the accounting export.

## Questions and answers

- **Q:** Why half to even and not half up? · **A:** To match the accounting export. · ✅

## Sources

- [code: src/money.py]
"""

CH_INVOICING_UPDATE = """The invoice PDF now shows the late fee as its own line (LDG-142): the explanation
above predates it. Source: [code: src/ui/status_badge.py]"""

CH_DUNNING = """## Scope

The reminders sent to an overdue invoice, the grace period and the late fee.
The invoice itself is in «How invoicing works today».

## Sources

- [doc: docs/dunning-policy.md]
"""

CHAPTERS = [
    ("Why Ledger exists", "why-ledger-exists", ["order=1", "goal=say who Ledger is for and what problem it solves",
     "sources+=docs/product-brief.md"], CH_WHY),
    ("How invoicing works today", "how-invoicing-works", ["order=2", "requires=ledger/why-ledger-exists",
     "goal=follow an invoice from the order lines to the PDF", "links=ledger/money-rounding"], CH_INVOICING),
    ("Dunning and late fees", "dunning-and-late-fees", ["order=3", "requires=ledger/how-invoicing-works",
     "goal=explain when a reminder or a fee is sent and why", "links=ledger/dunning,ledger/grace-period"], CH_DUNNING),
]


def workbook(env: dict[str, str], *args: str, body: str | None = None, cwd: Path | None = None) -> None:
    subprocess.run([sys.executable, "-m", "workbook", *args], input=body, text=True, env=env, cwd=cwd,
                   check=True, stdout=subprocess.DEVNULL)


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-c", "user.name=demo", "-c", "user.email=demo@example.com",
                             "-c", "init.defaultBranch=main", "-C", str(repo), *args],
                            check=True, capture_output=True, text=True)
    return result.stdout.strip()


def build(base: Path) -> dict[str, str]:
    env = {**os.environ, "WORKBOOK_HOME": str(base / "workbook"), "WORKBOOK_CONFIG_HOME": str(base / "config")}
    (base / "workbook").mkdir()
    repo = base / "ledger"
    (repo / "src" / "ui").mkdir(parents=True)
    (repo / "src" / "money.py").write_text("def round_money(amount):\n    ...\n")
    (repo / "src" / "ui" / "status_badge.py").write_text("COLOURS = {}\n")
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "init")
    head = git(repo, "rev-parse", "--short", "HEAD")
    workbook(env, "project", "--set", "ledger", cwd=repo)
    for kind, title, topic, meta, body in NOTES:
        args = ["new", kind, "--project", "ledger", "--title", title]
        if topic:
            args += ["--topic", topic]
        if kind == "piece":
            meta = [*meta, f"commits=.@{head}"]
        for item in meta:
            args += ["--meta", item]
        workbook(env, *args, body=body, cwd=repo)
    for title, slug, meta, body in CHAPTERS:
        args = ["new", "chapter", "--project", "ledger", "--title", title, "--slug", slug]
        for item in meta:
            args += ["--meta", item]
        workbook(env, *args, body=body, cwd=repo)
    # The first chapter was studied; the second was studied, then updated; the third is still the AI's draft.
    workbook(env, "set", "ledger/why-ledger-exists", "origin=", cwd=repo)
    workbook(env, "set", "ledger/how-invoicing-works", "origin=", "changed_since_studied=true", cwd=repo)
    workbook(env, "append", "ledger/how-invoicing-works", "--heading", "Update", body=CH_INVOICING_UPDATE, cwd=repo)
    return env


async def shoot(env: dict[str, str], out: Path) -> list[Path]:
    os.environ.update({key: env[key] for key in ("WORKBOOK_HOME", "WORKBOOK_CONFIG_HOME")})
    from textual.widgets import Tree

    from workbook.store import Workbook
    from workbook.tui.app import WorkbookApp

    app = WorkbookApp(Workbook(Path(env["WORKBOOK_HOME"])))
    shots: list[Path] = []

    def save(name: str) -> None:
        shots.append(Path(app.save_screenshot(filename=f"{name}.svg", path=str(out))))

    def node(note_id: str):
        stack = [app.query_one(Tree).root]
        while stack:
            current = stack.pop()
            if current.data is not None and getattr(current.data, "note_id", None) == note_id:
                return current
            stack.extend(current.children)
        raise LookupError(note_id)

    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause(0.5)
        tree = app.query_one(Tree)
        project = next(child for child in tree.root.children if str(child.label).startswith("ledger"))
        project.expand()
        tree.move_cursor(project)
        await pilot.press("enter")
        await pilot.pause(1.0)
        save("01-overview")

        project.expand_all()
        await pilot.pause()
        tree.move_cursor(node("ledger/dunning"))
        await pilot.pause(0.5)
        save("02-concept")

        task_id = next(note.id for note in app.wb.notes() if note.meta.get("ticket") == "LDG-142")
        tree.move_cursor(node(task_id))
        await pilot.pause(0.5)
        save("03-task")

        await pilot.press("slash")
        await pilot.pause()
        await pilot.press(*"fee")
        await pilot.pause(0.5)
        save("04-search")
        await pilot.press("escape")
        await pilot.pause()

        await pilot.press("r")
        await pilot.pause(0.5)
        save("05-review")
        await pilot.press("space")
        await pilot.pause(0.5)
        save("06-review-answer")
        await pilot.press("escape")
        await pilot.pause()

        tree.move_cursor(node("ledger/how-invoicing-works"))
        await pilot.pause(0.5)
        save("07-chapter")
    return shots


def rasterize(svgs: list[Path], out: Path) -> list[Path]:
    """SVG → PNG through headless Chrome, at twice the size for sharp text."""
    pngs = []
    for svg in svgs:
        png = out / f"{svg.stem}.png"
        html = svg.with_suffix(".html")
        width, height = (float(v) for v in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg.read_text()).groups())
        window = f"1200,{round(1200 * height / width)}"
        html.write_text(
            "<html><body style='margin:0;background:#0c0c0c'>"
            f"<img src='{svg.name}' style='width:1200px;display:block'></body></html>"
        )
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--force-device-scale-factor=2", f"--screenshot={png}", f"--window-size={window}",
                        html.as_uri()], check=True, capture_output=True)
        html.unlink()
        pngs.append(png)
    return pngs


def gif(pngs: list[Path], target: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        listing = Path(tmp) / "frames.txt"
        listing.write_text("".join(f"file '{png}'\nduration 2.5\n" for png in pngs) + f"file '{pngs[-1]}'\n")
        palette = Path(tmp) / "palette.png"
        scale = "scale=1000:-1:flags=lanczos"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                        "-vf", f"{scale},palettegen", str(palette)], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                        "-i", str(palette), "-lavfi", f"{scale}[x];[x][1:v]paletteuse", "-loop", "0",
                        str(target)], check=True)


def main() -> None:
    if not (Path(CHROME).exists() and shutil.which("ffmpeg")):
        sys.exit(f"needs Google Chrome ({CHROME}) and ffmpeg")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        env = build(base)
        svg_dir = base / "svg"
        svg_dir.mkdir()
        svgs = asyncio.run(shoot(env, svg_dir))
        pngs = rasterize(svgs, HERE)
    gif(pngs, HERE / "tour.gif")
    print("\n".join(str(path) for path in [*pngs, HERE / "tour.gif"]))


if __name__ == "__main__":
    main()
