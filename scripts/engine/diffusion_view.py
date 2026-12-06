"""Conservative synchronous exchange between equal-capacity nodes of a weighted graph."""
import math

import numpy as np


def simulate(panel):
    from figures import items, number, words
    edges = items(panel['edges'], 21)
    if 'rate' in panel:
        rate = number(panel['rate'])
        # Redundant matching values are harmless. A conflicting rate invalidates a shared-rate control.
        expanded = []
        for edge in edges:
            edge = items(edge,3,2)
            if len(edge)==3 and number(edge[2])!=rate:
                raise ValueError('An edge conflicts with the shared rate. Use pairs for a uniform experiment.')
            expanded.append([edge[0],edge[1],rate])
        edges = expanded
    if 'initial' in panel and 'pulse' in panel:
        raise ValueError('Choose explicit initial values or a single-node pulse.')
    if 'pulse' in panel:
        node, amount = items(panel['pulse'], 2, 2)
        raw = {}
        for edge in edges:
            a,b,_ = items(edge,3,3)
            raw[words(a,8)] = raw[words(b,8)] = 0
        if not isinstance(node,str) or node not in raw or number(amount)==0:
            raise ValueError('Place a nonzero pulse on a listed node.')
        raw[node] = amount
    else:
        raw = panel['initial']
    if not isinstance(raw, dict) or not 2 <= len(raw) <= 7:
        raise ValueError('Supply 2–7 initial node values.')
    names = [words(name, 8) for name in raw]
    if not all(names):
        raise ValueError('A node needs a label.')
    initial = np.array([number(value) for value in raw.values()], dtype=float)
    dt = number(panel.get('dt', 1))
    if dt <= 0:
        raise ValueError('Time step must be positive.')
    weights = np.zeros((len(names), len(names)))
    for edge in edges:
        a, b, rate = items(edge, 3, 3)
        rate = number(rate)
        if a not in names or b not in names or a == b or rate <= 0:
            raise ValueError('Use positive rates between two distinct, listed nodes.')
        i, j = names.index(a), names.index(b)
        if weights[i,j]:
            raise ValueError('Supply each undirected edge once.')
        weights[i,j] = weights[j,i] = rate
    degree = weights.sum(axis=1)
    if np.max(dt*degree) > 1 + 1e-12:
        raise ValueError('Reduce dt so the sum of outgoing fractions is at most one at every node.')
    laplacian = np.diag(degree) - weights
    spectrum, basis = np.linalg.eigh(laplacian)
    if spectrum[1] < 1e-12 * spectrum[-1]:
        raise ValueError('Use one connected network.')
    operator = np.eye(len(names)) - dt * laplacian
    # Read values at any tick in O(nodes), even for a very weak bridge.
    factors = np.clip(1 - dt*spectrum, -1, 1)
    factors[0] = 1.
    def states(ticks):
        ticks = np.atleast_1d(ticks)
        return (factors[None,:] ** ticks[:,None] * (basis.T @ initial)) @ basis.T
    slow = max(abs(factors[1:]))
    settles = slow < 1 - 1e-12
    horizon = (max(4, min(10000, math.ceil(math.log(.03)/math.log(slow))))
               if settles and slow > 0 else 6)
    ticks = np.union1d(np.arange(min(64, horizon)+1),
                      np.rint(np.linspace(0, horizon, min(horizon+1, 360))).astype(int))
    return names, initial, weights, dt, operator @ initial, ticks, states(ticks)


