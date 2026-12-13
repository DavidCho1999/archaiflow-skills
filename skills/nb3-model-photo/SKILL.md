---
name: nb3-model-photo
description: "A photo of a physical model, with Nano Banana 3. Run only when the user types /nb3-model-photo."
license: MIT
metadata:
  title: "Model Photo"
  summary: "A photo of a physical model"
  discipline: "visualization"
  tags: "Visualization, Revit, Nano Banana 3"
  disable-model-invocation: "true"
---

# Model Photo (/nb3-model-photo)

A photo of a physical model.

Needs an image tool the user has connected. An MCP that runs Nano Banana 3 works best; other image models work, with different results. Look for it in your own tools. If something is missing, say what to connect and stop.

## Steps

1. Take the axonometric the user gives.
2. Run Nano Banana 3 with the plain export as the first image and the masks, asking it to make it a photo of a physical architecture model: basswood and white card, clear acrylic glass, on a light table, soft studio light, a shallow depth of field.
3. Keep the exact shape and position of every part.

## Rules

- Before anything goes to the image tool, say what will be sent and what it costs, and wait for a yes.
- Keep every export, mask, result and prompt in `<model name>-nb3/nb3-model-photo-<date and time>/` next to the model file.
- Masks: `python scripts/nb3kit.py masks <plain.png> <key.png> <run folder>`. If the image tool takes no mask, send the mask as an extra image and add "Change only the area that is white in the mask image."
- Check each result with `python scripts/nb3kit.py check <in.png> <result.png> <mask.png>` and show the numbers. If lines moved or parts were invented, say so and offer one more run.
- Stop after 10 minutes or two failed jobs, and tell the user what happened.
