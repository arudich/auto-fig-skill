"""Render an Auto Fig figure to PNG and run the machine check on it.

    python autofig.py render FIGURE.json [-o FIGURE.png] [--svg BODY.svg] [--json]
    python autofig.py check  FIGURE.json [--json]
    python autofig.py keep   FIRST.json SECOND.json

FIGURE.json holds one drawing command, {"op":"panel","id":"main","kind":"vector","headline":...,"height":...,"program":...},
or a whole answer that contains one. Instead of "program" it may give "programFile": a JavaScript file, relative to the JSON file.

render writes the PNG (it needs a Chromium-based browser; set AUTOFIG_BROWSER if none is found) and prints the check.
check prints the check alone. keep says which of two drawings of the same figure the check prefers.

Exit status: 0 drawn and nothing found, 1 drawn with defects, 2 not drawn.
"""
import argparse
import json
from pathlib import Path
import sys

ENGINE = Path(__file__).resolve().parent / 'engine'
sys.path.insert(0, str(ENGINE if ENGINE.is_dir() else Path(__file__).resolve().parents[1]))

import drawing_command  # noqa: E402
import figures  # noqa: E402
import layout_audit  # noqa: E402

OK, DEFECTS, NOT_DRAWN = 0, 1, 2


def load(path):
    """The panel command in PATH, ready for the renderer."""
    path = Path(path)
    commands = drawing_command.read_answer(path.read_text(encoding='utf-8'))
    panels = [drawing_command.as_panel(c, figures.DRAW) for c in commands if not (isinstance(c, dict) and c.get('op') == 'noop')]
    if len(panels) != 1:
        raise ValueError(f'Expected one figure command, found {len(panels)}.')
    panel = panels[0]
    if 'programFile' in panel:
        if 'program' in panel:
            raise ValueError('Give either program or programFile, not both.')
        source = path.parent / str(panel.pop('programFile'))
        panel['program'] = source.read_text(encoding='utf-8')
    panel = figures.canonical_panel_captions(figures.unpack_computed_data(panel))
    figures.render(panel)   # Raises ValueError, with the reason, when the renderer cannot draw the figure.
    return panel


def check(panel):
    """Hard and softer defects, each as a sentence with its measurements. Only a vector panel is checked."""
    if panel.get('kind') != 'vector':
        return dict(hard=[], soft=[], checked=False)
    return dict(hard=layout_audit.hard_defects(panel), soft=layout_audit.soft_defects(panel), checked=True)


def examine(path):
    try:
        panel = load(path)
    except OSError as error:   # Nothing was drawn because nothing could be read; the program is not at fault.
        return None, dict(drawn=False, error=str(error), hard=['Could not read the figure file: ' + str(error)], soft=[])
    except ValueError as error:
        return None, dict(drawn=False, error=str(error), hard=layout_audit.hard_defects(rejection=error), soft=[])
    return panel, dict(drawn=True, **check(panel))


def show(result):
    if not result['drawn']:
        print('Not drawn. ' + result['hard'][0])
        return
    for key in ('png', 'svg'):
        if result.get(key):
            print(f'Wrote {result[key]}')
    if result.get('pngError'):
        print('No PNG: ' + result['pngError'])
    if not result.get('checked', True):
        print('The machine check reads vector panels only; look at the picture.')
    print(f"Machine check: {len(result['hard'])} hard, {len(result['soft'])} softer.")
    for level in ('hard', 'soft'):
        for message in result[level]:
            print(f"- [{'hard' if level == 'hard' else 'softer'}] {message}")


def status(result):
    return NOT_DRAWN if not result['drawn'] else DEFECTS if result['hard'] or result['soft'] else OK


def render(args):
    panel, result = examine(args.figure)
    if panel is not None:
        out = Path(args.output or Path(args.figure).with_suffix('.png'))
        try:
            from export_trial import export
            export({'commands': [panel]}, out)
            result['png'] = str(out)
        except Exception as error:   # No browser, or the browser failed: the check still stands.
            result['pngError'] = ' '.join(str(error).split())[:400]
        if args.svg:
            Path(args.svg).write_text(figures.render(panel), encoding='utf-8')
            result['svg'] = args.svg
    return result


def keep(args):
    """The redraw replaces the first drawing only when the check finds it better: fewer hard defects, or as many and fewer softer ones."""
    (_, first), (_, second) = examine(args.first), examine(args.second)
    score = lambda r: (len(r['hard']), len(r['soft'])) if r['drawn'] else (float('inf'), 0)
    better = second['drawn'] and score(second) < score(first)
    chosen = args.second if better else args.first
    reason = ('the second has fewer defects by the check' if better else
              'the second was not drawn' if not second['drawn'] else 'the second is not better by the check')
    return dict(keep=chosen, reason=reason, first=score(first), second=score(second))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = parser.add_subparsers(dest='action', required=True)
    one = sub.add_parser('render', help='write the PNG and print the machine check')
    one.add_argument('figure')
    one.add_argument('-o', '--output', help='PNG path; default: the figure path with .png')
    one.add_argument('--svg', help='also write the panel body, without its headline, as SVG')
    one.add_argument('--json', action='store_true', help='print the result as JSON')
    two = sub.add_parser('check', help='print the machine check only')
    two.add_argument('figure')
    two.add_argument('--json', action='store_true')
    three = sub.add_parser('keep', help='which of two drawings to keep')
    three.add_argument('first')
    three.add_argument('second')
    args = parser.parse_args(argv)
    if args.action == 'keep':
        chosen = keep(args)
        print(f"Keep {chosen['keep']}: {chosen['reason']} "
              f"(hard, softer: first {chosen['first']}, second {chosen['second']}).")
        return OK
    result = render(args) if args.action == 'render' else examine(args.figure)[1]
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
    else:
        show(result)
    return status(result)


if __name__ == '__main__':
    sys.exit(main())
