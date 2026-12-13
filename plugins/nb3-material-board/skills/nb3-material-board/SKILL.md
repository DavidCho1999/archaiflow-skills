---
name: nb3-material-board
description: "A material board for one facade, with Nano Banana 3. Run only when the user types /nb3-material-board."
license: MIT
metadata:
  title: "Material Board"
  summary: "A material board for one facade"
  discipline: "visualization"
  tags: "Visualization, Revit, Nano Banana 3"
  disable-model-invocation: "true"
---

# Material Board (/nb3-material-board)

A material board for one facade.

Needs the Revit MCP and an image tool the user has connected. An MCP that runs Nano Banana 3 works best; other image models work, with different results. Look for it in your own tools. If something is missing, say what to connect and stop.

## Steps

1. Read the materials used on the facade of the view the user names (name, colour and finish).
2. Run Nano Banana 3 with the render as the first image, asking it to lay out a clean material board: the render large on one side, and one realistic swatch per material on the other side with its name, on a white background.
3. Keep the render exactly as it is.
4. Save the board as PNG and SVG.

## Rules

- Work on copies of the user's views and never save the model.
- Before anything goes to the image tool, say what will be sent and what it costs, and wait for a yes.
- Keep every export, mask, result and prompt in `<model name>-nb3/nb3-material-board-<date and time>/` next to the model file.
- Revit exports: load `scripts/revit_helpers.py` with `OUT = r"<run folder>"` set first.
- Compare each result with what went in. If lines moved or parts were invented, say so and offer one more run.
- Stop after 10 minutes or two failed jobs, and tell the user what happened.