def weak_bridge_groups(weights, names):
    """Recognize a weak bridge or an unambiguous bridge between two cyclic regions."""
    edges = sorted((weights[i,j],i,j) for i in range(len(names)) for j in range(i) if weights[i,j])
    if len(edges) < 3:
        return None
    weak = edges[1][0] >= 3*edges[0][0]
    candidates = edges[:1] if weak else edges
    partitions = []
    for _,a,b in candidates:
        connected, pending = {a}, [a]
        while pending:
            i = pending.pop()
            for j in np.flatnonzero(weights[i]):
                if (i == a and j == b) or j in connected:
                    continue
                pending.append(j)
                connected.add(j)
        if b in connected or not 2 <= len(connected) <= len(names)-2:
            continue
        sides = [[i for i in range(len(names)) if (i in connected)==inside]
                 for inside in (0 in connected,0 not in connected)]
        # An ordinary chain also has bridges. Infer clusters from topology only
        # when there is a cycle on each side and the cut is unambiguous.
        if weak or all(np.count_nonzero(weights[np.ix_(g,g)])//2 >= len(g) for g in sides):
            partitions.append([[names[i] for i in group] for group in sides])
    return partitions[0] if len(partitions)==1 else None


def contrasts(groups, names, states):
    """Measure cluster separation and the largest internal spread in the same units."""
    from figures import items
    groups = [items(group, len(names), 1) for group in items(groups, 2, 2)]
    flat = [name for group in groups for name in group]
    if any(not isinstance(name, str) for name in flat) or sorted(flat) != sorted(names):
        raise ValueError('The two groups must partition the node names.')
    a, b = [[names.index(name) for name in group] for group in groups]
    inside = np.maximum(np.ptp(states[:,a],axis=1), np.ptp(states[:,b],axis=1))
    across = np.abs(np.mean(states[:,a],axis=1) - np.mean(states[:,b],axis=1))
    tolerance = 32*np.finfo(float).eps*np.max(np.abs(states))
    early = next((i for i, value in enumerate(inside) if i and value <= inside[0]/10 + tolerance), 1)
    return inside, across, early


def _layout(weights):
    n = len(weights)
    if n >= 3 and np.all(np.count_nonzero(weights,axis=1)==2):
        order = [0]
        while len(order)<n:
            order.append(next(int(j) for j in np.flatnonzero(weights[order[-1]]) if j not in order))
        theta = 2*np.pi*np.argsort(order)/n
        return np.column_stack([.5+.40*np.sin(theta),.52+.32*np.cos(theta)])
    laplacian = np.diag(weights.sum(axis=1)) - weights
    _, vectors = np.linalg.eigh(laplacian)
    x = vectors[:,1]
    if x[0] > x[-1]:
        x = -x
    # Linear paths read in edge order. Branches use a spectral embedding.
    if max((weights>0).sum(axis=1)) <= 2 and np.count_nonzero(weights)//2 == n-1:
        order = [next(i for i,row in enumerate(weights) if np.count_nonzero(row)==1)]
        while len(order)<n:
            order.append(next(int(j) for j in np.flatnonzero(weights[order[-1]]) if j not in order))
        x = np.argsort(order)
        y = np.zeros(n)
    else:
        y = vectors[:,2] if n>2 else np.zeros(n)
    def normalize(v, span):
        return span*(v - (np.max(v)+np.min(v))*.5)/max(float(np.ptp(v)),1e-9)
    xy = np.column_stack([normalize(x,.79), normalize(y,.55)])
    if min(np.linalg.norm(xy[i]-xy[j]) for i in range(n) for j in range(i)) < .19:
        angle = np.linspace(np.pi, -np.pi, n, endpoint=False)
        xy = np.column_stack([.40*np.cos(angle),.30*np.sin(angle)])
    return xy + [.5,.52]


def diffusion(ax, panel):
    from figures import INK, LINE, MUTED, words
    names, initial, weights, dt, first, ticks, history = simulate(panel)
    unit = words(panel.get('unit','steps'),12)
    quantity = words(panel.get('quantity','Level'),22)
    quantity = quantity[0].upper()+quantity[1:] if quantity else 'Level'
    colors = ['#355f97','#99511b','#146c5a','#72548e','#a12e36','#20788d','#685e31']
    ax.axis('off')
    def label(x,y,s,size=12,color=INK,weight='semibold',ha='left'):
        ax.text(x,y,s,transform=ax.transAxes,va='center',ha=ha,fontsize=size,color=color,weight=weight)
    def fmt(v):
        return f'{v:.4g}' if abs(v)>1e-9 else '0'
    partition = panel.get('groups', weak_bridge_groups(weights, names))
    if partition is not None:
        inside, across, early = contrasts(partition, names, history)
    grouped = partition is not None and min(map(len,partition)) > 1
    focus = int(np.argmax(np.abs(first-initial)))
    focused = panel.get('focus')
    step = 0
    if focused is not None:
        if focused not in names:
            raise ValueError('The focus must name a listed node.')
        focus = names.index(focused)
        # Only follow consecutive early ticks: a sparse sample cannot explain a single update.
        for i in range(min(len(ticks)-1, len(names))):
            if ticks[i+1] != i+1 or abs(history[i+1,focus]-history[i,focus])>1e-9:
                step=i
                break
    previous = history[step] if step else initial
    current = history[step+1] if step else first
    crossing = []
    xy = _layout(weights)
    if grouped:
        group_ids = [[names.index(n) for n in group] for group in partition]
        for side, group in enumerate(group_ids):
            other = group_ids[1-side]
            ordered = sorted(group,key=lambda i:-sum(weights[i,j] for j in other))
            angle = np.linspace(0,2*np.pi,len(group),endpoint=False)
            if side: angle=np.pi-angle
            for i, a in zip(ordered,angle):
                xy[i]=[.24+side*.52+.16*np.cos(a), .53+.31*np.sin(a)]
        crossing = [(i,j) for i in group_ids[0] for j in group_ids[1] if weights[i,j]]
    edges = [(i,j) for i in range(len(names)) for j in range(i) if weights[i,j]]
    transfers = []
    for i,j in edges:
        source,dest = (i,j) if previous[i]>previous[j] else (j,i)
        amount = (previous[source]-previous[dest])*dt*weights[i,j]
        if amount>1e-9:
            transfers.append((amount,source,dest))
    transfers.sort(reverse=True)
    label(.02,.965,'Where Exchange Begins' if not step else 'Before the Update',17)
    label(.54,.965,'After One Update',17)
    for left, tick, values, after in [(.015,step,previous,False),(.535,step+1,current,True)]:
        graph=ax.inset_axes([left,.59,.45,.275])
        graph.set(xlim=(-.045,1.045),ylim=(-.08,1.08))
        graph.axis('off')
        label(left+.005,.895,f'{fmt(tick*dt)} {unit}',13,MUTED)
        for i,j in edges:
            graph.plot(*xy[[i,j]].T,color='#95a6ad',lw=.8+3.2*weights[i,j]/weights.max(),zorder=1)
        if len(crossing)==1 and not after:
            i,j=crossing[0]
            graph.text(*((xy[i]+xy[j])*.5+[0,.16]),('Bridge' if np.all(weights[weights>0]==weights[i,j]) else fmt(weights[i,j])),ha='center',va='center',
                       weight='bold',color=MUTED,fontsize=11)
        if after:
            for amount,source,dest in transfers[:4]:
                delta=xy[dest]-xy[source]
                graph.annotate('',xy=xy[source]+.64*delta,xytext=xy[source]+.34*delta,
                               arrowprops=dict(arrowstyle='-|>',color=INK,lw=1.5,mutation_scale=14))
        for i,(x,y) in enumerate(xy):
            changed = after and abs(current[i]-previous[i])>1e-9
            graph.text(x,y,names[i]+'\n'+fmt(values[i]),color=colors[i],ha='center',va='center',
                       fontsize=11,weight='bold',linespacing=1.0,
                       bbox=dict(boxstyle='round,pad=.36',ec=colors[i],fc='#eaf2f5' if changed else 'white',lw=1.6))
    fractions = sorted({dt*weights[i,j] for i,j in edges})
    if len(fractions)==2:
        rate_key=f'Per step   ·   thick {fmt(fractions[1])} × gap   ·   thin {fmt(fractions[0])} × gap'
    elif len(fractions)==1:
        rate_key=f'Each link transfers {fmt(fractions[0])} × gap per step'
    else:
        rate_key='Thicker links exchange faster'
    label(.02,.56,rate_key,10,MUTED)
    relevant = [t for t in transfers if focus in t[1:]] if focused else transfers
    if relevant:
        amount,source,dest = relevant[0]
        # A concrete edge calculation connects the values on both drawings to the tick.
        label(.54,.56,f'{names[source]} → {names[dest]}    {fmt(previous[source]-previous[dest])} × '
              f'{fmt(weights[source,dest])} × {fmt(dt)} = {fmt(amount)}',12,INK)
    else:
        label(.54,.56,'Equal neighbors exchange zero',11,MUTED)
    if grouped:
        membership = '   |   '.join(' · '.join(g) for g in partition)
        label(.02,.49,'Two Rates of Equalization',17)
        label(.975,.49,membership,11,MUTED,ha='right')
    else:
        label(.02,.49,quantity+' Over Time',17)
        label(.975,.49,f'Same total    {fmt(initial.sum())}  →  {fmt(first.sum())}',12,ha='right')
    display = panel.get('view','snapshots' if step and not grouped else 'trends')
    if display not in ('trends','snapshots'):
        raise ValueError('Use trends or snapshots.')
    if display == 'snapshots':
        midpoint = early if grouped else 1
        sample_ids = [0,1,step+1] if step else list(dict.fromkeys([0,midpoint,len(ticks)-1]))
        order = [names.index(n) for part in partition for n in part] if grouped else list(range(len(names)))
        from matplotlib.patches import Rectangle
        lo, hi = min(initial), max(initial)
        for row,index in enumerate(sample_ids):
            y = .326 - row*.115
            label(.02,y,fmt(dt*ticks[index])+' '+unit,12)
            for col,j in enumerate(order):
                x = .18 + col*.75/max(len(order)-1,1)
                if not row:
                    label(x,.415,names[j],12,colors[j],ha='center')
                val=history[index,j]
                label(x,y,fmt(val),13,colors[j],ha='center')
                width=min(.09,.55/len(order))
                left=x-width/2
                for length,color in [(width,LINE),(width*(val-lo)/(hi-lo) if hi>lo else 0,colors[j])]:
                    ax.add_patch(Rectangle((left,y-.039),length,.009,transform=ax.transAxes,fc=color,ec='none'))
        if grouped:
            label(.025,.03,f'At {fmt(dt*ticks[midpoint])} {unit}',11)
            label(.24,.03,'Within-group gap   '+fmt(inside[midpoint]),11,colors[1])
            label(.66,.03,'Between means   '+fmt(across[midpoint]),11,colors[0])
        return
    plot = ax.inset_axes([.54 if grouped else .105,.205,.415 if grouped else .85,.235])
    zoom = ax.inset_axes([.105,.205,.33,.235],sharey=plot) if grouped else None
    groups=[]
    for i in range(len(names)):
        match=next((g for g in groups if np.allclose(history[:,i],history[:,g[0]],rtol=1e-9,atol=1e-9)),None)
        if match is None: groups.append([i])
        else: match.append(i)
    if grouped:
        for values, color, title in [(inside,colors[1],'Largest gap within a group'),
                                     (across,colors[0],'Gap between group means')]:
            for frame in [plot,zoom]:
                frame.plot(dt*ticks, values, color=color, lw=2.3, label=title)
                frame.plot(dt*ticks[early],values[early],'o',color=color,ms=5)
        last_early = min(ticks[-1],max(3,2*ticks[early]))
        if last_early<=12:
            for values,color in [(inside,colors[1]),(across,colors[0])]:
                zoom.plot(dt*ticks[:last_early+1],values[:last_early+1],'o',ms=4,color=color)
            zoom.set_xticks(dt*np.arange(0,last_early+1,max(1,(last_early+4)//5)))
        zoom.set_xlim(0,dt*last_early)
        zoom.set_xlabel('First steps ('+unit+')')
        zoom.set_ylabel('Difference')
        plot.tick_params(labelleft=False)
        label(.025,.045,f'At {fmt(dt*ticks[early])} {unit}',12)
        label(.24,.045,'Within   '+fmt(inside[0])+'  →  '+fmt(inside[early]),12,colors[1])
        label(.66,.045,'Between   '+fmt(across[0])+'  →  '+fmt(across[early]),12,colors[0])
    else:
        for g in groups:
            i=g[0]
            plot.plot(dt*ticks, history[:,i], color=colors[i], lw=2.2,
                      label=' / '.join(names[j] for j in g))
        plot.axhline(initial.mean(),color=MUTED,ls=(0,(2,3)),lw=1,label='Mean '+fmt(initial.mean()))
        label(.02,.045,'At the first update',12)
        for i, group in enumerate(groups):
            # Equal histories share one label, as in the trajectory key.
            j=group[0]
            x=.25+(i+.5)*.72/len(groups)
            label(x,.045,'/'.join(names[k] for k in group)+'  '+fmt(first[j]),11,colors[j],ha='center')
    for frame in ([zoom,plot] if grouped else [plot]):
        frame.spines[['top','right']].set_visible(False)
        frame.spines[['left','bottom']].set_color(LINE)
        frame.tick_params(colors=MUTED,labelsize=10)
        frame.grid(axis='y',color=LINE,alpha=.5)
    plot.set(xlim=(0,ticks[-1]*dt),ylabel=('' if grouped else quantity),
             xlabel=('Full interval' if grouped else 'Time')+' ('+unit+')')
    handles, labels = plot.get_legend_handles_labels()
    ax.legend(handles,labels,loc='center',bbox_to_anchor=(.52,.103),ncol=min(5,len(labels)),frameon=False,
              fontsize=10,handlelength=1.35,columnspacing=1)
