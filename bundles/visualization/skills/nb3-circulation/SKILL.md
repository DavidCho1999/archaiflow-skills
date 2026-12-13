---
name: nb3-circulation
description: "Circulation and exit arrows, only on corridors, with Nano Banana 3. Run only when the user types /nb3-circulation."
license: MIT
metadata:
  title: "Circulation"
  summary: "Circulation and exit arrows, only on corridors"
  discipline: "visualization"
  tags: "Visualization, Revit, Nano Banana 3"
  disable-model-invocation: "true"
---

# Circulation (/nb3-circulation)

Circulation and exit arrows, only on corridors.

Needs the Revit MCP and an image tool the user has connected. An MCP that runs Nano Banana 3 works best; other image models work, with different results. Look for it in your own tools. If something is missing, say what to connect and stop.

## Steps

1. Copy the floor plan of the level the user names, hide annotations, and find the corridors, lobbies, stairs and exits from the room names and the stair elements.
2. Export the plan plain and with corridors, rooms and stairs in their own flat colours, and cut the masks.
3. Run Nano Banana 3 with the plain export as the first image and the masks, asking it to draw a circulation diagram only inside the corridor and stair masks: clear arrows along the main routes and to every stair and exit, rooms in very pale grey.
4. Keep every wall and line exactly where Revit drew it.
5. Tell the user this is a diagram for explaining the scheme, not a code check.

## Rules

- Work on copies of the user's views and never save the model.
- Before anything goes to the image tool, say what will be sent and what it costs, and wait for a yes.
- Keep every export, mask, result and prompt in `<model name>-nb3/nb3-circulation-<date and time>/` next to the model file.
- Revit exports: load `scripts/revit_helpers.py` with `OUT = r"<run folder>"` set first.
- Masks: `python scripts/nb3kit.py masks <plain.png> <key.png> <run folder>`. If the image tool takes no mask, send the mask as an extra image and add "Change only the area that is white in the mask image."
- Check each result with `python scripts/nb3kit.py check <in.png> <result.png> <mask.png>` and show the numbers. If lines moved or parts were invented, say so and offer one more run.
- Stop after 10 minutes or two failed jobs, and tell the user what happened.
