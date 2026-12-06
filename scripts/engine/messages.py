"""Visual encodings of finite ordered sets. All indexing is derived from the supplied data."""
from itertools import permutations
from math import cos, pi, sin

from matplotlib.patches import Circle


def candidates(panel):
    from figures import items, words
    if panel.get('ring'):
        _,_,window=cycle_window(panel['ring'])
        return window
    return [words(v,12) for v in items(panel['choices'],24)]


def code_rows(panel):
    from figures import items, words
    tokens = [words(v,12) for v in items(panel['tokens'],4,2)]
    choices = candidates(panel)
    if len(set(tokens)) != len(tokens) or len(set(choices)) != len(choices):
        raise ValueError('Symbols and candidates each need unique labels.')
    leads = items(panel.get('leads',tokens),len(tokens))
    if len(set(leads))!=len(leads) or any(v not in tokens for v in leads):
        raise ValueError('Each allowed lead must be a message symbol.')
    orders = [order for order in permutations(tokens) if order[0] in leads]
    if len(choices) > len(orders):
        raise ValueError('There are fewer available orders than candidates.')
    chosen = words(panel['send'],12)
    n = choices.index(chosen)
    order = orders[n]
    prefix = [words(v,12) for v in items(panel.get('prefix',[]),2,0)]
    return [
        dict(label='Candidates in agreed order',values=choices[:12],highlight=[n] if n<12 else []),
        *([dict(label='Candidates 13 onward',values=choices[12:],highlight=[n-12] if n>=12 else [])] if len(choices)>12 else []),
        dict(label='Order the symbols from first to last for the codebook',values=tokens),
        dict(label=f'Send candidate {n+1} of {len(choices)} · arrange the visible symbols',values=prefix+list(order)),
        dict(label=f'Read the order from the table · message {n+1} recovers the hidden value',values=[chosen],highlight=[0])
    ]


