"""Comparable states of a small directed network, with stable node positions."""
import numpy as np
from matplotlib.path import Path
from matplotlib.patches import FancyArrowPatch


def links(ax,p):
    from figures import INK,LINE,MUTED,items,words,tone
    nodes=[words(n,20) for n in items(p['nodes'],9,2)]
    if len(set(nodes))!=len(nodes):
        raise ValueError('Node names must be unique.')
    states=items(p['states'],3)
    sets=[]
    for state in states:
        absent=state.get('absent',[])
        if not isinstance(absent,list) or any(name not in nodes for name in absent):
            raise ValueError('Absent nodes must be listed in the global node order.')
        edges=set()
        for pair in items(state['edges'],18,0):
            a,b=items(pair,2,2)
            if a not in nodes or b not in nodes:
                raise ValueError('Edges must refer to listed nodes.')
            if a in absent or b in absent:
                raise ValueError('An absent node cannot have an edge.')
            edges.add((nodes.index(a),nodes.index(b)))
        sets.append(edges)
    n=len(nodes)
    for i,(state,edges) in enumerate(zip(states,sets)):
        prev=sets[max(i-1,0)]
        following=sets[min(i+1,len(sets)-1)]
        band=ax.inset_axes([0,1-(i+1)/len(sets),1,1/len(sets)])
        band.set(xlim=(-.65,n-.35),ylim=(-.32,1.3))
        band.axis('off')
        band.text(.005,.97,words(state['label'],60),transform=band.transAxes,va='top',
                  color=INK,weight='bold',fontsize=12)
        if edges-following:
            band.text(.995,.97,'Dashed · removed next',transform=band.transAxes,ha='right',va='top',
                      color=tone('orange')[1],weight='bold',fontsize=9)
        if edges-prev:
            band.text(.995,.83 if edges-following else .97,'Teal · added',transform=band.transAxes,ha='right',va='top',
                      color=tone('teal')[1],weight='bold',fontsize=9)
        for a,b in sorted(edges,key=lambda edge:-abs(edge[0]-edge[1])):
            fresh=(a,b) not in prev
            removed=(a,b) not in following
            color=tone('teal')[1] if fresh else tone('orange')[1] if removed else MUTED
            if a==b:
                vertices=[(a-.14,.12),(a-.58,.77),(a+.58,.77),(a+.14,.16)]
            else:
                # Nest arcs by span. Endpoint positions retain left/right direction.
                sign=np.sign(b-a)
                height=.24+.73*abs(b-a)/(n-1)
                x1=a+sign*.11;x2=b-sign*.11
                vertices=[(x1,.12),(x1,height*1.35),(x2,height*1.35),(x2,.15)]
            path=Path(vertices,[Path.MOVETO]+[Path.CURVE4]*3)
            band.add_patch(FancyArrowPatch(path=path,arrowstyle='-|>',mutation_scale=12,
                                          lw=2 if fresh or removed else 1.4,color=color,
                                          linestyle='--' if removed else '-'))
        values=state.get('values',{})
        if not isinstance(values,dict) or any(node not in nodes or node in state.get('absent',[]) for node in values):
            raise ValueError('State values must name listed nodes.')
        for j,name in enumerate(nodes):
            if name in state.get('absent',[]):
                continue
            band.text(j,.015,name,ha='center',va='center',fontsize=10.5,weight='bold',
                      color=INK,bbox=dict(boxstyle='round,pad=.3',facecolor='white',edgecolor=LINE))
            if name in values:
                band.text(j,-.245,words(values[name],12),ha='center',va='center',fontsize=10,
                          weight='bold',color=tone('blue')[1])
    ax.axis('off')
