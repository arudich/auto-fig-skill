"""Mechanical legibility findings for a rendered vector panel.

The audit reads the SVG the renderer produced, so it sees fitted and moved labels where the
reader sees them. It reports text drawn over other text, text cut by the canvas or by its
view, and how much there is to read. It does not judge the explanation.
"""
import re
from xml.etree import ElementTree

from vector_labels import labels_collide, labels_run_together, text_box

SVG = '{http://www.w3.org/2000/svg}'
PAD = (3, 2)  # text_box adds this margin on each side.


def _texts(node, dx, dy, clip, out):
    for child in node:
        tag = child.tag.replace(SVG, '')
        if tag == 'svg':
            x, y = float(child.get('x', 0)), float(child.get('y', 0))
            inner = (dx + x, dy + y, dx + x + float(child.get('width', 0)), dy + y + float(child.get('height', 0)))
            _texts(child, dx + x, dy + y, inner if child.get('overflow') == 'hidden' else clip, out)
        elif tag == 'g' and child.get('role') == 'img':
            # A typeset formula: its glyph outline is drawn upward from a translated baseline.
            shift = re.search(r'translate\(\s*(\S+?)[ ,]+(\S+?)\s*\)', child[0].get('transform', '')) if len(child) else None
            values = [float(v) for v in re.findall(r'-?\d+(?:\.\d+)?(?:e-?\d+)?', child[0].get('d', ''))] if shift else []
            scale = re.search(r'scale\(\s*(\S+?)[ ,]+(\S+?)\s*\)', child[0].get('transform', '')) if shift else None
            box = None
            if len(values) > 1:
                x, y = float(shift.group(1)) + dx, float(shift.group(2)) + dy
                sx, sy = (float(scale.group(1)), -float(scale.group(2))) if scale else (1, 1)   # The renderer may draw it smaller.
                box = (x + sx * min(values[::2]), y - sy * max(values[1::2]), x + sx * max(values[::2]), y - sy * min(values[1::2]))
            out.append(dict(label=child.get('aria-label', ''), box=box, clip=clip, formula=1,
                            shrunk=float(scale.group(1)) if scale and float(scale.group(1)) < 1 else 0))
        elif tag == 'g':
            _texts(child, dx, dy, clip, out)
        elif tag == 'rect' and child.get('stroke', 'none') != 'none' and float(child.get('width', 0)) >= 120 and float(child.get('height', 0)) >= 60:
            x, y = float(child.get('x', 0)) + dx, float(child.get('y', 0)) + dy   # A bordered card or chart frame.
            out.append(dict(label='', box=None, clip=clip, card=(x, y, x + float(child.get('width')), y + float(child.get('height')))))
        elif tag == 'text':
            label = ''.join(child.itertext())
            box = text_box(child.attrib, label) if label.strip() else None
            if box:
                box = (box[0] + PAD[0] + dx, box[1] + PAD[1] + dy, box[2] - PAD[0] + dx, box[3] - PAD[1] + dy)
            out.append(dict(label=label, box=box, clip=clip, size=float(child.get('font-size') or 0),
                            crossed=child.get('paint-order') == 'stroke' and child.get('data-crossing') != 'pale'))


# A slash with a bracketed group, a root or a norm beside it is a division the reader must parse by eye.
# A slash between two numbers, two symbols or two units is simple.
SLASH_DIVISION = re.compile(r'[)}\]‖|]\s*/|/\s*(?:[({\[‖|√]|\\(?!,|;|!|\s))')
# A value the program failed to compute, printed as it is.
BROKEN_VALUE = re.compile(r'\bNaN|\bundefined\b|\[object ')
VISIBLE_SHRINK = .9   # A formula drawn at 90% or more of its size reads the same; a redraw for it made the formula smaller.
READING_SIZE = 14     # The standards ask for a phrase at this size or larger.
HEADLINE_LIMIT = 50   # About 55 characters fit on one line above the figure; the reader asked for one line.


