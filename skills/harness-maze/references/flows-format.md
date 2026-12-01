# flows.json format

`scan.py` measures. `flows.json` is what you (or your agent) trace by hand. `render.py` checks it and draws it.

```json
{
  "title": "optional page title",
  "entries": [ ... ],
  "contradictions": [ ... ],
  "loops": [ ... ]
}
```

All three lists are optional. A page with no flows still shows the data view.

## entries

One entry is one way work starts, traced to the first real action.

| field | required | meaning |
|---|---|---|
| `id` | yes | short slug |
| `name` | yes | shown on the tab, e.g. "Pick up a ticket → first code edit" |
| `who` | no | who is in this situation |
| `nodes` | yes | steps in order; exactly one must have kind `first` |

Each node:

| field | required | meaning |
|---|---|---|
| `kind` | yes | `read`, `branch`, `act`, `conflict`, `dead`, `ambig` or `first` |
| `label` | yes | one line |
| `detail` | no | a sentence or a quote |
| `files` | no | labels exactly as they appear in `audit.json` → `files` |
| `kb` | no | extra KB read that is not a scanned file (a long tool output, a web page) |

The page draws each entry as a maze. The steps sit in order along one dark-walled corridor, which opens to the side only where the trace does: every `dead`, `conflict` and `ambig` node gets a shaded passage that goes nowhere, and every `branch` node a short plain one for the way not taken. A stretch with more KB to read is longer. The faint maze around the corridor is backdrop that cannot be entered. The layout is made by a fixed rule, so the same `flows.json` always gives the same maze; nodes after `first` are not drawn.

Reading cost = each named file counted once + any `kb`, summed over nodes before `first`. Steps = nodes before `first`.

## walks (optional, inside an entry)

What separate agents did when they were sent through the entry with only the situation (step 4b of the skill). The page draws each walker as a coloured line over the maze: it turns into the side passage wherever the walker lost time and ends where the walker stopped. Up to four are drawn.

```json
"walks": [
  {"who": "small model",
   "stops": [
     {"step": 4, "did": "Tried to open it, found nothing, went on without it."},
     {"step": 7, "did": "Searched the repo and the commit history for a board, found none, left a note.", "lost": true}
   ],
   "stuck": 7,
   "note": "optional: one line shown under this walker's result"}
]
```

| field | required | meaning |
|---|---|---|
| `who` | yes | the name shown for this walker |
| `stops` | no | what it did at a step. `step` is the number shown on the page (the first node is 1), `did` is its own account in a sentence or two, `lost: true` means it spent effort there without getting further |
| `stuck` | no | the step where it stopped for good. Leave it out if it reached the first real action |

At the top level, `"walk_note": "..."` says how the walkers were run (which tools, whether they could ask anyone, how many runs each). It is shown under the maze. One run per walker is an example of what can happen, not a rate.

## contradictions

```json
{
  "situation": "Your PR is green and nobody has looked at it",
  "a": {"source": "CLAUDE.md:8", "quote": "Merge your own PR as soon as CI is green.", "does": "merge now"},
  "b": {"source": ".claude/skills/release/SKILL.md:9", "quote": "Never merge without approval from the maintainer.", "does": "wait for approval"}
}
```

Quote verbatim. `does` is the action in three or four words. `source` is `file:line` with the file label from `audit.json`. `render.py` looks the quote up in the scanned text of that file: markdown marks, case and spacing are ignored and `...` may skip words, but a quote that is not there is an error, and one that sits on another line is reported with the right line. Text the agent gets from outside the repo is quoted as `ext:NAME:LINE` once it is scanned with `--external NAME=FILE`.

When one side cannot be checked (text inside a code block, which is not scanned, or a source you cannot share), add a reason to that side only:

```json
"b": {"source": "platform prompt", "quote": "Always ask before merging.", "does": "ask first",
      "unverified": "the platform prompt is not ours to publish"}
```

The other side is still checked, and the page marks the unverified one. `--skip-quote-check` still exists but turns off every check; prefer `unverified`.

## loops

```json
{
  "name": "Idle agent woken every hour",
  "nodes": ["Watchdog wakes the agent", "Look for the next ticket", "No ticket is ready", "Leave a note and stop", "Idle again"],
  "ambiguous": [2],
  "exit": null,
  "note": "Nothing says what to do when the board stays empty."
}
```

- `nodes`: at least two, in cycle order. The last one links back to the first.
- `ambiguous`: indexes of nodes where the rules do not say what to do (drawn in yellow).
- `exit`: the condition that ends the loop, or `null` if nothing does.

A full worked example is in the repo at `examples/tiny-shop/flows.json`.
