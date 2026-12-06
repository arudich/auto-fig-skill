"""Explain a real-valued sliding inner product using two comparable windows."""
import numpy as np
from matplotlib.ticker import MaxNLocator


def calculate(signal, weights, normalization):
    from figures import items, number
    signal = np.array([number(x) for x in items(signal, 2048, 3)])
    weights = np.array([number(w) for w in items(weights, 128, 2)])
    if len(weights) >= len(signal):
        raise ValueError('A comparison needs at least two complete windows.')
    if normalization not in ('none', 'energy'):
        raise ValueError('Choose none or energy for normalization.')
    divisor = np.dot(weights, weights) if normalization=='energy' else 1.
    if divisor == 0:
        raise ValueError('Energy normalization needs nonzero weights.')
    scores = np.correlate(signal, weights, 'valid') / divisor
    if not np.isfinite(scores).all():
        raise ValueError('The normalized score exceeds the supported range.')
    return signal, weights, scores, divisor


def window_product(ax, panel):
    from figures import INK, MUTED, tone
    mode = panel.get('normalization', 'none')
    signal, weights, scores, divisor = calculate(panel['signal'],panel['weights'],mode)
    n, width = len(signal), len(weights)
    best = int(np.argmax(scores))
    other = panel.get('compareAt')
    if other is None:
        # Prefer a disjoint window near the median response when one is available.
        valid = np.flatnonzero(abs(np.arange(len(scores))-best)>=width)
        if not len(valid):
            valid = np.flatnonzero(np.arange(len(scores))!=best)
        other = int(valid[np.argmin(abs(scores[valid]-np.median(scores)))])
    if type(other) is not int or not 0<=other<len(scores) or other==best:
        raise ValueError('Choose a different complete window from the maximum.')
    ax.set_axis_off()
    colors = [tone('purple')[1], tone('teal')[1]]
    starts = [other,best]
    def label(x,y,text,size=13,color=INK,weight='bold',ha='left'):
        ax.text(x,y,text,transform=ax.transAxes,va='center',ha=ha,fontsize=size,color=color,weight=weight)
    def chart(box):
        a = ax.inset_axes(box)
        a.spines[['left','top','right']].set_visible(False)
        a.spines['bottom'].set_color('#a6b6be')
        a.tick_params(length=2,labelsize=9,colors=MUTED,pad=3)
        a.yaxis.set_major_locator(MaxNLocator(nbins=3))
        return a
    label(.054,.965,'Slide the Same Weights Across the Signal',17)
    top = chart([.075,.75,.88,.15])
    top.plot(np.arange(n),signal,color='#345a7b',lw=1.7)
    top.set_xlim(-.5,n-.5)
    top.set_ylabel('Input',color=INK)
    top.xaxis.set_major_locator(MaxNLocator(nbins=8,integer=True))
    for start,color in zip(starts,colors):
        top.axvspan(start-.5,start+width-.5,color=color,alpha=.13,lw=0)
        top.axvline(start,color=color,lw=1.8)
    label(.054,.665,'Multiply Corresponding Samples and Weights',17)
    for x, style, color, caption in ((.075,'-', '#345a7b','Input samples'),(.36,'--','#b65c25','Weights')):
        ax.plot([x,x+.043],[.621,.621],transform=ax.transAxes,ls=style,color=color,lw=2)
        label(x+.052,.621,caption,11,MUTED)
    label(.63,.621,'Bars show signed contributions',11,MUTED)
    windows=[signal[s:s+width] for s in starts]
    products=[w*weights/divisor for w in windows]
    source_range=np.r_[windows[0],windows[1],weights,0]
    bar_range=np.r_[products[0],products[1],0]
    def limits(values):
        lo,hi=values.min(),values.max()
        pad=(hi-lo)*.1 or .1
        return lo-pad,hi+pad
    for col,(start,window,terms,color) in enumerate(zip(starts,windows,products,colors)):
        left=.075+col*.465
        label(left,.559,f'Window Starting at {start}',14,color)
        a=chart([left,.394,.40,.13])
        a.plot(window,'o-',color='#345a7b',ms=3 if width<=32 else 0,lw=1.4)
        a.plot(weights,ls='--',color='#b65c25',lw=2)
        a.set(xlim=(-.7,width-.3),ylim=limits(source_range),xticks=[])
        b=chart([left,.298,.40,.063])
        b.bar(np.arange(width),terms,width=.74,color=color)
        b.axhline(0,color=MUTED,lw=.7)
        b.set(xlim=a.get_xlim(),ylim=limits(bar_range),xticks=[],yticks=[])
        label(left,.258,f'Sum of bars  =  {scores[start]:.3g}',13,color)
    label(.054,.181,'Score at Every Possible Start',17)
    bottom=chart([.075,.036,.88,.105])
    bottom.plot(scores,color='#345a7b',lw=1.6)
    bottom.set_xlim(top.get_xlim())
    bottom.set_xticks([s for s in top.get_xticks() if 0<=s<n])
    bottom.set_ylabel('Score',color=INK)
    for start,color in zip(starts,colors):
        bottom.scatter(start,scores[start],s=48,color=color,zorder=4)
    label(.95,.181,f'Maximum at start {best}  ·  {scores[best]:.3g}',13,colors[1],ha='right')