def audit(svg, headline=''):
    """Return {'overlaps': [...], 'clipped': [...], 'crossed': [...], 'words': n, 'labels': n, 'longest': n,
    'headlineChars': n, 'longHeadline': bool, 'slashDivisions': [...], 'brokenValues': [...]}.

    overlaps counts plain labels and typeset formulas. brokenValues lists labels that print NaN or undefined.
    outside lists labels and formulas that lie mostly in a bordered card and cross its border;
    outsideMeasured gives each one's size, the room its frame has, and how far it crosses each border, in canvas units.
    joined lists pairs of labels on one line with no space between them.
    shrunk lists formulas the renderer drew smaller to keep them inside a card.
    soft lists every defect that leaves a readable figure, each with its kind and its measurements.

    slashDivisions lists labels that write a division with a slash beside a bracket, root or norm.

    crossed lists labels a line or curve runs through; the renderer has outlined them.
    """
    root = ElementTree.fromstring(svg)
    width, height = float(root.get('width')), float(root.get('height'))
    items = []
    view = [float(v) for v in root.get('viewBox', '').split()]   # A trimmed figure starts below zero's row.
    left, top = view[:2] if len(view) == 4 else (0, 0)
    _texts(root, 0, 0, (left, top, left + width, top + height), items)
    cards = [item['card'] for item in items if item.get('card')]
    items = [item for item in items if not item.get('card')]
    boxed = [item for item in items if item['box']]
    def cut(item):   # How far the label passes each edge of the area that shows it.
        box, clip = item['box'], item['clip']
        past = dict(left=clip[0] - box[0], top=clip[1] - box[1], right=box[2] - clip[2], bottom=box[3] - clip[3])
        return {edge: round(amount) for edge, amount in past.items() if amount > 2}
    clipped = [item['label'] for item in boxed if cut(item)]
    overlaps, joined, soft = [], [], []
    place = lambda *boxes: [round(v, 1) for v in (min(b[0] for b in boxes), min(b[1] for b in boxes),
                                                  max(b[2] for b in boxes), max(b[3] for b in boxes))]
    at = lambda item: place(item['box']) if item['box'] else None
    soft += [dict(kind='clipped', label=item['label'], past=cut(item), box=at(item)) for item in boxed if cut(item)]
    wordless = lambda label: not any(ch.isalpha() for ch in label)   # Digits and separators, as in 00|01.
    for i, a in enumerate(boxed):
        for b in boxed[i + 1:]:
            if labels_run_together(a['box'], b['box']) and not (wordless(a['label']) and wordless(b['label'])):
                joined.append([a['label'], b['label']])
                soft.append(dict(kind='joined', labels=[a['label'], b['label']], box=place(a['box'], b['box']),
                                 gap=round(max(a['box'][0], b['box'][0]) - min(a['box'][2], b['box'][2]))))
            w = min(a['box'][2], b['box'][2]) - max(a['box'][0], b['box'][0])
            h = min(a['box'][3], b['box'][3]) - max(a['box'][1], b['box'][1])
            if w <= 0 or h <= 0:
                continue
            smaller = min((x['box'][2] - x['box'][0]) * (x['box'][3] - x['box'][1]) for x in (a, b))
            formulas = a.get('formula', 0) + b.get('formula', 0)
            if (formulas or w * h > .12 * smaller) and labels_collide(a['box'], b['box'], formulas):
                overlaps.append([a['label'], b['label']])
                soft.append(dict(kind='overlap', labels=[a['label'], b['label']], across=round(w), down=round(h), box=place(a['box'], b['box'])))
    def leaves(box):   # The bordered card the label mostly lies in and crosses, if there is one.
        area = (box[2] - box[0]) * (box[3] - box[1])
        return next((c for c in cards if min(box[2], c[2]) > max(box[0], c[0]) and (c[2] - c[0]) * (c[3] - c[1]) >= 6 * area
                     and (min(box[2], c[2]) - max(box[0], c[0])) * (min(box[3], c[3]) - max(box[1], c[1])) >= .5 * area
                     and (box[0] < c[0] - 1 or box[1] < c[1] - 1 or box[2] > c[2] + 1 or box[3] > c[3] + 1)), None)
    def measured(item):   # What a drawer needs to repair it: the label's size, the room it has, and how far it sticks out.
        box, c = item['box'], leaves(item['box'])
        past = dict(left=c[0] - box[0], top=c[1] - box[1], right=box[2] - c[2], bottom=box[3] - c[3])
        return dict(label=item['label'], box=at(item), width=round(box[2] - box[0]), height=round(box[3] - box[1]),
                    frameWidth=round(c[2] - c[0]), frameHeight=round(c[3] - c[1]),
                    room=round(c[2] - 6 - box[0]) if past['right'] > 1 else round(box[2] - c[0] - 6) if past['left'] > 1 else None,
                    past={edge: round(amount) for edge, amount in past.items() if amount > 1})
    counts = [len(re.findall(r"[^\W_]+(?:['’.-][^\W_]+)*", item['label'])) for item in items]
    # The renderer outlines a label that a stroke crosses. A label that only a pale grid line crosses is not a finding.
    crossed = [''.join(node.itertext()) for node in root.iter(SVG + 'text')
               if node.get('paint-order') == 'stroke' and node.get('data-crossing') != 'pale']
    soft += [dict(kind='crossed', label=item['label'], box=at(item)) for item in items if item.get('crossed')]
    soft += [dict(kind='shrunk', label=item['label'], percent=round(100 * item['shrunk']), box=at(item),
                  width=round((item['box'][2] - item['box'][0]) / item['shrunk']), height=round((item['box'][3] - item['box'][1]) / item['shrunk']))
             for item in items if item.get('shrunk') and item['shrunk'] < VISIBLE_SHRINK and item['box']]
    soft += [dict(kind='small', label=item['label'], size=round(item['size'], 1), box=at(item)) for item, count in zip(items, counts)
             if count >= 3 and 0 < item.get('size', 0) < READING_SIZE]
    soft += [dict(kind='slash', label=item['label'], box=at(item)) for item in items if SLASH_DIVISION.search(item['label'])]
    if len(headline) > HEADLINE_LIMIT:
        soft.append(dict(kind='headline', label=headline, chars=len(headline)))
    return dict(overlaps=overlaps, clipped=clipped, crossed=crossed, labels=len(items),
                words=sum(counts) + len(headline.split()), longest=max(counts, default=0),
                headlineChars=len(headline), longHeadline=len(headline) > HEADLINE_LIMIT,
                slashDivisions=[item['label'] for item in items if SLASH_DIVISION.search(item['label'])],
                brokenValues=[item['label'] for item in items if BROKEN_VALUE.search(item['label'])],
                brokenMeasured=[dict(label=item['label'], box=at(item)) for item in items if BROKEN_VALUE.search(item['label'])],
                view=[left, top, *(view[2:] if len(view) == 4 else (width, height))],
                places=[[item['label'], at(item)] for item in boxed],
                outside=[item['label'] for item in boxed if leaves(item['box'])], joined=joined,
                outsideMeasured=[measured(item) for item in boxed if leaves(item['box'])], soft=soft,
                shrunk=[item['label'] for item in items if item.get('shrunk')])


