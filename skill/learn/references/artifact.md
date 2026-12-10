# The artifact

## When

Only for `medium-high` and `high`, and for a session without a task (concepts
or an area, see `SKILL.md`) that is `medium-high` or `high`. Built once, at the map (step 4). Republished only
when the user asks.

## How

1. Before the first publish of the session, read the artifact server's
   `guide` for the topics `pages`, `design` and `diagrams`.
2. Build one static HTML page, in the user's language, and pass it **inline**
   as the `content` of the artifact server's `publish_version`. Never write the
   HTML to a file in a project repo.
3. Publish it as a new artifact (artifacts start private): title
   `<project> · <task title> — learn`, icon `book`.
4. Keep the URL: step 5 stores it in the task note with
   `--meta "artifact=<url>"` (the task note does not exist yet at the map).
   In a session without a task it goes into the `sources` of the main concept,
   or, for an area, of the note that names the area.
5. Put the link in the terminal map.

If the artifact server is not available, say so in one line and go on with
text only.

## What it contains

- **The concept map**: the concepts of the task and how they relate,
  as a diagram.
- **The flows**: who does what, in which order, with which data, as they work
  **today** or as a source states. Drawn as SVG (sequence or flow), one per
  flow that matters.
- **The real examples**: a card per concept, with "you would use it when…".
- **The table of cases**: every case to cover. The expected behavior appears
  only when a source states it, with the source; otherwise «to decide».
  The artifact never answers the decisions the rounds will ask.
- **The glossary**: every term of the domain in one line.
- **The pieces** (`medium-high` and `high`): the pieces of «What is already
  there» and how they talk to each other (who calls whom, which data passes),
  as a diagram, each with what it does, its why and its limits, with sources.
- **The map of the area** (`high`): all the pieces of the area, how they
  connect, the main choices and the alternatives discarded.

The pieces are drawn as **facts**. No reuse idea, no «this could be reused
here»: reuse is a decision the rounds ask, and the AI's view comes only
after the user's answer.

The same rules as the terminal: plain words, sources on domain claims,
deductions marked.

## Never in an artifact

Credentials, tokens, production data, personal data of real people or
customers, client secrets. Use invented example data.
