"""Draw matched XY views and derive each search result from the depicted data."""
from itertools import product
import math

from matplotlib.patches import Circle, Rectangle
from label_layout import place_labels


def inside(xy, bounds):
    x,y = xy
    l,b,r,t = bounds
    return l <= x <= r and b <= y <= t


def overlaps(a, b):
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def split_cells(points, members, bounds=(0,0,1,1), depth=0):
    """Split populated cells; midpoint ties go to the high half."""
    if len(members) <= 1 or depth == 6:
        return [(bounds, members)]
    l,b,r,t = bounds
    mx,my = (l+r)/2,(b+t)/2
    result = []
    for high_x,high_y in product((False,True), repeat=2):
        cell = (mx if high_x else l, my if high_y else b,
                r if high_x else mx, t if high_y else my)
        ids = [k for k in members if (points[k][0]>=mx)==high_x and (points[k][1]>=my)==high_y]
        result.extend(split_cells(points, ids, cell, depth+1))
    return result


def coordinate(xy):
    if not isinstance(xy,list) or len(xy)!=2 or any(type(n) not in (int,float) or
            not math.isfinite(n) or not 0 <= n <= 1 for n in xy):
        raise ValueError('Supply XY positions between zero and one.')
    return tuple(xy)


def layout(panel):
    from figures import items, words
    coords=panel['points']
    if not isinstance(coords,dict) or not 1<=len(coords)<=12:
        raise ValueError('Supply 1–12 named points.')
    points={}
    for k,value in coords.items():
        if isinstance(value,dict) and 'cells' in value:
            # A cell path specifies a region, so illustrate its center.
            x=y=zbase=0
            size=1
            for slot in items(value['cells'],6):
                if type(slot) is not int or not 0<=slot<8:
                    raise ValueError('Cell addresses must be integers 0 through 7.')
                size/=2
                x+=size*(slot%2)
                y+=size*(1-(slot//2)%2)
                zbase+=size*(slot//4)
            if 'planeZ' in panel and not (zbase<=panel['planeZ']<zbase+size or panel['planeZ']==zbase+size==1):
                raise ValueError('The cell path must contain the supplied Z slice.')
            value=[x+size/2,y+size/2]
        points[words(k,8)]=coordinate(value)
    regions=[]
    if not isinstance(panel['windows'], dict):
        raise ValueError('Use a map of window names to corner pairs.')
    for key,corners in panel['windows'].items():
        a,b=[coordinate(v) for v in items(corners,2,2)]
        if a[0]>=b[0] or a[1]>=b[1]:
            raise ValueError('Window corners must be ordered.')
        regions.append((words(key,10),(*a,*b)))
    items(regions,3)
    views=[]
    for view in items(panel['views'],2):
        if 'groups' in view:
            cells=[]
            for ids in items(view['groups'],8):
                ids=items(ids,12)
                xs,ys=zip(*(points[k] for k in ids))
                cells.append(((max(0,min(xs)-.025),max(0,min(ys)-.025),
                               min(1,max(xs)+.025),min(1,max(ys)+.025)),ids))
            if sorted(k for _,ids in cells for k in ids)!=sorted(points):
                raise ValueError('Assign every point to exactly one group.')
            grid=False
        else:
            if view.get('split')!='midpoint':
                raise ValueError('Use groups or split:"midpoint".')
            cells=split_cells(points,list(points))
            grid=True
        views.append((words(view['name'],36),grid,cells))
    return points,regions,views


def draw(ax,p):
    from figures import INK, LINE, MUTED, TONES, tree, layers3d
    points,windows,views=layout(p)
    fig=ax.figure
    ax.axis('off')
    width=.96/len(views)
    group_tones=['teal','blue','purple','orange']
    point_colors={k:INK for k in points}
    for _,grid,cells in views:
        if not grid:
            for i,(_,members) in enumerate(cells):
                point_colors.update(dict.fromkeys(members,TONES[group_tones[i%4]][1]))
            break
    window_colors=['#b0520e','#876023','#87528e']
    from matplotlib.offsetbox import AnchoredOffsetbox, HPacker, TextArea
    def token(value,color=INK,bold=False):
        return TextArea(value,textprops=dict(color=color,size=10,weight='bold' if bold else 'normal',parse_math=False))
    def row(axis,xy,parts):
        packed=HPacker(children=parts,align='baseline',pad=0,sep=4)
        axis.add_artist(AnchoredOffsetbox(loc='center left',child=packed,
                        bbox_to_anchor=xy,bbox_transform=axis.transAxes,frameon=False,pad=0,borderpad=0))
    legend=[token('Find the points inside each search box',INK,True)]
    for j,(key,_) in enumerate(windows):
        legend.append(token(key,window_colors[j],True))
    row(ax,(.008,.98),legend)
    z=p.get('planeZ')
    if z is not None and (type(z) not in (float,int) or not 0<=z<=1):
        raise ValueError('planeZ must be a unit Z coordinate shared by all points.')
    for i,(name,grid,cells) in enumerate(views):
        x=.02+i*width
        fig.text(x+.02,.865,name,size=15,color=INK,weight='bold')
        fig.text(x+.02,.825,'Subdivide the whole region' if grid else 'Fit a bound to each group',
                 size=10,color=MUTED,weight='bold')
        show_state=z is not None and len(points)<=8 and (grid or len(cells)<=3)
        map_width=width*.56 if show_state else width
        geo=fig.add_axes([x,.265,map_width,.55],aspect='equal')
        geo.set(xlim=(-.09,1.09),ylim=(-.09,1.09));geo.axis('off')
        for j,(bounds,ids) in enumerate(cells):
            l,b,r,t=bounds
            color=TONES[group_tones[j%4]] if not grid else TONES['neutral']
            geo.add_patch(Rectangle((l,b),r-l,t-b,facecolor=color[0] if ids else 'white',
                                    edgecolor=color[1] if not grid else LINE,lw=1.2))
        if not grid:
            l,b=min(c[0][0] for c in cells),min(c[0][1] for c in cells)
            r,t=max(c[0][2] for c in cells),max(c[0][3] for c in cells)
            geo.add_patch(Rectangle((l-.016,b-.016),r-l+.032,t-b+.032,fill=False,ec=MUTED,lw=.9,ls='--'))
        else:
            geo.add_patch(Rectangle((0,0),1,1,fill=False,ec=MUTED,lw=.9))
        for j,(key,(l,b,r,t)) in enumerate(windows):
            color=window_colors[j]
            geo.add_patch(Rectangle((l,b),r-l,t-b,fill=False,ec=color,lw=2,ls='-' if j==0 else '--'))
            geo.text(l,t+.036,key,ha='center',va='center',size=11,weight='bold',color=color)
        for k,(px,py) in points.items():
            color=point_colors[k]
            geo.add_patch(Circle((px,py),.014,fc=color,ec='white',lw=.5,zorder=4))
            geo.text(px,py,k,ha='center',va='center',size=11,weight='bold',color=color)
        place_labels(geo)
        if show_state:
            store=fig.add_axes([x+map_width,.32,width-map_width-.005,.39])
            if grid:
                # Plane membership and the declared address order determine the eight records.
                root=[[[[] for _ in range(2)] for _ in range(2)] for _ in range(2)]
                layer=int(z>=.5)
                for k,(px,py) in points.items():
                    root[layer][int(py<.5)][int(px>=.5)].append(k)
                records=[[[str(4*h+2*r+c)+' · '+('split' if len(ids)>1 else ids[0] if ids else '–')
                           for c,ids in enumerate(row)] for r,row in enumerate(plane)] for h,plane in enumerate(root)]
                l,b,r,t=windows[0][1]
                highlight=[layer,int(b<.5),int(l>=.5)] if (l>=.5)==(r>=.5) and (b<.5)==(t<.5) else None
                layers3d(store,{'layers':records,'highlight':highlight})
                heading='Root cells'
            else:
                nodes=[dict(id='root',label='Root')]
                for j,(_,ids) in enumerate(cells):
                    nodes.append(dict(id=str(j),parent='root',label=' · '.join(ids)[:20],tone=group_tones[j%4]))
                tree(store,{'nodes':nodes})
                heading='Leaf lists'
            fig.text(x+map_width+(width-map_width)/2,.735,heading,ha='center',color=MUTED,size=10,weight='bold')
        ledger=fig.add_axes([x+.02,.018,width-.035,.24]);ledger.axis('off')
        use=p['views'][i].get('use')
        if use:
            from figures import words
            import textwrap
            ledger.text(0,-.04,textwrap.fill(words(use,64),40),fontsize=9,weight='bold',color=MUTED,va='bottom',transform=ledger.transAxes)
        for j,(key,window) in enumerate(windows):
            candidates=[k for cell,ids in cells if overlaps(window,cell) for k in ids]
            hits=[k for k in candidates if inside(points[k],window)]
            parts=[token(key,window_colors[j],True), token('Test' if candidates else 'No point tests',MUTED)]
            parts.extend(token(k,point_colors[k],True) for k in candidates)
            parts.extend([token('→',MUTED),token('Found' if hits else 'Empty',INK,True)])
            parts.extend(token(k,point_colors[k],True) for k in hits)
            row(ledger,(0,.91-j*(.24 if use else .32)),parts)
