---
name: auto-fig
description: Draw a standalone explanatory figure of a mathematical, algorithmic, engineering or data idea with the Auto Fig vector library. Plan the reader's path, write one JSON figure with a short JavaScript drawing program, render it to PNG, run the machine check, correct what it reports, and review the picture. Use when asked for a figure, diagram, explanatory plot or slide illustration of a technical idea, or to review or revise one.
---

# Auto Fig Figures

Make one figure that a reader can put on a slide or share on its own. It should be clear at a glance what the figure is about, where to start and what the reader learns by looking. Assume an intelligent reader who is new to the specific example.

## Setup (Once)

Python 3.9 or newer, and a Chromium-based browser for the PNG (Chrome, Chromium or Chrome Headless Shell; set `AUTOFIG_BROWSER` to its path if it is not found). Text is measured in Arial; on Linux install Liberation Sans.

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Run the commands below with that environment's Python, from this skill's folder or with full paths.

## Workflow

1. **Plan before you write code.** State the reader's question and the one inference the picture must let them make. Choose the representation that carries that inference: for a changing system, track the same entity across the decisive change; for a static idea, let the spatial relationship carry it. Decide the entry point, the order in which prerequisites appear, and where the one consequential relationship ends. Write the headline: the lesson, in Title Case, at most 50 characters.
2. **Read the contract.** [references/drawing-api.md](references/drawing-api.md) is the complete drawing API. [references/library-usage.md](references/library-usage.md) explains how to use it well and what the renderer does for you. Look at one or two [worked examples](references/examples.md) whose drawing need resembles yours.
3. **Write the figure** as `figure.json`: `{"op":"panel","id":"main","kind":"vector","headline":"…","height":600,"program":"…"}`. To avoid escaping JavaScript inside JSON, put the program in `figure.js` and write `"programFile":"figure.js"` instead of `"program"`.
4. **Render and check.** `python scripts/autofig.py render figure.json` writes `figure.png` and prints the machine check: hard defects (no figure, a printed NaN, a label past its frame) and softer ones (overlaps, cut-off or crossed labels, shrunk formulas, small phrases, slash division, a long headline), each with its measurements.
5. **Correct once.** If the check reports anything, copy the figure to `figure-2.json`, correct every reported defect, keep what works, and render again. `python scripts/autofig.py keep figure.json figure-2.json` names the one to keep: the second only if it has fewer hard defects, or as many and fewer softer ones. If the second gives no figure, correct the reason it prints and try once more.
6. **Look at the picture**, if you can view images. The check measures geometry; it cannot judge meaning. Give it the glance test first: in one to three seconds, does the figure make a reader want to read it? Then review it against the style guide below and [the review examples](references/review-examples.md). Fix what you find and render again.
7. **Deliver** the PNG and keep the JSON (and program file) beside it, so a later revision edits the program instead of starting over.

For a revision, edit the existing program. Keep the original question, the data and the calculation, and change the marks where the evidence lives.

## Style Guide

### The First Glance

A figure first has to make the reader want to read it. A figure that looks chaotic, or that seems to need every piece read in no particular order, fails before its details matter. Give it one clear entry point and a visual flow that is clear at once. Use meaningful, concise text. Leave no paragraph floating in open space.

### Establish the Subject and the Reader's Task

- Title the lesson the reader came to learn. For an explanation, name the subject and the idea or mechanism that carries over to another example. If the headline would become false when the example is replaced, it reports the example's answer: move that answer beside its visual evidence and retitle the figure. Constants, dimensions or counts that define the idea belong in a title. When the request asks for the outcome of particular data, a finding about those data belongs there.
- Use Title Case for titles and headings. Keep the headline to one line. Preserve the spelling of symbols, units, acronyms and identifiers.
- Omit a subtitle by default. Use a short fragment only when it adds context the title needs.
- Make the reader's task visually prominent when there is one. Use active, specific headings at real steps or decisions. Let position, alignment and grouping set the reading order.

### Make the Picture Carry the Reasoning

- Choose the representation around the relationship that makes the idea click. Show the objects, states or quantities the reader acts on, and put each decision and its consequence beside that evidence.
- When something changes, keep the same objects, identifiers, colors and spatial reference across views. For direct comparisons, align the views, use comparable scales and make the shared setup easy to find.
- Let form explain structure: extent, grouping, cycles and depth each have a visual form. Use an inset only when it reveals a meaningful difference the main view cannot show.
- Introduce terms, symbols and units where they are needed. Tie parts of an equation to the marks they describe by matching labels, placement or color. Typeset formulas.
- Keep one worked example recognizable from input to outcome. State the population, units, denominator or reference value wherever a missing detail would change the conclusion.

### Use Visual Hierarchy and Restraint

- Use readable weights and strong contrast. Give important labels a distinct treatment. Give comparable results matching styles and positions.
- Give related elements a clear home. Align labels, balance whitespace, give each panel and the figure edge breathing room, and reserve clear space for text around plots and geometry.
- Assign colors by meaning and carry each meaning through diagrams, formulas and keys. Keep distinctions readable without color.
- Label central evidence close to its marks. Give unfamiliar symbols a compact key in a distinct place, with each symbol beside its meaning.
- Use concise phrases and short sentences. Keep a sentence when it supplies a missing premise or explains a decisive relationship. Test each extra caption, bracket, inset or badge by covering it and asking what becomes harder to understand.

[references/plotting-standards.md](references/plotting-standards.md) gives the measurable standards (sizes, lengths, colors, notation) that apply these principles.

## Reviewing a Figure

Read the artwork on its own first. Follow the intended sequence and find the visible evidence for the main claim. Ground each flag in a location, a specific reading difficulty and a visual change that would resolve it. Check disputed mathematics against the program that drew it. [references/review-examples.md](references/review-examples.md) calibrates what deserves a flag.

## Changing This Skill

Read [MAINTAINING.md](MAINTAINING.md) before you edit any file here.
