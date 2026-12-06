"""Determine ownership on an integer ring before and after a single membership change."""
from bisect import bisect_left
import math

import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, Rectangle


def ownership_change(panel):
    size = panel['size']
    if type(size) is not int or not 2 <= size <= 65536:
        raise ValueError('Ring size must be an integer from 2 to 65536.')

    def position(pos):
        if type(pos) is not int or not 0 <= pos < size:
            raise ValueError('Positions must be integers inside the ring.')
        return pos

    nodes = panel['nodes']
    if not isinstance(nodes, list) or not 1 <= len(nodes) <= 9:
        raise ValueError('Supply 1 to 9 initial node positions.')
    before = sorted(position(pos) for pos in nodes)
    if len(set(before)) != len(before):
        raise ValueError('Initial node positions must be distinct.')
    if ('join' in panel) == ('leave' in panel):
        raise ValueError('Specify one joining or departing node.')
    joins = 'join' in panel
    end = position(panel['join' if joins else 'leave'])
    if joins and end in before or not joins and (end not in before or len(before) == 1):
        raise ValueError('The change must leave a nonempty set of distinct nodes.')
    after = sorted([*before, end]) if joins else [pos for pos in before if pos != end]
    together = after if joins else before
    start = together[together.index(end) - 1]
    count = (end - start) % size

    def owner(pos, active):
        return active[bisect_left(active, pos) % len(active)]

    requested = panel.get('keys', [])
    if not isinstance(requested, list) or len(requested) > 4:
        raise ValueError('Supply at most four record positions.')
    keys = list(dict.fromkeys(position(pos) for pos in requested))
    # Endpoint probes expose the inclusion convention. Always show both outcomes.
    for sample in [end, start]:
        moved = owner(sample, before) != owner(sample, after)
        if not any((owner(pos, before) != owner(pos, after)) == moved for pos in keys):
            keys.append(sample)
    return dict(size=size, joins=joins, start=start, end=end, count=count, nodes=together,
                source=owner(end, before), destination=owner(end, after),
                rows=[(pos, owner(pos, before), owner(pos, after)) for pos in keys])


def successor(ax, panel):
    from figures import INK, MUTED, LINE, tone
    d = ownership_change(panel)
    size, start, end = d['size'], d['start'], d['end']
    blue = tone('blue')[1]
    pale = tone('blue')[0]
    ax.set(xlim=(0, 12), ylim=(0, 6.1), aspect='equal')
    ax.axis('off')

    def label(x, y, content, fs=12, color=INK, align='left', weight='semibold'):
        ax.text(x, y, content, ha=align, va='center', fontsize=fs, color=color, weight=weight)

    cx, cy, r = 2.72, 3.12, 1.53

    def point(pos, radius=r):
        theta = 2 * math.pi * pos / size
        return cx + radius * math.sin(theta), cy + radius * math.cos(theta)

    action = 'joins' if d['joins'] else 'leaves'
    label(.12, 5.80, f"Node {end} {action}", 17)
    label(6.02, 5.80, 'Which Records Move?', 17)
    ax.add_patch(Circle((cx, cy), r, fill=False, lw=5, edgecolor=LINE))
    for pos in range(size) if size <= 80 else ():
        a, b = point(pos, r-.12), point(pos, r-.06)
        ax.plot([a[0], b[0]], [a[1], b[1]], lw=.7, color=MUTED)
    arc = np.array([point(pos) for pos in np.linspace(start, start+d['count'], 257)])
    ax.plot(*arc.T, color=blue, lw=5, solid_capstyle='butt')
    mid = start + .5*d['count']
    # Tangent arrow is useful even when the highlighted arc straddles zero.
    a, b = point(mid-.018*size), point(mid+.018*size)
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle='-|>', mutation_scale=24,
                                 lw=2, color=blue, shrinkA=0, shrinkB=0))
    label(cx, cy+.22, str(size), 24, align='center')
    label(cx, cy-.15, 'hash positions', 11, MUTED, 'center')
    # Leaders make crowded neighbours readable without displacing their actual markers.
    for side in (-1, 1):
        labels = []
        for pos in d['nodes']:
            x, y = point(pos)
            if (1 if x >= cx-1e-8 else -1) == side:
                labels.append((y, pos))
        labels.sort()
        ys = []
        for y, _ in labels:
            ys.append(max(y, ys[-1]+.32) if ys else y)
        for j in reversed(range(len(ys))):
            ys[j] = min(ys[j], ys[j+1]-.32 if j+1<len(ys) else 5.15)
        for (_, pos), y in zip(labels, ys):
            x0, y0 = point(pos)
            x1, y1 = point(pos, r+.15)
            x2 = cx+side*1.94
            color = blue if pos in (start, end) else MUTED
            ax.plot([x0, x1, x2], [y0, y1, y], color=color, lw=.85)
            ax.plot(x0, y0, 'D' if pos==end else 'o', mfc=blue if pos==end else 'white',
                    mec=color, mew=1.7, ms=8 if pos==end else 7)
            label(x2+side*.06, y, str(pos), 11, color, 'left' if side>0 else 'right')
    label(cx, .72, 'Clockwise to the first node', 12, align='center')
    label(cx, .37, 'A record at a node uses that node.', 11, MUTED, 'center')
    label(6.02, 5.24, f"Node {d['source']}  →  Node {d['destination']}", 16, blue)
    if start > end:
        interval = f"After {start}, through 0 to {end}" if end else f"After {start}, through 0"
    else:
        interval = f"After {start}, through {end}"
    label(6.02, 4.79, interval, 12, blue)
    label(6.02, 4.37, f"{d['count']} of {size} positions change owner.", 12)
    xcols = [6.05, 7.85, 9.40, 10.94]
    for x, word in zip(xcols, ['Hash', 'Before', 'After', '']):
        label(x, 3.65, word, 11, MUTED)
    for i, (pos, old, new) in enumerate(d['rows']):
        y = 3.18 - i*.47
        color = blue if old != new else MUTED
        if old != new:
            ax.add_patch(Rectangle((5.90,y-.21),6.0,.43,fc=pale,ec='none'))
        for x, word in zip(xcols,[str(pos),f'Node {old}',f'Node {new}','moves' if old!=new else 'stays']):
            label(x, y, word, 12, color)
