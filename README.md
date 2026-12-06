# Auto Fig Skill

An agent skill for drawing standalone explanatory figures of mathematical, algorithmic, engineering and data ideas. The agent plans the figure, writes a short drawing program, renders it to PNG with the Auto Fig vector library, corrects what the machine check reports, and reviews the result. It works with any model that can write code and run a command.

## Install

1. Copy this folder where your agent looks for skills. For Claude Code that is `~/.claude/skills/auto-fig` (all projects) or `.claude/skills/auto-fig` (one project). For an agent without a skills folder, point it at `SKILL.md`.
2. Install the renderer's Python packages (Python 3.9 or newer):

   ```sh
   cd ~/.claude/skills/auto-fig
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   ```

3. Have Chrome, Chromium or Chrome Headless Shell installed for the PNG. If the tool does not find it, set `AUTOFIG_BROWSER` to the browser's executable. On Linux, install Liberation Sans if Arial is missing.

Try it: `.venv/bin/python scripts/autofig.py render examples/voronoi-boundary-geometry.json -o /tmp/voronoi.png`.

## Contents

- `SKILL.md`: the workflow and the style guide the agent follows
- `references/`: the drawing API, how to use the library, measurable plotting standards, worked examples and review examples
- `examples/`: reader-approved figures as exact drawing commands
- `scripts/autofig.py`: render, check, and choose between two drawings; `scripts/engine/` is the renderer
- `MAINTAINING.md`: how to change the skill without making its parts disagree

The skill is generated from the Auto Fig project, where its renderer, drawing contract and standards are developed and tested against a reader's judgments.

## License

MIT. See [LICENSE](LICENSE).
