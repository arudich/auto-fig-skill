"""Warm, deterministic Matplotlib renderer for independently replaceable figure panels."""
import io
import json
import math
import re
from functools import lru_cache

from brackets import range_bracket
from curves import sample
from composition import composition_summary, composition_svg, normalize_arrangement
from evidence_frames import canonical_frame_views, frames_height, frames_svg
from math_labels import TEXT_LOCK, check_caption, prepare_label
from matplotlib.text import Text
from label_layout import place_labels

import matplotlib as mpl
from matplotlib.backends.backend_svg import FigureCanvasSVG
from matplotlib.figure import Figure
from matplotlib.textpath import TextToPath
from matplotlib.patches import Circle, FancyArrowPatch, Rectangle

INK = '#193c3c'
MUTED = '#526b71'
LINE = '#cbd9d9'
TONES = {
    'red': ('#f9d9d8', '#a12e36'),
    'neutral': ('#f0f4f3', '#5e7476'),
    'teal': ('#c4e8dd', '#146c5a'),
    'blue': ('#d9e8fa', '#355f97'),
    'orange': ('#ffe2c4', '#99511b'),
    'purple': ('#e9dff5', '#72548e'),
}


def words(value, limit=80):
    if not isinstance(value, (str, int, float)) or len(str(value)) > limit:
        raise ValueError(f'Use labels of at most {limit} characters.')
    return str(value)


def items(value, limit, minimum=1):
    if not isinstance(value, list) or not minimum <= len(value) <= limit:
        raise ValueError(f'Expected a list with {minimum}–{limit} entries.')
    return value


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int,float)) or not math.isfinite(value) or abs(value)>1e8:
        raise ValueError('Figure coordinates must be finite numbers.')
    return value


def point(value):
    return tuple(number(v) for v in items(value,2,2))


def tone(name):
    if name not in TONES:
        raise ValueError('Unknown figure color.')
    return TONES[name]


def text(ax,x,y,label,**style):
    return ax.text(x,y,words(label),parse_math=False,color=style.pop('color',INK),
                   va='center',ha=style.pop('ha','center'),fontsize=style.pop('size',11),**style)


