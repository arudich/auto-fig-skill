"""Show how interval width determines the result of a uniform draw."""
from bisect import bisect_right
from fractions import Fraction
from itertools import accumulate
from textwrap import fill

from matplotlib.patches import Rectangle


def weighted_intervals(panel):
    from figures import items, number, words
    bins = items(panel['bins'], 8, 2)
    names = [words(b['label'], 26) for b in bins]
    weights = [Fraction(str(number(b['weight']))) for b in bins]
    draw = Fraction(str(number(panel['draw'])))
    if min(weights) < 0 or not sum(weights) or not 0 <= draw < 1:
        raise ValueError('Use nonnegative weights with positive total and a draw in [0, 1).')
    total = sum(weights)
    cuts = [Fraction(0), *accumulate(w / total for w in weights)]
    chosen = bisect_right(cuts, draw) - 1
    return names, cuts, draw, chosen


def coordinate(value):
    # The draw entered by the user is a finite decimal. Preserve its precision.
    text = str(float(value))
    if Fraction(text) == value:
        return text.removesuffix('.0')
    exact=str(value)
    return exact if len(exact)<=12 else f'≈{float(value):.6g}'


def sampling_headline(panel):
    names, _, draw, chosen = weighted_intervals(panel)
    return f'Inverse Transform Sampling · {coordinate(draw)} → {names[chosen]}'


def partition(ax, panel):
    from figures import INK, MUTED, LINE, tone
    names, cuts, draw, chosen = weighted_intervals(panel)
    blue_fill, blue = tone('blue')
    ax.set(xlim=(-.47, 1.05), ylim=(-.78, len(names)+1))
    ax.axis('off')
    def label(x, y, value, color=INK, **opts):
        ax.text(x, y, value, color=color, va='center', weight='bold', **opts)
    layout = panel.get('layout','steps')
    if layout not in ('strip','steps'):
        raise ValueError('Choose steps or strip for weighted intervals.')
    x = float(draw)
    # Use the row layout when narrow bins cannot hold their own two-line labels.
    if layout == 'strip' and all(float(b-a) >= max(.085,.014*len(name))
                                 for name,a,b in zip(names,cuts,cuts[1:])):
        ax.set(xlim=(-.04,1.04), ylim=(0,1))
        for i,(name,a,b) in enumerate(zip(names,cuts,cuts[1:])):
            active=i==chosen
            color=blue if active else INK
            ax.add_patch(Rectangle((float(a),.34),float(b-a),.30,
                                   facecolor=blue_fill if active else '#f3f5f6',edgecolor=MUTED,lw=1.2))
            center=float((a+b)/2)
            label(center,.54,name,color,ha='center',fontsize=13)
            label(center,.425,f'{float((b-a)*100):.3g}%',color,ha='center',fontsize=12)
        for cut in cuts:
            label(float(cut),.245,f'{float(cut):.3g}',MUTED,ha='center',fontsize=11)
        label(x,.87,f'Uniform draw  {coordinate(draw)}',blue,ha='right' if x>.8 else 'left' if x<.2 else 'center',fontsize=14)
        ax.annotate('',xy=(x,.643),xytext=(x,.80),
                    arrowprops=dict(arrowstyle='-|>',color=blue,lw=2))
        label(.5,.07,f'Draw {coordinate(draw)}  →  {names[chosen]}',blue,ha='center',fontsize=14)
        return
    header = len(names)-.05
    label(-.46, header, 'Outcome', fontsize=11)
    label(-.095, header, 'Chance', ha='right', fontsize=11)
    ax.plot([0,1], [header,header], color=MUTED, lw=1.4)
    for edge in [0,1]:
        ax.plot([edge,edge], [header-.08,header+.08], color=MUTED)
        label(edge, header+.26, str(edge), ha='center', fontsize=10)
    spaced_cuts=[]
    last_tick=0.
    for cut in cuts[1:-1]:
        pos=float(cut)
        if last_tick+.09<=pos<=.91:
            spaced_cuts.append(cut)
            last_tick=pos
    low, high = cuts[chosen:chosen+2]
    labeled={cuts[0],cuts[-1],*(c for c in spaced_cuts if Fraction(f'{float(c):.3g}')==c)}
    detail = low not in labeled or high not in labeled or low == draw
    for cut in spaced_cuts:
        if detail and cut in (low,high):
            continue
        pos=float(cut)
        label(pos,header+.26,f'{pos:.3g}',MUTED,ha='center',fontsize=10)
        ax.plot([pos,pos],[header-.055,header+.055],color=MUTED)
    if detail:
        # Point the labels away from one another even when both cuts occupy a few pixels.
        ax.plot([float(low),float(high)],[header,header],color=blue,lw=2.2)
        for edge,align,dx in ((low,'right',-.014),(high,'left',.014)):
            pos=float(edge)
            ax.plot([pos,pos],[header,header-.15],color=blue,lw=1.25)
            y=header-.38
            if align=='left' and pos>.92:
                align,dx,y='right',0,header-.65
            label(pos+dx,y,coordinate(edge),blue,ha=align,fontsize=10)
    label(x, header+.69, f'Uniform draw  {coordinate(draw)}', blue, ha='right' if x>.76 else 'left' if x<.24 else 'center', fontsize=13)
    for i, (name, a, b) in enumerate(zip(names,cuts,cuts[1:])):
        y = len(names)-i-1
        active = i == chosen
        color = blue if active else INK
        label(-.46, y, fill(name,18), color, fontsize=12)
        label(-.095, y, f'{float((b-a)*100):.3g}%', color, ha='right', fontsize=12)
        ax.add_patch(Rectangle((float(a),y-.19),float(b-a),.38,
                               facecolor=blue_fill if active else '#e0e5e9',
                               edgecolor=blue if active else MUTED, linewidth=1.3))
        if i+1<len(names):
            ax.plot([float(b),float(b)],[y-.20,y-.80],color=LINE,lw=1)
    y = len(names)-chosen-1
    ax.plot([x,x],[header+.10,y], color=blue, linestyle=':', lw=1.6)
    ax.scatter(x,y,s=42,facecolor=blue,edgecolor='white',zorder=3)
    result=f'Draw {coordinate(draw)}  →  {names[chosen]}'
    if detail and all('≈' not in coordinate(v) for v in (low,high)):
        result=f'{names[chosen]} when {coordinate(low)} ≤ draw < {coordinate(high)}'
    label(.5,-.57,result,blue,ha='center',fontsize=13)
