"""Derive the changed parent pointers from a find, with both trees at fixed positions."""
import math

import numpy as np

from matplotlib.patches import FancyArrowPatch


def compress(panel):
    from figures import words
    parents=panel['parents']
    if not isinstance(parents,dict) or not 1<=len(parents)<=10:
        raise ValueError('Give 1–10 parent pointers, including a self-parent for each root.')
    for node,parent in parents.items():
        words(node,8)
        if not isinstance(parent,str) or parent not in parents:
            raise ValueError('Each parent must also be a listed node.')
    start=panel['find']
    if not isinstance(start,str) or start not in parents:
        raise ValueError('Find must start at a listed node.')
    def path(p,node):
        seen=[node]
        while p[node]!=node:
            node=p[node]
            if node in seen:
                raise ValueError('Every chain must end at a self-parent root.')
            seen.append(node)
        return seen
    for node in parents:
        path(parents,node)
    chain=path(parents,start)
    root=chain[-1]
    rewritten=dict(parents)
    mode=panel.get('mode','compress')
    if mode=='compress':
        for node in chain[:-1]:
            rewritten[node]=root
    elif mode in ('halve','split'):
        node=start
        while rewritten[node]!=node:
            parent=rewritten[node]
            rewritten[node]=rewritten[parent]
            node=rewritten[node] if mode=='halve' else parent
    else:
        raise ValueError('Use compress, halve or split.')
    return chain,rewritten,path(rewritten,start)


def _bend(graph,positions,node,parent):
    """Choose the shallowest curved edge that clears intermediate node labels."""
    points={name:graph.transData.transform(xy) for name,xy in positions.items()}
    a,b=points[node],points[parent]
    delta=b-a
    normal=np.array([delta[1],-delta[0]])
    t=np.linspace(.08,.92,33)[:,None]
    obstacles=[p for n,p in points.items() if n not in (node,parent)]
    if not obstacles:
        return 0
    best=(0,0)
    for bend in (0,.16,-.16,.32,-.32,.50,-.50):
        curve=a+t*delta+2*t*(1-t)*bend*normal
        distance=min(np.linalg.norm(curve-p,axis=1).min() for p in obstacles)
        if distance>20:
            return bend
        if distance>best[0]:
            best=(distance,bend)
    return best[1]


def parent_walk(ax,panel):
    from figures import INK,MUTED,tone
    before=panel['parents']
    chain,after,next_path=compress(panel)
    start,root=chain[0],chain[-1]
    changed={node for node in before if before[node]!=after[node]}
    other=[node for node in before if node not in chain]
    xy={root:(.5,.40)}
    path_nodes=chain[:-1]
    for i,node in enumerate(path_nodes):
        angle=math.pi*(1-i/max(1,len(path_nodes)-1))
        xy[node]=(.5+.41*math.cos(angle),.47+.39*math.sin(angle))
    for i,node in enumerate(other):
        xy[node]=((i+.5)/len(other),.12)
    ax.axis('off')
    def text(x,y,message,size=12,color=INK,align='left'):
        ax.text(x,y,message,transform=ax.transAxes,fontsize=size,weight='bold',color=color,ha=align,va='center')
    blue=tone('blue')[1]
    for left,pointers,heading,route in [(0,before,'Follow the Parents',chain),(.515,after,'Find Again',next_path)]:
        text(left+.012,.94,heading,17)
        graph=ax.inset_axes([left,.21,.48,.65])
        graph.set(xlim=(-.04,1.04),ylim=(-.01,1.01))
        graph.axis('off')
        queried=set(zip(route,route[1:]))
        for node,parent in pointers.items():
            if node==parent:
                continue
            highlight=(node,parent) in queried
            color=blue if highlight else MUTED
            graph.add_patch(FancyArrowPatch(xy[node],xy[parent],shrinkA=12,shrinkB=14,
                connectionstyle=f'arc3,rad={_bend(graph,xy,node,parent)}',
                arrowstyle='-|>',mutation_scale=13,lw=2.5 if highlight else 1.3,color=color))
        for node,(x,y) in xy.items():
            inside= node in route
            graph.text(x,y,node,ha='center',va='center',weight='bold',fontsize=12,color=blue if inside else INK,
                       bbox=dict(boxstyle='round,pad=.28',ec=blue if inside else MUTED,
                                 fc=tone('blue')[0] if node in (start,root) else 'white',lw=1.5))
        edges=len(route)-1
        walk=f'{edges} parent '+('link' if edges==1 else 'links')
        if panel.get('mode')=='halve':
            walk+=f'   ·   {(edges+1)//2} halving iterations'
        text(left+.012,.23,walk,12,blue)
    text(.012,.10,f'Representative   {root}',13)
    edits=', '.join(n for n in chain if n in changed) or 'none'
    text(.51,.10,'Rewritten parents   '+edits,11)