def sweep(ax,mark,edge,fill):
    poses=[point(p) for p in items(mark['poses'],24)]
    r=number(mark['r'])
    if r<=0: raise ValueError('A sweep needs a positive link radius.')
    center=poses[len(poses)//2]
    bound=r+max(math.dist(center,p) for p in poses)
    ax.add_patch(Circle(center,bound,fc='none',ec=edge,ls='--',lw=1.6))
    for p in poses:
        ax.add_patch(Circle(p,r,fc=fill if p==center else 'none',ec=edge,lw=1.3))
    if 'label' in mark:text(ax,*center,mark['label'],size=13,weight='bold',color=edge)


def geometry(ax,p):
    ax.set(xlim=(0,10),ylim=(0,6),aspect='equal')
    ax.axis('off')
    for mark in items(p['marks'],90):
        shape=mark['shape']
        fill,edge=tone(mark.get('tone','neutral'))
        if shape=='sweep':
            sweep(ax,mark,edge,fill)
            continue
        x,y=point(mark['at'])
        dashed=mark.get('dash',False)
        style='--' if dashed else '-'
        face='none' if mark.get('outline') else fill
        if shape=='circle':
            ax.add_patch(Circle((x,y),number(mark['r']),fc=face,ec=edge,lw=1.5,ls=style))
        elif shape=='box':
            w,h=point(mark['size'])
            ax.add_patch(Rectangle((x-w/2,y-h/2),w,h,fc=face,ec=edge,lw=1.3,ls=style))
        elif shape in ('line','arrow','capsule'):
            u,v=point(mark['to'])
            if shape=='capsule':
                r=number(mark['r'])
                if r<=0: raise ValueError('A capsule needs a positive radius.')
                # One capsule boundary in data units, independent of output DPI.
                import numpy as np
                from matplotlib.patches import Polygon
                theta=math.atan2(v-y,u-x)
                a=np.linspace(theta+math.pi/2,theta+3*math.pi/2,36)
                b=a+math.pi
                outline=[(x+r*math.cos(t),y+r*math.sin(t)) for t in a]
                outline.extend((u+r*math.cos(t),v+r*math.sin(t)) for t in b)
                ax.add_patch(Polygon(outline,closed=True,fc=face,ec=edge,lw=1.4,ls=style))
            elif shape=='line':
                ax.plot([x,u],[y,v],color=edge,ls=style,lw=1.4)
            else:
                ax.add_patch(FancyArrowPatch((x,y),(u,v),arrowstyle='-|>',mutation_scale=12,color=edge))
        elif shape!='label':
            raise ValueError('Unknown geometry mark.')
        if 'label' in mark:
            dx,dy=point(mark.get('offset',[0,0]))
            if shape=='box' and mark.get('outline') and 'offset' not in mark:
                # Attach an enclosure's name to its boundary, clear of nested objects.
                dy=h/2+.22
            text(ax,x+dx,y+dy,mark['label'],size=12,color=edge,weight='bold',zorder=5)


def matrix(ax,p):
    rows=[words(s,20) for s in items(p['rows'],12)]
    cols=[words(s,20) for s in items(p['cols'],12)]
    cells=items(p['values'],len(rows),len(rows))
    codes=p.get('colors',{})
    path=[]
    for cell in items(p.get('path',[]),144,0):
        r,c=items(cell,2,2)
        if type(r)!=int or type(c)!=int or not 0<=r<len(rows) or not 0<=c<len(cols):
            raise ValueError('Matrix path needs valid zero-based [row,column] pairs.')
        path.append((r,c))
    path_tone=p.get('pathTone','orange')
    trails=[]
    for trail in items(p.get('trails',[]),3,0):
        points=[]
        for cell in items(trail['cells'],144,2):
            r,c=items(cell,2,2)
            if type(r)!=int or type(c)!=int or not 0<=r<len(rows) or not 0<=c<len(cols):
                raise ValueError('Trail cells must be valid matrix indices.')
            points.append((r,c))
        trails.append((words(trail['label'],80),tone(trail.get('tone','blue'))[1],
                       '--' if trail.get('dash') else '-',points))
    # Size the grid in typographic points. Long values get wider cells while
    # short values retain the square grid. Reserve space for the row names.
    from matplotlib.font_manager import FontProperties
    measure=TextToPath()
    def width(value,size,bold):
        font=FontProperties(size=size,weight='bold' if bold else 'normal')
        return max((measure.get_text_width_height_descent(line,font,False)[0]
                    for line in value.split('\n')),default=0)
    values=[[words(v,12) for v in items(row,len(cols),len(cols))] for row in cells]
    fontsize=12 if path else 14
    cell_width=max(32,max(width(v,fontsize,True) for v in set(sum(values,[])))+22,
                   max(width(col,13,False) for col in cols)+10)
    cell_height=max(32,18*max(v.count('\n')+1 for row in values for v in row)+12)
    gutter=max(width(row,13,True) for row in rows)+10
    header=20
    if trails:
        cell_height+=14
    grid_w=max([gutter+len(cols)*cell_width+2]+[width(name,12,True)+36 for name,_,_,_ in trails])
    grid_h=header+len(rows)*cell_height+2+18*len(trails)
    scale=min(ax.bbox.width*72/ax.figure.dpi/grid_w,ax.bbox.height*72/ax.figure.dpi/grid_h)
    ax.set(xlim=(0,grid_w),ylim=(grid_h,0),aspect='equal')
    ax.axis('off')
    def center(r,c):
        return gutter+(c+.5)*cell_width,header+(r+.5)*cell_height
    for j,col in enumerate(cols):
        text(ax,center(0,j)[0],header/2,col,size=13*scale,color=MUTED)
    for i,(label,row) in enumerate(zip(rows,values)):
        text(ax,gutter-6,center(i,0)[1],label,ha='right',size=13*scale,weight='bold')
        for j,val in enumerate(row):
            fill,edge=tone(path_tone if (i,j) in path else codes.get(val,'teal' if val=='1' and not path else 'neutral'))
            x,y=center(i,j)
            ax.add_patch(Rectangle((x-cell_width/2+1,y-cell_height/2+1),cell_width-2,cell_height-2,
                                   facecolor=fill,edgecolor='none'))
            if val:
                text(ax,x,y-(6 if trails else 0),val,color=edge,weight='bold',size=fontsize*scale,zorder=4,
                     bbox=dict(facecolor=fill,edgecolor='none',pad=1.2*scale))
    for (r,c),(rr,cc) in zip(path,path[1:]):
        # Adjacent cells share an edge. Put the arrow there, leaving the
        # cell centers to their labels. Preserve longer jumps as connectors.
        if r==rr and c==cc:continue
        x,y=center(r,c);u,v=center(rr,cc)
        dx,dy=u-x,v-y
        fraction=.5 if max(abs(r-rr),abs(c-cc))>1 else min(.18,7/math.hypot(dx,dy))
        mx,my=(x+u)/2,(y+v)/2
        ax.add_patch(FancyArrowPatch((mx-fraction*dx,my-fraction*dy),(mx+fraction*dx,my+fraction*dy),
                                     arrowstyle='-|>',mutation_scale=8*scale,shrinkA=0,shrinkB=0,
                                     color=tone(path_tone)[1],lw=scale,zorder=3))

    for i,(name,color,style,points) in enumerate(trails):
        coords=[center(r,c) for r,c in points]
        # Run strokes below the cell values. Text masks protect the occasional
        # vertical crossing while leaving the network itself continuous.
        xs,ys=zip(*coords)
        ax.plot(xs,[y+.29*cell_height for y in ys],ls=style,color=color,lw=2*scale,zorder=3)
        key_y=header+len(rows)*cell_height+12+18*i
        ax.plot([2,24],[key_y,key_y],ls=style,lw=2*scale,color=color)
        text(ax,30,key_y,name,ha='left',size=12*scale,weight='bold',color=color)


def schedule(ax,p):
    tracks=items(p['tracks'],12)
    rows=[]
    values=[]
    for track in tracks:
        start=track.get('start',1)
        slots=[words(v,12) for v in items(track['slots'],12)]
        if type(start) is not int or start<1 or start+len(slots)-1>12:
            raise ValueError('Schedule tracks must fit in cycles 1–12.')
        rows.append(words(track['label'],20))
        values.append(['']*(start-1)+slots)
    count=max(map(len,values))
    colors=dict(p.get('colors',{}))
    for val in dict.fromkeys(v for row in values for v in row if v):
        if val not in colors:
            colors[val]=('teal','blue','purple','orange','red')[len(colors)%5]
    matrix(ax,dict(rows=rows,cols=[str(i+1) for i in range(count)],colors=colors,
                   values=[r+['']*(count-len(r)) for r in values]))
    ax.set_title(words(p.get('clock','Cycle'),32),loc='right',fontsize=11,color=MUTED)


def array(ax,p):
    vals=items(p['values'],16)
    brackets=items(p.get('brackets',[]),3,0)
    ax.set(xlim=(-.2,len(vals)+.2),ylim=(-.55,1.15+.64*len(brackets)),aspect='auto')
    ax.axis('off')
    selected=set(items(p.get('highlight',[]),16,0))
    for i,val in enumerate(vals):
        fill,edge=tone('teal' if i in selected else 'neutral')
        ax.add_patch(Rectangle((i+.025,0),.95,.83,fc=fill,ec='white'))
        text(ax,i+.5,.415,words(val,18),color=edge,weight='bold',size=13)
        text(ax,i+.5,-.24,str(i),color=MUTED,size=11)

    for lane,group in enumerate(brackets):
        first,last=items(group['range'],2,2)
        if type(first) is not int or type(last) is not int or not 0<=first<=last<len(vals):
            raise ValueError('Bracket range must contain valid inclusive array indices.')
        color=tone(group.get('tone','teal'))[1]
        base=.94+lane*.64
        range_bracket(ax,first+.025,last+.975,base,base+.12,color)
        caption=text(ax,(first+last+1)/2,base+.36,words(group['label'],32),size=10,color=color,weight='bold')
        # Keep edge-group captions on the page even for a one-cell range.
        width,_,_=TextToPath().get_text_width_height_descent(caption.get_text(),caption.get_fontproperties(),False)
        half=width/72*ax.figure.dpi/ax.bbox.width*(len(vals)+.4)/2
        caption.set_x(max(half,min(len(vals)-half,caption.get_position()[0])))


def plot(ax,p):
    for k,s in enumerate(items(p['series'],5)):
        if 'expr' in s:
            if 'points' in s:
                raise ValueError('Choose either an analytic expression or explicit samples.')
            xs,ys=sample(s['expr'],point(s['domain']))
        else:
            xs,ys=zip(*(point(x) for x in items(s['points'],500,2)))
        fill,edge=tone(s.get('tone',['teal','orange','blue','purple','neutral'][k]))
        if 'shade' in s or 'mark' in s:
            import numpy as np
            if not np.all(np.diff(xs) > 0):
                raise ValueError('Shading and marks need increasing X coordinates.')
            def height_at(x):
                if not xs[0] <= x <= xs[-1]:
                    raise ValueError('Highlight must lie on the series.')
                return np.interp(x, xs, ys)
            if 'shade' in s:
                lo,hi=point(s['shade'])
                if hi<=lo:
                    raise ValueError('Shade needs an increasing interval.')
                pts=[(lo,height_at(lo)),*((x,y) for x,y in zip(xs,ys) if lo<x<hi),(hi,height_at(hi))]
                ax.fill_between(*zip(*pts),0,facecolor=fill)
            for x in items(s.get('mark',[]),8,0):
                y=height_at(number(x))
                ax.vlines(x,0,y,color=edge,linestyle='dashed',linewidth=1)
                ax.scatter(x,y,color=edge,zorder=4)
        ax.plot(xs,ys,color=edge,lw=2.2,label=words(s['label'],32))
    ax.set_xlabel(words(p['x']),fontsize=10)
    ax.set_ylabel(words(p['y']),fontsize=10)
    ax.tick_params(labelsize=8,length=0,pad=4,colors=MUTED)
    ax.grid(alpha=.35,color=LINE)
    ax.spines[['right','top']].set_visible(False)
    for spine in ax.spines.values():spine.set_color(LINE)
    ax.legend(frameon=False,fontsize=9,loc='best')


def tree(ax,p):
    """Ordered parent links determine positions; each node can show a value in memory."""
    nodes=items(p['nodes'],24)
    by_id={words(n['id'],24):n for n in nodes}
    if len(by_id)!=len(nodes):raise ValueError('Tree node IDs must be unique.')
    children={k:[] for k in by_id}
    roots=[]
    for key,n in by_id.items():
        parent=n.get('parent')
        if parent is None: roots.append(key)
        elif parent in children: children[parent].append(key)
        else: raise ValueError('Unknown tree parent.')
    if len(roots)!=1:raise ValueError('A tree needs one root.')
    positions={}
    leaves=0
    def place(key,depth):
        nonlocal leaves
        if children[key]:
            xs=[place(child,depth+1) for child in children[key]]
            x=(xs[0]+xs[-1])/2
        else:
            x=leaves
            leaves+=1
        positions[key]=(x,depth)
        return x
    place(roots[0],0)
    if len(positions)!=len(nodes):raise ValueError('Tree contains a disconnected cycle.')
    levels=1+max(y for x,y in positions.values())
    ax.set(xlim=(-.55,leaves-.45),ylim=(levels-.50,-.50))
    ax.axis('off')
    for key,(x,y) in positions.items():
        n=by_id[key]
        if n.get('parent') is not None:
            px,py=positions[n['parent']]
            ax.plot([px,px,x,x],[py+.22,py+.49,py+.49,y-.22],
                    color=tone(n.get('tone','neutral'))[1],lw=1.1,zorder=1)
        fill,edge=tone(n.get('tone','neutral'))
        ax.add_patch(Rectangle((x-.46,y-.23),.92,.46,fc=fill,ec=edge,lw=1,zorder=2))
        has_value='value' in n
        text(ax,x,y-.075 if has_value else y,words(n.get('label',key),20),size=11,weight='bold')
        if has_value:text(ax,x,y+.11,words(n['value'],22),size=9,color=edge)


def layers3d(ax,p):
    from layers3d import draw_layers
    layers=items(p['layers'],4)
    shape=None
    for layer in layers:
        rows=items(layer,4)
        for row in rows:
            items(row,5)
            if shape is None:shape=(len(rows),len(row))
            if shape!=(len(rows),len(row)):raise ValueError('3D layers need matching rectangular grids.')
            for v in row:words(v,40)
    selected=p.get('highlight')
    if selected is not None:
        limits=(len(layers),*shape)
        if not all(type(i) is int and 0<=i<n for i,n in zip(items(selected,3,3),limits)):
            raise ValueError('3D highlight must identify an existing layer, row and column.')
    draw_layers(ax,layers,TONES,selected)


def pointmap(ax,p):
    """A normalized planar scene; group bounds derive from their actual members."""
    points={}
    for item in items(p['points'],32):
        name=words(item['id'],12)
        xy=point(item['at'])
        if name in points or not all(0<=v<=1 for v in xy):
            raise ValueError('Point IDs must be unique and locations within the unit square.')
        points[name]=xy
    ax.set(xlim=(-.1,1.1),ylim=(-.1,1.1),aspect='equal')
    ax.axis('off')
    ax.add_patch(Rectangle((0,0),1,1,facecolor='#f8fafb',edgecolor=LINE))
    colors={}
    for group in items(p.get('groups',[]),16,0):
        ids=items(group['members'],32)
        xs,ys=zip(*(points[k] for k in ids))
        fill,edge=tone(group.get('tone','blue'))
        for k in ids:
            colors[k]=edge
        lo,hi=min(xs)-.035,min(ys)-.035
        ax.add_patch(Rectangle((lo,hi),max(xs)-lo+.035,max(ys)-hi+.035,fc=fill,ec=edge,lw=1.4))
    for region in items(p.get('regions',[]),12,0):
        x,y=point(region['min'])
        u,v=point(region['max'])
        if not (0<=x<u<=1 and 0<=y<v<=1):
            raise ValueError('Region corners must be ordered within the unit square.')
        edge=tone(region.get('tone','orange'))[1]
        ax.add_patch(Rectangle((x,y),u-x,v-y,fill=False,ec=edge,lw=1.8,ls='--'))
        text(ax,u,v,words(region['label'],40),size=11,color=edge,weight='bold')
    for k,(x,y) in points.items():
        edge=colors.get(k,INK)
        ax.add_patch(Circle((x,y),.013,fc=edge,ec='white',lw=.6,zorder=3))
        text(ax,x,y,k,size=11,color=edge,weight='bold',zorder=5)


def trace(ax,p):
    """Pair one mechanism with the state transitions it explains."""
    import textwrap
    ax.set_axis_off()
    mechanism=p['view']
    kind=mechanism['kind']
    if kind not in ('pointmap','geometry','layers3d','plot','matrix','tree','array'):
        raise ValueError('Choose an existing primitive for the trace view.')
    left=ax.figure.add_axes([.035,.14,.52,.74] if kind=='plot' else [.025,.06,.53,.88])
    DRAW[kind](left,mechanism)
    if kind in ('geometry','pointmap'):
        place_labels(left)
    stages=items(p['steps'],4)
    rail=ax.figure.add_axes([.60,.05,.38,.9])
    rail.axis('off')
    rail.set(xlim=(0,1),ylim=(0,1))
    for i,stage in enumerate(stages):
        y=1-(i+.5)/len(stages)
        fill,edge=tone(stage.get('tone','teal'))
        if i+1<len(stages):
            rail.plot([.025,.025],[y,y-1/len(stages)],color=LINE,lw=2,zorder=1)
        rail.scatter([.025],[y],s=60,c=fill,edgecolors=edge,zorder=2)
        rail.text(.09,y+.03,words(stage['label'],32),fontsize=13,weight='bold',color=edge,va='bottom',parse_math=False)
        value=textwrap.fill(words(stage['value'],72),37)
        rail.text(.09,y+.005,value,fontsize=11,color=INK,va='top',parse_math=False)


from spatial_views import draw as spatial_views

from strips import strips
from messages import codebook, cycle
from elimination import elimination

from vector_panel import state_rows, vector
from curvature_view import curvature
from butterfly import butterfly
from linear_map import linear_map
from projection import projection
from threshold_view import threshold
from partition_view import partition
from cohort_view import cohort
from linearization_view import linearization
from sampled_views import accumulation, sampled
from relationship_views import links
from window_product import window_product
from successor_view import successor
from diffusion_view import diffusion
from parent_walk import parent_walk

DRAW={'projection':projection,'window-product':window_product,'parent-walk':parent_walk,'diffusion':diffusion,'successor':successor,'curvature':curvature,'butterfly':butterfly,'threshold':threshold,'partition':partition,'linearization':linearization,'cohort':cohort,'links':links,'sampled':sampled,'accumulation':accumulation,'schedule':schedule,'linear-map':linear_map,'vector':vector,'elimination':elimination,'codebook':codebook,'cycle':cycle,'strips':strips,'spatial':spatial_views,'pointmap':pointmap,'trace':trace,'layers3d':layers3d,'geometry':geometry,'matrix':matrix,'array':array,'plot':plot,'tree':tree}
DRAW['state-rows'] = state_rows
DRAW['frames'] = frames_svg
DRAW['composition'] = composition_svg


@lru_cache(maxsize=96)
def _render(encoded):
    p=json.loads(encoded)
    kind=p['kind']
    if kind not in DRAW:raise ValueError('Unknown panel kind.')
    for value, limit in ((p.get('headline',''),120), (p['title'],160), (p.get('key',''),640)):
        check_caption(words(value,limit))
    if kind in ('vector','state-rows','frames','composition'):return DRAW[kind](p)
    strip=kind=='array'
    with TEXT_LOCK, mpl.rc_context({'svg.fonttype':'none','svg.hashsalt':'autofig','font.family':'sans-serif',
                                    'font.sans-serif':['DejaVu Sans','Arial','sans-serif'],
                                    'text.usetex':False,'text.parse_math':False,'axes.unicode_minus':False}):
        width,height=5.6,1.45 if strip else 3.2
        if strip:
            width=9
            height=.98+.32*len(items(p.get('brackets',[]),3,0))
        if kind=='elimination':
            width,height=10,max(3.5,.9*(len(items(p['probes'],12))+int(bool(p.get('linear')))))
        if kind=='codebook':
            width,height=9,5.7+(3.4 if p.get('ring') else 0)+.85*(len(items(p.get('setup',[]),8,0))+len(items(p.get('proof',[]),3,0)))
        if kind in ('linear-map','schedule','accumulation','cohort'):
            width,height=10,3.5
        if kind=='projection':
            width,height=10,4.5
        if kind=='cohort':
            width,height=10,3.4+1.15*((len(items(p['groups'],4,2))+1)//2)
        if kind=='parent-walk':
            width,height=10,4.6
        if kind=='diffusion':
            width,height=10,7.4
        if kind=='successor':
            width,height=12,6.1
        if kind=='curvature':
            width,height=11,6.6 if p.get('showCoefficients') is True else 5
        if kind=='butterfly':
            width,height=12,13.55
        if kind=='threshold':
            width,height=9,4.2
        if kind=='partition':
            width,height=9,1.6+.55*len(items(p['bins'],8,2))
        if kind=='links':
            width,height=9,1.65*len(items(p['states'],3))+.15
        if kind=='window-product':
            width,height=10,7.4
        if kind=='linearization':
            width,height=10,4.7
        if kind=='sampled':
            width,height=8,4.5
        if kind=='cycle':
            width,height=5,5
        if kind=='strips':
            width,height=9, .82*len(items(p['strips'],8))+.18
        if kind=='spatial':
            width,height=9,4.5
        if kind=='geometry' and len(p.get('marks',[]))>=20:
            width,height=10,6
        if kind=='trace':
            width,height=10,max(3.25,1.06*len(items(p['steps'],4)))
        if kind=='tree':
            nodes=items(p['nodes'],24)
            parents={n.get('parent') for n in nodes}
            leaves=sum(n['id'] not in parents for n in nodes)
            width=max(width,1.75*leaves)
            height=max(height,.85*(len(nodes)-leaves+1))
        fig=Figure(figsize=(width,height),facecolor='white')
        canvas=FigureCanvasSVG(fig)
        ax=fig.add_axes([.13,.20,.84,.75] if kind=='plot' else [.025,.04,.95,.92])
        if kind=='butterfly':
            ax.set_position([.025,.018,.95,.972])
            ax.set_anchor('N')
        if kind in ('linear-map','schedule','accumulation','cohort'):
            ax.set_position([.025,.04,.95,.85])
        DRAW[kind](ax,p)
        for artist in fig.findobj(Text):
            label, math = prepare_label(artist.get_text())
            artist.set_text(label)
            artist.set_parse_math(math)
        if kind in ('geometry','pointmap'):
            place_labels(ax)
        out=io.StringIO()
        canvas.print_svg(out,metadata={'Date':None})
        return out.getvalue()


_MINOR_TITLE_WORDS = set('a an and as at but by for from in into nor of on or the to with'.split())


def figure_title_case(value):
    """Capitalize ordinary words while preserving model names, variables and units."""
    if not isinstance(value,str):
        return value
    def capitalize(match):
        word=match[0]
        if word in ('dt','ms','mm','cm','km','kg','mol','rad','deg','sin','cos','log','exp') or (len(word)==1 and word not in ('a','i')):
            return word
        if word.islower() and (match.start()==0 or word not in _MINOR_TITLE_WORDS):
            return word[:1].upper()+word[1:]
        return word
    return re.sub(r"(?<![\w])(?:[A-Za-z]+(?:['’][a-z]+)?)(?![\w])",capitalize,value)


_SUBSCRIPT_DIGITS = str.maketrans('0123456789', '₀₁₂₃₄₅₆₇₈₉')


def _plain_caption_atom(match):
    body = match[1]
    if len(body) == 1 and body.isalpha():
        return body
    numeric = r'[+−-]?(?:\d+(?:\.\d*)?|\.\d+)'
    if re.fullmatch(rf'[(\[]\s*{numeric}(?:\s*,\s*{numeric}){{1,3}}\s*[)\]]', body):
        return body.replace('-', '−')
    quantity=re.fullmatch(
        r'([+−-]?(?:\d+(?:\.\d+)?|\.\d+))(?:\s|\\[,; ])*\\(?:mathrm|text)\{([A-Za-z0-9/%· µ°²³]+)\}',
        body)
    if quantity:
        return quantity[1].replace('-','−')+' '+quantity[2]
    # Adjacent letters retain their product notation. Only normalize expressions
    # whose grouping is preserved by ordinary text and Unicode digit subscripts.
    atom = r'[A-Za-z](?:_(?:[0-9]|\{[0-9]+\}))?′?'
    product = rf'[-−]?(?:{atom})+'
    # A value on the right of an equals sign reads the same in plain text: x₂ = 7.
    if re.fullmatch(rf'{product}(?:\s*=\s*(?:{product}|{numeric}))?', body):
        return re.sub(r'_([0-9]|\{[0-9]+\})',
                      lambda m: m[1].strip('{}').translate(_SUBSCRIPT_DIGITS), body).replace('-', '−')
    return match[0]


def canonical_panel_captions(panel):
    """Represent losslessly portable caption math in the shared scene."""
    changes = {}
    for field in ('headline', 'title', 'key'):
        value = panel.get(field)
        if not isinstance(value, str) or '$' not in value:
            continue
        text, has_math = prepare_label(value)
        if not has_math:
            continue
        portable = re.sub(r'(?<!\\)\$([^$]*)\$', _plain_caption_atom, text)
        if portable != text:
            changes[field] = portable.replace(r'\$', '$')
    return {**panel, **changes} if changes else panel


def unpack_computed_data(panel):
    """Accept the same inputs in a data envelope for the two computed mechanisms."""
    fields = {'butterfly': ('samples', 'k'), 'curvature': ('matrix', 'path')}
    fallback = {'parent-walk':'Finding a Representative', 'successor':'Clockwise Ownership on a Hash Ring','diffusion':'Diffusion on a Weighted Network'}
    kind = panel.get('kind')
    if kind == 'composition':
        panel = normalize_arrangement(panel)
        layout=composition_summary(panel)
        return dict(panel,height=layout['height'],span='full',title=panel.get('title',''),layoutSummary=layout['rows'])
    if kind == 'frames':
        panel=dict(panel,frames=canonical_frame_views(panel.get('frames')))
        title=panel.get('title','')
        if title and prepare_label(title)[1]:
            setup=' · '.join(s for s in (panel.get('setup',''),title) if s)
            panel=dict(panel,title='',setup=setup)
        key=panel.get('key','')
        if isinstance(key,str) and (len(key)>160 or prepare_label(key)[1]):
            footer=' · '.join(s for s in (panel.get('footer',''),key) if s)
            panel=dict(panel,key='',footer=footer)
        return dict(panel,height=frames_height(panel),span='full',title=panel.get('title',''))
    if kind == 'state-rows':
        rows = panel.get('rows')
        columns = panel.get('columns')
        if not isinstance(rows, list) or not 2 <= len(rows) <= 10 or not isinstance(columns, list):
            raise ValueError('Supply column names and 2–10 state rows.')
        return dict(panel, height=(len(rows)+1)*44+70, span='full')
    if isinstance(kind,str) and kind in fallback and 'title' not in panel:
        panel = dict(panel,title=panel.get('headline') or fallback[kind])
    if isinstance(kind,str) and kind in fallback:
        panel = {k:figure_title_case(v) if k in ('headline','title') else v for k,v in panel.items()}
    if isinstance(kind,str) and kind in DRAW and 'title' not in panel:
        panel = dict(panel,title='')
    if panel.get('kind') not in fields or 'data' not in panel:
        return panel
    nested = panel['data']
    if not isinstance(nested, dict) or set(nested) - set((*fields[panel['kind']], 'key')):
        raise ValueError('Unexpected fields in computed panel data.')
    flattened = {k:v for k,v in panel.items() if k != 'data'}
    for k,v in nested.items():
        if k in flattened and flattened[k] != v:
            raise ValueError(f'Conflicting values for {k}.')
        flattened[k] = v
    return flattened


def render(panel):
    panel=canonical_panel_captions(unpack_computed_data(panel))
    panel={k:v for k,v in panel.items() if k!='appearance'}
    encoded=json.dumps(panel,sort_keys=panel.get('kind') not in ('spatial','composition'),separators=(',',':'),allow_nan=False)
    if len(encoded)>60000: raise ValueError('Figure panel is too large.')
    try:
        return _render(encoded)
    except (KeyError,TypeError,IndexError) as err:
        raise ValueError(f'Invalid figure panel field: {err}') from err
