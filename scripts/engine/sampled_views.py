"""Paired views of a sampled rate and its signed integral."""
import numpy as np

from curves import SAMPLES, sample


def accumulation(ax, panel):
    from figures import INK, LINE, MUTED, number, point, tone, words
    xs,ys=sample(panel['expr'],point(panel['domain']))
    at=number(panel['at'])
    if not xs[0]<=at<=xs[-1]:
        raise ValueError('Accumulation marker must lie in the domain.')
    # Include the exact cutoff in the trapezoidal integral and both plots.
    x=np.unique(np.append(xs,at))
    rate=np.interp(x,xs,ys)
    total=np.concatenate(([0],np.cumsum(np.diff(x)*(rate[:-1]+rate[1:])/2)))
    at_index=np.searchsorted(x,at)
    unit=words(panel['x'],32)
    rate_label=words(panel['rate'],32)
    total_label=words(panel['total'],32)
    ax.axis('off')
    fill,edge=tone('teal')
    for i,(values,label) in enumerate([(rate,rate_label),(total,total_label)]):
        chart=ax.inset_axes([.075+.51*i,.21,.385,.63])
        chart.set_title(label,fontsize=13,weight='bold',color=INK,loc='left',pad=9)
        chart.set_xlabel(unit,fontsize=10,color=MUTED)
        chart.set_xlim(x[0],x[-1])
        chart.plot(x,values,color=edge if i else tone('blue')[1],lw=2.4)
        chart.vlines(at,0,values[at_index],linestyles='--',colors=edge,lw=1.3)
        if i==0:
            chart.fill_between(x[:at_index+1],0,values[:at_index+1],color=fill)
        else:
            chart.scatter(at,values[at_index],color=edge,zorder=3)
        chart.axhline(0,color=LINE,lw=.8,zorder=0)
        chart.spines[['top','right']].set_visible(False)
        chart.tick_params(labelsize=9,colors=MUTED)
    ax.text(.5,.54,'→',ha='center',va='center',fontsize=20,color=MUTED,transform=ax.transAxes)
    ax.text(.5,.015,f'Signed area to {at:g}   =   accumulated value {total[at_index]:.4g}',
            ha='center',va='center',weight='bold',color=edge,fontsize=12,transform=ax.transAxes)


def _shift_windows(ax, p, curve, times, offset, domain):
    """Compare two local changes with matched horizontal and vertical scales."""
    import re
    from curves import values_at
    from figures import INK, MUTED, tone, words
    _,expr=curve
    blue=tone('blue')[1]
    orange=tone('orange')[1]
    axis=words(p.get('x','Time'),32)
    unit=re.search(r'\(([^()]*)\)\s*$',axis)
    suffix=' '+unit[1] if unit else ''
    y_axis=words(p.get('y','Amplitude'),32)
    t=np.linspace(*domain,SAMPLES)
    wave=values_at(expr,t)
    ontime=values_at(expr,times)
    shifted=values_at(expr,times+offset)

    overview=ax.inset_axes([.10,.62,.86,.32])
    overview.plot(t,wave,color=blue,lw=2.1)
    overview.scatter(times,ontime,s=37,facecolor='white',edgecolor=blue,zorder=4)
    overview.scatter(times+offset,shifted,s=27,color=orange,marker='D',zorder=5)
    overview.set_ylabel(y_axis,fontsize=10)
    overview.set_xlabel(axis,fontsize=10,labelpad=1)
    overview.margins(x=.025,y=.16)
    overview.spines[['top','right']].set_visible(False)
    overview.tick_params(labelsize=9,colors=MUTED)
    # Labels share the top margin but keep their horizontal order for nearby events.
    tag_x=np.array([overview.transAxes.inverted().transform(overview.transData.transform((x,0)))[0] for x in times])
    if tag_x[1]-tag_x[0]<.12:
        center=np.clip(tag_x.mean(),.065,.935)
        tag_x=center+np.array([-.06,.06])
    for i,(x,y,tag) in enumerate(zip(times,ontime,tag_x)):
        overview.annotate('AB'[i],xy=(x,y),xytext=(tag,1.06),textcoords='axes fraction',
                          ha='center',weight='bold',fontsize=10,color=INK,
                          arrowprops=dict(arrowstyle='-',color=MUTED,lw=.8,shrinkB=4))

    # Subtract each on-time reading. Equal screen distances mean equal amplitude errors.
    elapsed=np.linspace(0,offset,129)
    changes=[values_at(expr,x+elapsed)-y for x,y in zip(times,ontime)]
    low=min(0,min(v.min() for v in changes))
    high=max(0,max(v.max() for v in changes))
    pad=(high-low)*.18 or .1
    errors=np.abs(shifted-ontime)
    order=np.argsort(errors)
    small,big=errors[order]
    if small>64*np.finfo(float).eps*max(np.max(np.abs(ontime)),big) and big>1.05*small:
        site='AB'[order[1]]
        ax.text(.5,.457,f'Same time shift   ·   {big/small:.3g}× larger change at {site}',
                transform=ax.transAxes,ha='center',va='center',fontsize=12,color=INK,weight='bold')
    for i,(x,change) in enumerate(zip(times,changes)):
        chart=ax.inset_axes([.11+i*.48,.14,.34,.23])
        chart.set_title(f'{"AB"[i]}   At {x:g}{suffix}',fontsize=11,weight='bold',loc='left',color=INK,pad=6)
        chart.axhline(0,color=MUTED,lw=.8)
        chart.plot(elapsed,change,color=blue,lw=2)
        chart.scatter(0,0,facecolor='white',edgecolor=blue,s=40,zorder=4)
        delta=shifted[i]-ontime[i]
        chart.vlines(offset,0,delta,colors=orange,lw=1.6,linestyles='--')
        chart.scatter(offset,delta,color=orange,marker='D',s=32,zorder=5)
        chart.set_xlim(-.08*offset,offset*1.09)
        chart.set_ylim(low-pad,high+pad)
        chart.set_xticks([0,offset],['On time',f'{offset:+g}{suffix}'])
        if i==0:
            chart.set_ylabel('Change',fontsize=10)
        chart.spines[['top','right']].set_visible(False)
        chart.tick_params(labelsize=9,colors=MUTED)
        chart.text(.5,-.53,f'{y_axis} change  {delta:+.4g}',transform=chart.transAxes,
                   color=orange,weight='bold',fontsize=11,ha='center')
    ax.axis('off')