def audit_command(command):
    """Audit one top-level vector panel command; other kinds return None."""
    if not isinstance(command, dict) or command.get('kind') != 'vector':
        return None
    from vector_panel import vector
    return audit(vector(command), str(command.get('headline', '')))


RETRY_REQUEST = ('The machine check found the defects listed in recent. Correct them and send the complete figure again. '
                 'Keep the parts that work.')


def hard_defects(command=None, rejection=None):
    """The defects that justify one more draw, each as a sentence the drawer can act on.

    A rejected command has no figure. A drawn command is checked for a printed NaN and for a
    label that still crosses its frame after the renderer's repairs.
    """
    if rejection is not None:
        reason = ' '.join(str(rejection).split())[:300]
        return ['The renderer could not draw the program, so there is no figure. Reason: ' + reason]
    return [item['message'] for item in _hard(audit_command(command) or {})]


def _hard(found):
    quoted = lambda label: '"' + ' '.join(label.split())[:90] + '"'
    seen, defects = set(), []
    for item in found.get('brokenMeasured', []):
        if item['label'] not in seen:
            seen.add(item['label'])
            defects.append(dict(level='hard', kind='value', labels=[item['label']], box=item['box'], message='The label ' + quoted(item['label'])
                                + ' shows a value that the program did not compute. Compute the value and write the number.'))
    seen = set()
    for item in found.get('outsideMeasured', []):
        if item['label'] in seen:
            continue
        seen.add(item['label'])
        crossed = ' and '.join(f'the {edge} border by {amount} units' for edge, amount in item['past'].items())
        text = (f"The label {quoted(item['label'])} is {item['width']} units wide and {item['height']} units high. "
                f"Its frame is {item['frameWidth']} units wide and {item['frameHeight']} units high. The label crosses {crossed}.")
        if item['room'] and item['room'] < item['width']:
            keep = max(1, int(len(' '.join(item['label'].split())) * item['room'] / item['width']))
            text += (f" From where the label starts, the frame has room for {item['room']} units, about {keep} characters at this size. "
                     'Make the text that short, or put it on two lines inside the frame.')
        else:
            text += ' Move the label inside the frame, or give the frame the room.'
        defects.append(dict(level='hard', kind='outside', labels=[item['label']], box=item['box'], message=text))
    return defects


