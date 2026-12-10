# COMPAT(0.6): remove the sentences about notes not migrated yet (--section finding «Decisioni», doctor's
# «notes still using Italian headings»); see «Compatibility» in CLAUDE.md.
HELP_TEXT = """\
WORKBOOK - the guide

What it is
  Your working notebook: what you learn on each project, split by project and
  by topic. It is written by the /learn skill, by the /workbook-close skill
  (only after your yes) and by you.

────────────────────────────────────────────────────────────────────────────
/learn  (in Claude Code)
────────────────────────────────────────────────────────────────────────────
  Usage:  /learn [low|medium|high] [<ticket | link | path | note id | plan or branch [step N] | the book | next chapter | text>]

  One command. You never pick a mode: /learn reads the argument and works out
  what to do. When two readings fit, it asks one line with both and never
  guesses. It talks to you, and writes your notes, in the language you write.

  What the argument means (checked in this order: the first that fits
  decides, unless a later one fits too, and then it asks):
    a note id             a task note: resumes that task. A concept or piece
                          note: deepens it (for a note with origin: ai, this
                          is its first study). A chapter: studies it.
    nothing, after work   the work this session has just done.
    part of this work     something that names part of what the session did
                          (its ticket or branch, a component it touched, an
                          analysis it produced): just that part.
    a plan or a branch    work already done, even days ago and unattended:
                          commits on the branch beyond the main branch, or plan
                          steps marked done. It is rebuilt from the plan and
                          the commits, one step at a time, even from a new
                          session. Add "step N" or "steps N-M" to take only
                          some. (A plan that might also be new work: it asks.)
    a ticket or a link    a task to understand before doing it: a ticket id, a
                          Notion or GitHub link, a spec path, or the task
                          described in words.
    a general idea        concepts ("what dunning is").
    a part of the project an area ("how the export works").
    the book              builds the project's book, or updates the book when
                          the project has one (see "The book" below).
    next chapter          studies the next chapter of the book.
    a chapter's title     studies that chapter (it asks when the title could
                          also be an area).
    nothing, no work yet  it asks, in one line, what you want to learn.
  So after implementing a ticket, "/learn <that ticket>" studies what the
  session did on it; it does not rerun the study you do before a task.

  Levels (the AI picks one from the size of the subject; you can force it):
    low          a small subject, one point: a short explanation, text only
    medium-low   a few concepts, close to low: text only
    medium-high  a flow, roles, data changing hands: text + artifact
    high         a new area, many parts: short text + artifact with drawings
  "/learn medium ..." leaves the AI only the choice between medium-low and
  medium-high.

  What happens in a session:
    1. The map: the big picture, the task, what it touches, what is unknown.
       Concepts you already have in the workbook are not explained again.
    2. The rounds of questions (question 1, 2...): answer by number
       ("1 ..., 2 ..."). "I don't know" or "explain" also works: it explains
       and the question comes back later. The AI's proposal comes only AFTER
       your answer.
    3. It ends only when you say you understood.
    4. Everything goes into the workbook: the task note (decisions, cases to
       cover, questions for colleagues) and the concept notes.
    5. At the end it gives you the note id to hand to the session that does
       the work: "read the workbook note <id> before planning".

  Resuming: run /learn on the same ticket, or /learn <task id> (the TUI's "a"
  key copies it). It restarts from the open questions. A ready or done note
  reopens the same way.

  The technical side: /learn also looks for the pieces of code already built
  next to the task, with their why, and shows them in the map under "What is
  already there", as done. Two more questions come in the rounds: reuse ("do
  you reuse it, generalise it or do something else?") and critique ("do the
  team's reasons still hold?"). To learn a big part of the project, with no
  task: /learn high <the area>.

  Learning while doing (during the work, or after): /learn with no argument
  takes the session's work; with a plan or a branch it takes work done
  earlier. Either way it asks one thing, and only after the work exists:
  "study it now, or save a draft for later?" Answer in your own words.
    now    the map and the rounds right away, then the work resumes
    later  no rounds: it shows you the draft (at most 8 notes) and writes it
           only after your yes, marked origin: ai, meaning written by the AI
           and not studied yet. In the TUI they carry ✎ and sit under
           "To make yours" in the overview; they stay out of review. They
           become yours with "a" (/learn <note id>): if the rounds hold, the
           mark goes away.
  Work with no ticket is found again by its branch (the task's branch field).
  In the task note: "Progress" (what was recovered, step by step) and "AI
  choices" (the plan as understood, when you did not decide it).
  Decisions stay yours alone.

  The book (for a client project, only when you ask for it): asking /learn
  for the project's book builds the project's book, an ordered index of 6-15
  chapters from why the project exists to how it works: business first, then
  the domain, then the technical side. It proposes the index, you edit it,
  and it writes the chapters only after your yes, as AI drafts (✎) with their
  scope and sources: a chapter's explanation is researched when you study it.
  Asking for the next chapter studies it (a chapter's id or title studies
  that one): an explanation, then rounds; when they hold, the chapter is
  yours. Studying it again is a deep dive. On a project that has a book,
  asking for the book updates the book: it looks at what changed since each
  chapter was checked (commits on every repo of the project, pieces that
  changed, new docs and calls), proposes new chapters, updates and chapters
  to retire, and writes only after your yes. A studied chapter that gets an
  update shows "updated since you studied it" until you study it again.
  On a task, the map names the chapters the task touches and whether you
  studied them, and offers to study one first (you can say no).

────────────────────────────────────────────────────────────────────────────
/workbook-close  (in Claude Code)
────────────────────────────────────────────────────────────────────────────
  Usage:  /workbook-close [note id]

  When it runs: at the end of executing a task, once, before the agent says
  the work is finished (for example before opening the PR). The agent can
  start it by itself, in the main session; never inside a sub-agent. You can
  run it too.

  What it shows:
    - every case to cover and every decision in the note, checked against
      the code: ✅ covered (always with file:line or a test that was run)
      ❌ not covered · ⚪ not verified · ➖ outside the ticket
    - the choices the AI made where the note said nothing
    - the new pieces the work created and the existing ones that changed
  Then it asks: "Write the verification into the note (status done) and the
  pieces?" You can answer in parts ("the verification yes, piece 2 no").

  What it writes, only after your yes: a "Verification (date)" section in the
  task note, status done, the new pieces (pieces on the task, marked
  origin: ai: to make yours, linked from the task's chapters they fall in)
  and an "Update" on the changed pieces. It never
  touches the Decisions and never fixes code.
  With no task note it only proposes the pieces; in a project that is not
  linked it does nothing.

────────────────────────────────────────────────────────────────────────────
Concepts, tasks, pieces and chapters
────────────────────────────────────────────────────────────────────────────
  concept   an idea (about the domain or a technology) explained for the
            project: dunning, grace period, Sequelize's defaultScope.
  task      a piece of work to understand before doing it: goal, cases,
            decisions.
  piece     something in the project's code that another task can reuse or
            must respect: a component, a helper, an endpoint, a table, a
            recurring way of doing something, an architecture choice. It has
            its files (files), the commit per repo where it was looked at
            (commits, "<repo>@<hash>") and the date of the check (checked).
            Not a piece: a function used in one place, a config file, a test,
            a migration. "Where it could be reused" stays empty until you
            answer it.
  chapter   a chapter of a project's book, written by /learn: its place in
            the index (order), the chapters it builds on (requires), one
            line "by the end you can ..." (goal) and the date it was last
            compared with its sources (checked). Its state: AI draft ✎,
            studied, solid, updated since you studied it
            (changed_since_studied), retired (retired and superseded_by: a
            chapter is never deleted).

  origin: ai   the note was written by the AI and you have not studied it in
               a /learn round yet (concepts, pieces, chapters). Without the
               field it is yours (a chapter whose header is missing or
               broken counts as an AI draft). workbook set <id> "origin="
               removes it.
  branch       the working branch of a task with no ticket.

  Headings the skills add: "Update", "Deep dive", "Correction" and
  "Verification" are dated, written "Update (2026-12-09)"; "Progress" and
  "AI choices" are plain sections. Questions and answers are lines like
  "- **Q:** ... · **A:** ... · ✅ ...".

  status of a task:  learning → ready → done
    learning  /learn is working on it
    ready     understood: it can be executed
    done      executed and verified

────────────────────────────────────────────────────────────────────────────
CLI commands
────────────────────────────────────────────────────────────────────────────
  workbook              opens the notebook (the TUI)
  workbook help         this guide
  workbook --version    the installed version
  workbook setup        sets up Claude Code: the /learn and /workbook-close
                        skills, the permission for the workbook commands, the
                        «Workbook» section of CLAUDE.md; shows what it would
                        change and asks first. Safe to run again.
                          workbook setup --check    what would change, nothing written
                          workbook setup --yes      without the question
                        A skill folder or a CLAUDE.md «Workbook» section it did
                        not write stays as it is, and so does a settings.json
                        it can't read (it says what to add by hand); --check
                        exits 1 when setup would change something. Agents
                        never run setup or update: you do.
  workbook update       updates workbook to the latest version, then runs
                        setup (from a development checkout: git pull instead)

  workbook project      the project of the folder you are in
                          workbook project
                          workbook project --set ledger     (the first time)
                          workbook project --set other --force   (change the link)
  workbook topics       a project's topics
                          workbook topics --project ledger
  workbook tags         the tags used in a project, with how many notes each
                          workbook tags --project ledger
                          workbook tags --project ledger --merge search multi-search
                        --merge replaces one tag with the other in every note
                        of the project (only the header; the text is unchanged)
  workbook review       the questions to review today (review in the TUI with r)
                          workbook review --project ledger
                        The questions come from the /learn rounds ("Questions
                        and answers"); a note with no rounds asks "What is ...?".
                        What you know comes back after 1, 3, 7, 14, 30 days;
                        what you don't, tomorrow. At the last interval it asks
                        whether to mark the note solid.
  workbook sync         syncs the notebook with the Pi: saves your changes
                        (commit), takes the other computers' changes, sends
                        yours
                          workbook sync --init <address>   the first time, to link it
                          workbook sync --status           how the last one went
                        After every write (new, append, set) it starts by
                        itself in the background; the TUI syncs on opening and
                        on closing. On a conflict (the same note changed on two
                        computers) it does not touch the notes: it tells you
                        which files and how to fix it.
  workbook serve        read-only MCP server over the notebook: it runs on the
                        Pi, so a phone assistant and Claude on the computers
                        can ask "what do I know about ...?"
                          workbook serve --token-file <file> --allowed-host <name>:*
  workbook doctor       how the notebook is doing, changing nothing: broken
                        headers, tags used by a single note (with the similar
                        ones to merge), links to notes that don't exist, pieces
                        to recheck, book problems (a chapter with no header
                        or no valid order or the same order as another, a
                        requires that points at a retired chapter, at a note
                        that is not a chapter or at another project's
                        chapter, chapters that require each other), notes
                        still using Italian headings
                          workbook doctor
                          workbook doctor --project ledger
  workbook migrate      moves the notes from the old Italian structure to the
                        English one, once: section titles, dated headings and
                        the D/R prefixes of the Q&A lines (to Q/A)
                          workbook migrate --dry-run    list what would change, write nothing
                          workbook migrate              do it
                          workbook migrate --yes        without sync, skip the question
                        With sync set up, it first syncs and refuses unless
                        that ends ok (no conflict, not offline); then it
                        migrates, commits and syncs again, so git can undo it.
                        Without sync there is no history to go back to: it
                        says so, suggests copying the folder first and asks
                        before writing (--yes skips the question). Only mapped
                        headings and prefixes change; the text and the header
                        stay as they are. Run it twice and the second changes
                        nothing. Do it on one computer, let the others sync,
                        and don't write from another one until it has the new
                        version.
  workbook search       searches titles, aliases, tags, topics, tickets,
                        branches, files and text. Accents, case and hyphens
                        are ignored; from 5 letters up every form counts:
                        "invoice" also finds invoices and invoicing.
                        Each result says in one sentence what the note is about.
                          workbook search "grace period"
                          workbook search roles --project atlas --kind task
                          workbook search roles --project ledger --kind chapter
                        A chapter found carries its number in the book.
                          workbook search YearRangeSelect --kind piece
  workbook book         the project's book: its chapters in reading order, each
                        with its state, and the next one to study (the first
                        AI draft whose required chapters are studied)
                          workbook book --project <p> [--json]
                          workbook book --project ledger
                        /learn builds, studies and updates the book; the
                        chapters are never written by hand.
  workbook show         shows a note (id = project/file-name)
                          workbook show ledger/grace-period
  workbook new          creates a note from the template; the text, if any, on stdin
                          workbook new concept --project ledger --topic billing --title "Grace period"
                          workbook new task --project ledger --title "Statement column" --meta ticket=LDG-142
                          workbook new task --project atlas --title "Rework" --meta "branch=feat/frontend-rework"
                          workbook new piece --project ledger --topic multi-search --title "Year selector" --meta "files=services/ledger-web/src/year-select.tsx" --meta "commits=services/ledger-web@2a4bfa1c"
  workbook append       adds text (from stdin) without touching what is there
                          workbook append ledger/grace-period --section "Sources" <<'EOF'
                          - https://...
                          EOF
                          workbook append ledger/grace-period --heading "Correction" < text.md
                        --heading adds the date: "Correction (2026-12-09)".
                        On a note not migrated yet, --section "Decisions" also
                        finds its Italian "Decisioni".
  workbook set          changes header fields
                          workbook set ledger/grace-period bookmark=true
                          workbook set ledger/grace-period tags+=billing understanding=solid
  workbook check        is a piece note still true? It compares it with the
                        local main branch of each repo (staging, develop, main
                        or master), whatever is checked out. From the project
                        folder, a worktree too. Git reads only.
                          workbook check ledger/year-selector-export
                        Outcomes: unchanged (same) · not_merged (not merged
                        yet) · changed (changed) · maybe_changed (maybe
                        changed: the recorded commit is gone) · unknown
                        (can't tell)

  Every command that reads accepts --json.
  List fields (aliases, tags, links, used_in, sources, concepts, pieces,
  files, commits, tickets, requires, chapters, superseded_by):
    k=a,b  replaces · k+=a  adds · k-=a  removes.

────────────────────────────────────────────────────────────────────────────
TUI keys
────────────────────────────────────────────────────────────────────────────
  /    search the whole notebook
  b    bookmark on/off
  o    open a link of the note (artifact, ticket, linked notes)
  e    edit the note in your external editor ($EDITOR)
  n    new note in the selected project and topic (on the book or a chapter it
       says the chapters are written by /learn: ask it to build or update
       the book)
  t    filter the tree by tag (t again to clear it)
  r    review: the notes to review today, one question per note
       (space shows the answer · s I know it · n review again)
  a    deepen the note: copies "/learn <note id>" to the clipboard. On a
       task it resumes the task; on a concept or piece it deepens it; on
       a chapter it studies it
  esc  clears the tag filter
  ?    this guide
  q    quit

  Select a project in the tree and on the right is its overview: tasks in
  progress and ready, notes to review, notes to make yours, the state of the
  pieces, recently updated notes. When the project has a book, the overview
  starts with "Book: x of y studied", the next chapter and the chapters
  updated since you studied them.
  In a note's header: who uses it and who cites it; "o" also opens the notes
  that cite it.

  All from the keyboard (the bottom line always says where you are):
    TREE          arrows to move · Enter opens the note
    READING       j/k scroll · space/b a page · g/G top and bottom
                  i edit the note here · esc back to the tree
    INSERT        type as in an editor · esc goes to NORMAL
    NORMAL        as in vim: h j k l · w b · 0 $ · gg G · i a o O · x · dd · u
                  :w save · :q back to reading · :wq save and quit
                  :q! quit without saving · esc closes the command line
  If the note changes on disk while you edit it (for example /learn updates
  it from another session), :w stops and warns you; :w! overwrites.
  While you edit, the TUI's keys (q, t, /, n...) do nothing.

  The colors of the tree:
    concept           normal color; dim while still base, full when solid
    ◆ piece           blue (the theme's primary color); dim while still base
    task              learning highlighted · ready green · done dim with ✓
    ✎                 written by the AI, to make yours (origin: ai)
    book (3/7)        first under the project, with its chapters in reading
                      order: "1. Title" with ✎ while it is an AI draft, ✓ when
                      you studied it, ↻ when it was updated since you studied
                      it; a retired chapter shows "Title (retired)", dim
  In a note's header the tags are colored labels: a tag always has the same
  color.

────────────────────────────────────────────────────────────────────────────
Where the files are
────────────────────────────────────────────────────────────────────────────
  ~/workbook/<project>/<topic>/<note>.md        concepts and pieces
  ~/workbook/<project>/tasks/<date>-<note>.md   tasks
  ~/workbook/<project>/book/<note>.md           the book's chapters
  ~/workbook/general/...                        notions outside the projects
  ~/workbook/projects.toml                      repo folder → project
  A different folder: export WORKBOOK_HOME=/path

  Write your own notes in the body of the note: the header (between the ---
  lines) is rewritten on every save, and comments put there are lost.

Editor
  "e" and "n" use $VISUAL or $EDITOR. With VS Code: export EDITOR="code --wait"
"""
