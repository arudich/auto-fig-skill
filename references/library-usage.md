# Using the Library Well

[drawing-api.md](drawing-api.md) lists every call. This page covers how the pieces fit, what the renderer does for you, and the mistakes that cost a figure.

## The Figure File

One file holds one figure: `{"op":"panel","id":"main","kind":"vector","headline":"…","height":600,"program":"…"}`.

- `headline` is drawn above the figure in large bold type. Use Unicode in it, not `$…$`. Do not draw the headline again in the program; the renderer removes a copy.
- `height` is the canvas height in units, 180 to 1800. The canvas is always 1000 units wide. The exported figure is never shorter than a 16:9 slide (1000 × 563 units with its headline) and is 2400 pixels wide.
- `views` (optional) runs the same program once per view, side by side; see the API.
- `programFile` (optional, instead of `program`) names a JavaScript file next to the JSON file.
- `data` (optional) is any JSON value, available in the program as `data`. Use it to keep long data out of the program text.

`scripts/autofig.py` also accepts a whole answer that contains the object, with or without a code fence.

## The Program

- It runs in a sandboxed JavaScript engine (QuickJS): no DOM, no network, no imports, 1.5 seconds and 32 MB at most, 40,000 characters at most. An error stops the figure; the check prints the message and the line.
- Compute before you draw. Put shared numbers, mappings and colors in constants at the top (`const x = t => left + t * scale`), then place every mark from them. A value printed in the figure should be computed by the program, not typed twice.
- `Math.random` is not seeded, so every render differs. For sample data, write a small seeded generator and keep the seed.
- Sample a curve finely enough that no corner shows: `f.curve` does this; with `fig.path`, use a few hundred points.

## Text

- `fig.text` centers the label vertically on its y. A character is about 0.55 × size wide: compute a label's width before you place it near another mark or a frame edge.
- Write phrases at size 14 or larger; a single number or symbol may be smaller. The renderer raises a phrase of three or more words to 14, raises text weight to semibold, and darkens text colors too pale to read.
- Use `fig.textBox` for anything longer than a short phrase: it wraps and fits the text inside its rectangle. Keep a text block to two short lines, attached to what it explains.
- Labels near a frame edge, an overlap or a line through a label are what the check measures. The renderer also moves a free label off a crossing line where it can, and breaks dashed guides around labels.

## Math

- Typeset math with `$…$` inside body labels: `'$\\frac{a}{b}$'`. The renderer uses Matplotlib's mathtext: fractions, roots, sub- and superscripts, Greek letters, `\left( … \right)`, `\text{…}`, `\operatorname{…}`, `\mathbb{…}`, accents, sums and integrals, and matrices with `\begin{pmatrix} … \end{pmatrix}` (also `bmatrix`, `vmatrix`, up to 8 × 8). `cases` and `align` environments are not supported: draw the rows as separate labels.
- Escaping: in a JavaScript string a TeX backslash is written twice (`'\\frac'`); inside a JSON `program` string, each of those is escaped again (`"'\\\\frac'"`). With `programFile` you write the JavaScript form only. The renderer repairs a formula whose backslash JavaScript has turned into a control character, but do not rely on it.
- Build a label from values by concatenation or a template literal: `'$x_' + i + '$'` or `` `$x_${i}$` ``.
- A dollar sign before a number in plain text is read as currency (`'$5'`).
- Write division as `$\frac{a}{b}$`. A slash only between two plain numbers, two single symbols or units.

## Color

`colors.blue`, `teal`, `orange`, `purple`, `red`, `neutral` and `black` each have `.ink` (marks and text) and `.fill` (tinted areas). Pass the entry itself (`colors.teal`) where a call takes a color, and the call picks the right one. Give each color one meaning in the figure. Never pair red with orange, and keep red for an error, a loss or a warning.

## Layout

- Plan the regions first: write their rectangles as constants, then draw inside them. Most figures read top to bottom or left to right; let the order of regions be the order of the explanation.
- `fig.axes` draws a complete chart (heading, grid, ticks, axis labels) inside a rectangle at least 180 × 135, and returns drawing calls in data coordinates. Use one x mapping for plots that share an axis.
- For two to four alternatives with the same structure, use `views`: one program, the same scale and entry point in each view.
- Leave clear space around every block of text and every plot. Unused space at the bottom is better than crowding.

## The Machine Check

`autofig.py check` and `render` report two levels.

- **Hard:** the program gave no figure (the reason follows), a label shows a value the program did not compute (`NaN`, `undefined`), or a label crosses its frame even after the renderer's repairs. Each message gives the label's size, the frame's size and the room available.
- **Softer:** two labels overlap or run together, a label is cut off or has a line through it, a formula was shrunk to fit, a phrase is below size 14, a division is written with a slash, or the headline is longer than 50 characters.

The check does not judge meaning, reading order, whether text floats away from its evidence, whether colors carry consistent meanings, or whether the mathematics is right. Look at the picture for those.

Exit status: 0 drawn with nothing found, 1 drawn with defects, 2 not drawn. `--json` prints the result as JSON. `--svg` also writes the panel body, without its headline, as SVG.