SOFT_LIMIT = 8   # A long list hides the defects that matter; the rest are counted.


def soft_defects(command=None, found=None):
    """The defects that leave a readable figure, each as a sentence with its measurements.

    These do not fail a figure. The drawer gets them so that it can adjust the figure in the same retry.
    FOUND is an audit result, for a caller that has one already.
    """
    defects = _soft(found if found is not None else audit_command(command) or {})
    messages = [item['message'] for item in defects[:SOFT_LIMIT]]
    if len(defects) > SOFT_LIMIT:
        messages.append(f'{len(defects) - SOFT_LIMIT} more defects of these kinds are in the figure.')
    return messages


def _soft(found):
    quoted = lambda label: '"' + ' '.join(label.split())[:70] + '"'
    edges = lambda past: ' and '.join(f'the {edge} edge of its drawing area by {amount} units' for edge, amount in past.items())
    outside = set(found.get('outside', []))
    defects = {}
    for item in found.get('soft', []):
        kind, label = item['kind'], quoted(item.get('label', ''))
        pair = ' and '.join(quoted(l) for l in item.get('labels', []))
        if item.get('label') in outside and kind in ('clipped', 'shrunk'):
            continue   # The hard message already gives this label's measurements.
        message = dict(
            overlap=lambda: f"The labels {pair} overlap by {item['across']} units across and {item['down']} units down. Move one of them clear of the other.",
            joined=lambda: f"The labels {pair} are on one line with a gap of {item['gap']} units. Leave 8 units or more between them.",
            clipped=lambda: f"The label {label} is cut off. It passes {edges(item['past'])}. Move it inside or make it shorter.",
            crossed=lambda: f"A line or curve passes through the label {label}. Move the label off the line.",
            shrunk=lambda: (f"The formula {label} is {item['width']} units wide and {item['height']} units high at its size. That was too wide for its "
                            f"frame, so the renderer drew it at {item['percent']}% of its size. Give the formula that room and keep its size."),
            small=lambda: f"The phrase {label} is at size {item['size']:g}. Write a phrase at size {READING_SIZE} or larger.",
            slash=lambda: f"The label {label} writes a division with a slash. Typeset it as a fraction.",
            headline=lambda: f"The headline has {item['chars']} characters. One line holds {HEADLINE_LIMIT}. Make it shorter.")[kind]()
        # Two marks with one sentence are one defect to the drawer; the first one's place stands for both.
        defects.setdefault(message, dict(level='soft', kind=kind, labels=item.get('labels') or [item.get('label', '')],
                                         box=item.get('box'), message=message))
    return list(defects.values())


def report(command=None, found=None):
    """Every defect the check finds in one figure, hard ones first, each with the place it concerns.

    Each entry has level ('hard' or 'soft'), kind, labels, message (the sentence the drawer gets) and
    box, the canvas rectangle [x0, y0, x1, y1] around the labels. A long headline has no box in the
    canvas. The result also gives the canvas view and the box of every label, so that a later draw of
    the same figure can be searched for the same labels.
    """
    found = found if found is not None else audit_command(command)
    if not found:
        return None
    return dict(defects=_hard(found) + _soft(found), view=found['view'], places=found['places'])
