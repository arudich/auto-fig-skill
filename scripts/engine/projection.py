"""Resolve a planar vector along a chosen direction and its perpendicular."""
import numpy as np
from textwrap import fill


def components(axis, vector):
    axis, vector = np.asarray(axis, dtype=float), np.asarray(vector, dtype=float)
    length = np.hypot(*axis)
    if length == 0:
        raise ValueError('Projection needs a nonzero axis.')
    tangent = axis / length
    normal = np.array([-tangent[1], tangent[0]])
    return tangent, normal, float(vector @ tangent), float(vector @ normal)


def projection(ax, panel):
    from figures import INK, LINE, MUTED, items, point, tone, words
    along = words(panel.get('along', 'Along axis'), 22)
    across = words(panel.get('across', 'Across axis'), 22)
    unit = words(panel.get('unit', ''), 10)
    teal, purple = tone('teal')[1], tone('purple')[1]
    cases = []
    points = [np.zeros(2)]
    for case in items(panel['cases'], 2):
        vector = np.asarray(point(case['vector']))
        axis = point(case['axis'])
        tangent, normal, a, b = components(axis, vector)
        foot = a * tangent
        points.extend((vector, foot))
        cases.append((words(case['label'], 48), vector, axis, tangent, normal, a, b, foot))

    low, high = np.min(points, axis=0), np.max(points, axis=0)
    center = (high + low) / 2
    width = max(high - low) or 1.
    radius = width * .65
    ax.axis('off')
    n = len(cases)
    for i, (label, vector, axis, tangent, normal, a, b, foot) in enumerate(cases):
        x = (i + .5) / n
        ax.text(x, .99, fill(label, 30), ha='center', va='top', weight='bold',
                fontsize=13, color=INK, transform=ax.transAxes)
        chart = ax.inset_axes([i/n+.014, .22, 1/n-.028, .61])
        chart.set(xlim=(center[0]-radius, center[0]+radius),
                  ylim=(center[1]-radius, center[1]+radius), aspect='equal')
        chart.axis('off')
        extent = np.linalg.norm(center) + 2*radius
        chart.plot(*np.stack((-extent*tangent, extent*tangent)).T, '--', color=LINE, lw=1.1)
        for start, end, color in [(np.zeros(2), vector, INK), (np.zeros(2), foot, teal), (foot, vector, purple)]:
            if np.linalg.norm(end-start) > width*1e-10:
                chart.annotate('', end, start, arrowprops=dict(arrowstyle='-|>', color=color,
                               lw=2.5, mutation_scale=14, shrinkA=0, shrinkB=0))
        corner = min(.065*radius, abs(a)/3, abs(b)/3)
        if corner > 0:
            u = -np.sign(a)*corner*tangent
            v = np.sign(b)*corner*normal
            chart.plot(*np.stack((foot+u, foot+u+v, foot+v)).T, color=MUTED, lw=1)
        chart.scatter(0, 0, s=12, color=INK, zorder=5)
        ax.text(x, .81, f'Axis ({axis[0]:g}, {axis[1]:g})    ·    Vector ({vector[0]:g}, {vector[1]:g})',
                ha='center', va='bottom', fontsize=10, color=MUTED, transform=ax.transAxes)
        for y, caption, value, color in [(.16, along, a, teal), (.05, across, b, purple)]:
            value = 0 if abs(value) < width*1e-12 else value
            ax.text(x, y, f'{caption}    {value:.3g} {unit}'.rstrip(), ha='center', va='center',
                    fontsize=12, weight='bold', color=color, transform=ax.transAxes)
