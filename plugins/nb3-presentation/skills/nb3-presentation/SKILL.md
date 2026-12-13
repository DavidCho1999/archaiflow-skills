---
name: nb3-presentation
description: "A presentation board from your views, with Nano Banana 3. Run only when the user types /nb3-presentation."
license: MIT
metadata:
  title: "Presentation"
  summary: "A presentation board from your views"
  discipline: "visualization"
  tags: "Visualization, Revit, Nano Banana 3"
  disable-model-invocation: "true"
---

# Presentation (/nb3-presentation)

A presentation board from your views.

Needs an image tool the user has connected. An MCP that runs Nano Banana 3 works best; other image models work, with different results. Look for it in your own tools. If something is missing, say what to connect and stop.

## Steps

1. Take the views the user names (renders, plans, sections, elevations made with this pack).
2. Run Nano Banana 3 with them as images, asking it to lay them out as one presentation board: a short title, the main render large, the drawings below at matching scales, thin captions, plenty of white space.
3. Keep every view exactly as it is.
4. Save the board as PNG and a PDF the user can edit.

## Rules

- Before anything goes to the image tool, say what will be sent and what it costs, and wait for a yes.
- Keep every export, mask, result and prompt in `<model name>-nb3/nb3-presentation-<date and time>/` next to the model file.
- Compare each result with what went in. If lines moved or parts were invented, say so and offer one more run.
- Stop after 10 minutes or two failed jobs, and tell the user what happened.
