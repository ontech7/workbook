# Levels

The level measures **how big the topic is**, not how much the user knows.
How much they know changes how each concept is explained (new, to deepen,
reminder), not the level.

| Level | Topic | What the user gets |
|---|---|---|
| `low` | small and bounded: one concept, one place in the code | text only, a map of a few lines |
| `medium-low` | a few concepts or two surfaces, closer to low | text only |
| `medium-high` | in between but closer to high: a flow, roles, data changing hands | short text + artifact |
| `high` | a new area, many surfaces or many roles | short text + artifact with drawings |

## Examples

- **low**: "A negative balance must be shown in red on the customer
  statement". One concept (balance), one component.
- **medium-low**: "Add the days-overdue column to the invoice search".
  Two concepts (due date, overdue), the column definition and its export.
- **medium-high**: "A shift swap must reach the manager for approval before
  the schedule changes". A flow (employee → server → notification), roles
  (employee, manager, HR) and who sees what.
- **high**: "New section: recurring subscription billing". A whole domain
  (plans, billing cycles, proration, failed payments), several screens, data
  sources and user types.

## medium-low or medium-high?

Ask one question: **is there a flow, a hand-over between roles, or data
moving between systems that a drawing would make obvious?** Yes →
`medium-high`. No → `medium-low`. Say the reason in one line.

## Line budget of the map in the terminal

| Level | Map in the terminal |
|---|---|
| `low` | up to 15 lines |
| `medium-low` | up to 30 lines |
| `medium-high`, `high` | up to 25 lines, plus the artifact link |

Everything that does not fit goes into the concept notes, not into the
terminal.

## Technical side

What the user gets about the pieces of the project, and how many pieces the
«Choices» sub-agent (step 3b) researches at most.

| Level | What the user gets | Pieces in «Choices» |
|---|---|---|
| `low` | the pieces already made next to the task, with their why | at most 2 |
| `medium-low` | the pieces the task touches or that already do something similar, with the choices behind them | at most 5 |
| `medium-high` | as `medium-low`, plus how those pieces talk to each other, drawn in the artifact | at most 8 |
| `high` | the map of the area: the pieces, how they connect, the main choices and the alternatives discarded, in the artifact | at most 12 |

Pieces already in the workbook and `unchanged` or `not_merged` do not count
against the cap: they are not researched again.