def message_table(ax,panel):
    from figures import INK, MUTED, TONES, text
    from matplotlib.patches import Rectangle
    rows=code_rows(panel)
    tokens=panel['tokens']
    choices=candidates(panel)
    selected=choices.index(panel['send'])
    orders=[order for order in permutations(tokens) if order[0] in panel.get('leads',tokens)]
    codes=[''.join(str(tokens.index(v)+1) for v in order) for order in orders]
    ax.axis('off')
    groups=(len(choices)+7)//8
    height=2.9+groups*1.02
    ax.set(xlim=(0,1),ylim=(0,height))
    text(ax,0,height-.16,'Rank the visible symbols',size=12,ha='left',weight='bold')
    for i,v in enumerate(tokens):
        text(ax,.33+i*.151,height-.16,f'{i+1}  {v}',size=14,ha='left',weight='bold',
             color='#a13340' if any(s in v for s in '♥♦') else INK)
    for i,v in enumerate(choices):
        x=.175+(i%8)*.101
        y=height-.46-(i//8)*1.02
        fill,edge=TONES['teal' if i==selected else 'neutral']
        if i%8==0:
            for offset,title in [(.15,'Choice'),(.46,'Hidden value'),(.77,'Slot order')]:
                text(ax,0,y-offset,title,ha='left',size=10,color=MUTED,weight='bold')
        ax.add_patch(Rectangle((x,y-.92),.097,.89,fc=fill,ec=edge if i==selected else 'none'))
        for offset,word,size in [(.15,str(i+1),9),(.46,v,13),(.77,codes[i],11)]:
            text(ax,x+.048,y-offset,word,size=size,weight='bold',
                 color='#a13340' if any(s in word for s in '♥♦') else edge)
    for y,name,caption,values,tone in [
        (1.33,'PLAYER',f'Send choice {selected+1}',rows[-2]['values'],'blue'),
        (.57,'ACCOMPLICE',f'Read {codes[selected]}  →  choice {selected+1}',[panel['send']],'teal')]:
        fill,edge=TONES[tone]
        ax.add_patch(Rectangle((0,y-.23),.19,.46,fc=edge,ec='none'))
        text(ax,.095,y,name,size=10,weight='bold',color='white')
        text(ax,.21,y,caption,size=12,weight='bold',ha='left')
        for i,v in enumerate(values):
            x=.56+i*.072
            ax.add_patch(Rectangle((x,y-.23),.067,.46,fc=fill,ec=edge,lw=.8))
            text(ax,x+.033,y,v,size=min(13,42/max(1,len(v))),weight='bold',
                 color='#a13340' if any(s in v for s in '♥♦') else INK)


def codebook(ax,panel):
    from figures import items
    from strips import strips
    setup=items(panel.get('setup',[]),8,0)
    proof=items(panel.get('proof',[]),3,0)
    sections=[]
    if setup:
        sections.append(('Choose the Hidden Value',len(setup),lambda axis:strips(axis,{'strips':setup})))
    if panel.get('ring'):
        sections.append(('Count the Candidate Window',4,lambda axis:cycle_detail(axis,panel)))
    sections.append(('Send and Read the Message',4+(len(candidates(panel))+7)//8,lambda axis:message_table(axis,panel)))
    if proof:
        sections.append(('Why a Choice Exists',len(proof),lambda axis:strips(axis,{'strips':proof})))
    units=sum(weight+.63 for _,weight,_ in sections)
    ax.axis('off')
    top=.99
    for title,weight,draw in sections:
        ax.figure.text(.04,top-.3/units,title,fontsize=15,weight='bold',color='#006657',va='center')
        top-=.63/units
        height=weight/units*.97
        draw(ax.figure.add_axes([.04,top-height,.92,height]))
        top-=height


def cycle_window(panel):
    from figures import items, words
    labels = [words(v,8) for v in items(panel['values'],32,3)]
    if len(set(labels))!=len(labels):
        raise ValueError('Cycle positions must have distinct labels.')
    start = labels.index(panel['after'])
    skip = items(panel.get('skip',[]),len(labels),0)
    count = panel['count']
    if type(count) is not int or not 1<=count<=len(labels)-1 or any(v not in labels for v in skip):
        raise ValueError('Check the cycle count and skipped labels.')
    ordered = labels[start+1:]+labels[:start]
    window = [v for v in ordered if v not in skip][:count]
    if len(window)!=count:
        raise ValueError('The cycle has too few available positions.')
    return labels,start,window


def cycle_detail(ax,panel):
    from figures import INK, MUTED, TONES, text
    ring=panel['ring']
    labels,_,_=cycle_window(ring)
    anchors=set(ring.get('skip',[]))|{ring['after'],panel['send']}
    if len(anchors)!=3:
        cycle(ax,ring)
        return
    ax.axis('off')
    left=ax.inset_axes([.02,0,.51,1])
    cycle(left,ring)
    rail=ax.inset_axes([.57,.1,.42,.8])
    rail.axis('off')
    rail.set(xlim=(0,1),ylim=(0,1))
    ordered=sorted(anchors,key=labels.index)
    text(rail,0,.95,'Three Positions on the Cycle',ha='left',size=12,weight='bold')
    for i,role in enumerate(('Low','Middle','High')):
        x=.03+i*.31
        text(rail,x,.78,role,ha='left',size=10,color=MUTED)
        text(rail,x,.65,ordered[i],ha='left',size=14,weight='bold',color=INK)
    text(rail,0,.44,'Clockwise Distance',ha='left',size=12,weight='bold')
    for i,a in enumerate(ordered):
        b=ordered[(i+1)%3]
        d=(labels.index(b)-labels.index(a))%len(labels)
        chosen=a==ring['after'] and b==panel['send']
        y=.30-i*.13
        text(rail,.03,y,f'{a}  →  {b}',ha='left',size=11,weight='bold')
        text(rail,.56,y,f'{d} steps',ha='left',size=11,weight='bold',
             color=TONES['teal'][1] if chosen else MUTED)


def cycle(ax,panel):
    from figures import INK, MUTED, TONES, text
    labels,start,window=cycle_window(panel)
    count=len(window)
    skip=panel.get('skip',[])
    ax.set(xlim=(-1.22,1.22),ylim=(-1.23,1.23),aspect='equal')
    ax.axis('off')
    ax.add_patch(Circle((0,0),1,fill=False,edgecolor=MUTED,lw=1.6))
    for i,v in enumerate(labels):
        theta=pi/2-2*pi*i/len(labels)
        x,y=cos(theta),sin(theta)
        selected=v in window
        fill,edge=TONES['orange' if i==start else 'teal' if selected else 'neutral']
        ax.add_patch(Circle((x,y),min(.14,2.5/len(labels)),fc=fill,ec=edge,lw=1.1))
        text(ax,x,y,v,size=10,weight='bold',color='#a13340' if any(s in v for s in '♥♦') else INK)
    text(ax,0,.17,'Start after '+labels[start],weight='bold',color=TONES['orange'][1],size=13)
    text(ax,0,-.05,f'Clockwise → next {count}',weight='bold',color=TONES['teal'][1],size=13)
    if skip:
        text(ax,0,-.28,'Skip '+', '.join(skip),size=11)