def sampled(ax,p):
    """Draw analytic curves and evaluate observations at their actual sample times."""
    from figures import INK,MUTED,items,number,point,tone,words
    from curves import values_at
    lo,hi=point(p['domain'])
    if hi<=lo:
        raise ValueError('Sample domain must increase.')
    if ('period' in p)==('times' in p):
        raise ValueError('Choose a regular period or explicit times.')
    if 'times' in p:
        times=np.array([number(t) for t in items(p['times'],24)],dtype=float)
    else:
        period=number(p['period'])
        if period<=0 or (hi-lo)/period>=24:
            raise ValueError('Choose up to 24 regularly spaced observations.')
        times=lo+np.arange(int(np.floor((hi-lo)/period+1e-10))+1)*period
        times=np.minimum(times,hi)
    if np.any(np.diff(times)<=0) or min(times)<lo or max(times)>hi:
        raise ValueError('Sample times must increase within the domain.')
    if 'waveHz' in p:
        if 'series' in p or 'period' not in p:
            raise ValueError('A frequency replica needs a regular period and no explicit series.')
        freq=number(p['waveHz'])
        order=p.get('replicaOrder',1)
        if type(order) is not int or not 1<=order<=12 or freq<=0:
            raise ValueError('Supply a positive frequency and replica order 1–12.')
        replica=freq+order/period
        # A regular clock offset from zero must shift both oscillators' phases.
        series=[dict(label=f'{f:.5g} Hz',expr=f'cos(2*pi*{f!r}*(x-({float(lo)!r})))')
                for f in (freq,replica)]
    else:
        series=items(p['series'],2)
    offset=number(p.get('offset',0))
    if offset and (len(series)!=1 or min(times+offset)<lo or max(times+offset)>hi):
        raise ValueError('Offset samples need one curve and must stay inside the domain.')
    curves=[(words(s['label'],36),s['expr']) for s in series]
    if offset and len(times)==2:
        _shift_windows(ax,p,curves[0],times,offset,(lo,hi))
        return
    t=np.linspace(lo,hi,SAMPLES)
    samples=[]
    main=ax.inset_axes([.08,.43,.89,.47])
    lower=ax.inset_axes([.08,.15,.89,.17],sharex=main)
    for i,(name,expr) in enumerate(curves):
        color=tone(series[i].get('tone',('blue','teal')[i]))[1]
        vals=values_at(expr,times)
        samples.append(vals)
        main.plot(t,values_at(expr,t),color=color,lw=1.9,label=name)
        main.scatter(times,vals,s=64 if i==0 and len(curves)==2 else 23,
                     facecolors='white' if i==0 and len(curves)==2 else color,edgecolors=color,zorder=4+i)
    if offset:
        shifted=values_at(curves[0][1],times+offset)
        c=tone('orange')[1]
        main.scatter(times+offset,shifted,s=29,marker='D',color=c,label=f'Time offset {offset:+g}',zorder=5)
        for x,y,v in zip(times,samples[0],shifted):
            main.plot([x,x+offset],[y,v],color=c,lw=1)
        delta=shifted-samples[0]
        name='Shifted − nominal'
    elif len(curves)==2:
        delta=samples[1]-samples[0]
        name='Second − first'
    else:
        delta=samples[0]
        name='Sample value'
    lower.axhline(0,color=MUTED,lw=.85)
    lower.vlines(times,0,delta,color=tone('purple')[1])
    lower.scatter(times,delta,color=tone('purple')[1],s=18)
    magnitude=np.max(np.abs(delta))
    floating_noise=64*np.finfo(float).eps*max(np.max(np.abs(values)) for values in samples)
    if magnitude<=floating_noise:
        lower.set_ylim(-.1,.1)
        lower.set_yticks([0])
    if len(curves)==2:
        value='≈ 0' if 0<magnitude<=floating_noise else f'{magnitude:.3g}'
        name+='   ·   largest absolute sample difference '+value
    lower.set_title(name,loc='left',fontsize=10,weight='bold',pad=2,color=INK)
    axis=words(p.get('x','Time'),32)
    if 'period' in p:
        unit='Hz' if 'waveHz' in p or '(s)' in axis or 'second' in axis.casefold() else 'samples/unit'
        axis+=f'   ·   sampling rate {1/period:.5g} {unit}'
    lower.set_xlabel(axis,fontsize=10)
    main.set_ylabel(words(p.get('y','Amplitude'),32),fontsize=10)
    main.legend(loc='lower left',bbox_to_anchor=(0,1.005),borderaxespad=0,ncol=2,frameon=False,fontsize=9)
    main.tick_params(labelbottom=False)
    for chart in [main,lower]:
        chart.spines[['top','right']].set_visible(False)
        chart.set_xlim(lo,hi)
        chart.tick_params(labelsize=8,colors=MUTED)
    ax.axis('off')
