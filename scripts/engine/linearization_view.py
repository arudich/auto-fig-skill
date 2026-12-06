"""Compare local linear predictions against one target on a shared outcome axis."""
import numpy as np
from curves import values_at


def linearization(ax,p):
    from figures import INK, LINE, MUTED, items, number, point, tone, words
    lo,hi=point(p['domain'])
    starts=np.array([number(x) for x in items(p['at'],2)])
    target=number(p.get('target',0))
    expr=p['expr']
    axis=words(p.get('x','x'),24)
    if hi<=lo or np.any((starts<=lo)|(starts>=hi)):
        raise ValueError('Choose interior linearization points in an increasing domain.')
    if len(set(starts))!=len(starts):
        raise ValueError('Choose distinct starting points.')
    vals=values_at(expr,starts)
    local_step=np.cbrt(np.finfo(float).eps)*np.maximum(1,np.abs(starts))
    h=np.minimum(np.minimum((hi-lo)*1e-6,local_step),np.minimum(starts-lo,hi-starts)/2)
    if np.any(starts+h==starts) or np.any(starts-h==starts):
        raise ValueError('Starting points are too close to the endpoints to estimate a slope.')
    left=(vals-values_at(expr,starts-h))/h
    right=(values_at(expr,starts+h)-vals)/h
    mismatch=abs(left-right)
    if np.any(mismatch>1e-4*np.maximum(1,np.maximum(abs(left),abs(right)))):
        # Curvature shrinks the mismatch as the interval narrows. A corner preserves it.
        mid_left=(vals-values_at(expr,starts-h/2))/(h/2)
        mid_right=(values_at(expr,starts+h/2)-vals)/(h/2)
        if np.any((mismatch>1e-4*np.maximum(1,abs(left)+abs(right))) &
                  (abs(mid_left-mid_right)>.8*mismatch)):
            raise ValueError('Choose smooth points for the local tangent.')
    slopes=(left+right)/2
    colors=[tone(t)[1] for t in ('teal','orange')]
    half=(hi-lo)*.19
    grids=[np.linspace(max(lo,x-half),min(hi,x+half),513) for x in starts]
    curves=[values_at(expr,xs) for xs in grids]
    vmin=min(target,min(v.min() for v in curves))
    vmax=max(target,max(v.max() for v in curves))
    pad=(vmax-vmin)*.12 or 1
    hits=[]
    n=len(starts)
    for i,(x,y,m,xs,ys) in enumerate(zip(starts,vals,slopes,grids,curves)):
        tag='AB'[i]
        chart=ax.inset_axes([.085+i*.49,.54,.87 if n==1 else .385,.31])
        color=colors[i]
        chart.set_title(f'{tag}   {axis} = {x:g}    ·    slope {m:.3g}',fontsize=12,
                        color=color,weight='bold',loc='left',pad=6)
        chart.axhline(target,color=MUTED,lw=1,ls=':')
        chart.plot(xs,ys,color=INK,lw=2)
        chart.plot(xs,y+m*(xs-x),color=color,lw=2,ls='--')
        chart.scatter(x,y,color=color,s=26,zorder=4)
        chart.set(xlim=(x-half,x+half),ylim=(vmin-pad,vmax+pad))
        chart.spines[['top','right']].set_visible(False)
        chart.tick_params(labelsize=9,colors=MUTED)
        if i==0:
            chart.set_ylabel('f(x)',fontsize=10)
        hits.append(x if y==target else None if m==0 else x+(target-y)/m)

    ax.text(.5,.98,f'f(x) = {expr}    ·    dashed tangent    ·    dotted target {target:g}',
            transform=ax.transAxes,ha='center',va='center',color=INK,fontsize=10,weight='bold')
    extent=[*starts,*(v for v in hits if v is not None)]
    edge=(max(extent)-min(extent))*.08 or half
    ruler=ax.inset_axes([.14,.12,.79,.19])
    ruler.set_xlim(min(extent)-edge,max(extent)+edge)
    ruler.set_ylim(-.48,n-.5)
    ruler.set_yticks(range(n),list('AB'[:n])[::-1])
    ruler.set_xlabel(axis+'   ·   same scale for both steps' if n==2 else axis,fontsize=10)
    ruler.set_title('From each starting point to its predicted crossing',loc='left',
                    fontsize=12,color=INK,weight='bold',pad=10)
    ruler.spines[['top','left','right']].set_visible(False)
    ruler.tick_params(length=0,labelsize=9,colors=MUTED)
    for i,(x,hit) in enumerate(zip(starts,hits)):
        row=n-i-1
        color=colors[i]
        ruler.axhline(row,color=LINE,lw=1,zorder=0)
        ruler.scatter(x,row,s=38,facecolor='white',edgecolor=color,zorder=3)
        if hit is None:
            label='Horizontal tangent · no crossing'
        else:
            ruler.plot([x,hit],[row,row],color=color,lw=2.5)
            ruler.scatter(hit,row,marker='>' if hit>x else '<' if hit<x else 'D',color=color,s=40,zorder=4)
            label=f'{x:g} → {hit:.4g}    (Δ {hit-x:+.4g})'
        ruler.text(.99,row+.14,label,transform=ruler.get_yaxis_transform(),ha='right',va='bottom',
                   fontsize=9,weight='bold',color=color)
    ax.axis('off')
