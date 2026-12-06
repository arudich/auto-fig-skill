"""Render shared-coordinate diagrams from scientific data and named objects."""
import math
import re
from functools import lru_cache
from collections import namedtuple

from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextToPath

from curves import sample, values_at
from drawing_roles import read_roles, resolve_tone
from math_labels import TEXT_LOCK, prepare_label, svg_math
from vector_panel import marks_svg


WIDTH, PAD, GUTTER = 1000, 24, 20
TRACK_LABEL_WIDTH = 185
INK, MUTED, GRID = '#243347', '#4e6175', '#dce5ec'
State = namedtuple('State','points origins focus unlabeled marks tracks')
Mark = namedtuple('Mark','kind points label tone')
Track = namedtuple('Track','label x values colors symbols')
FRAME_VIEW_FIELDS = {'label','note','points','move','focus','hide','unlabeled','marks','tracks'}
_text_path = TextToPath()


@lru_cache(maxsize=512)
def text_width(label, size, weight=600, *, family='DejaVu Sans', padding=5):
    label, math_text = prepare_label(label)
    if math_text:
        return float(svg_math(label,size,weight)[1])+min(4,padding)
    with TEXT_LOCK:
        font = FontProperties(family=family,size=size,weight=weight)
        return float(_text_path.get_text_width_height_descent(label,font,False)[0])+padding


def wrap(label, size, width, weight, measure=text_width):
    label, has_math = prepare_label(label.strip())
    if has_math:
        tokens = []
        start, in_math = 0, False
        for match in re.finditer(r'(?<!\\)\$|\s+', label):
            if match.group() == '$':
                in_math = not in_math
            elif not in_math:
                if match.start() > start:
                    tokens.append(label[start:match.start()])
                start = match.end()
        if start < len(label):
            tokens.append(label[start:])
    else:
        tokens = label.split()
    lines, line = [], ''
    for word in tokens:
        following = (line+' '+word).strip()
        if line and measure(following,size,weight)>width:
            lines.append(line)
            line = word
        else:
            line = following
    return [*lines,line] if line else lines


def line_heights(lines, size, weight):
    for line in lines:
        label, has_math = prepare_label(line)
        yield max(size+5, int(svg_math(label,size,weight)[2]+9)) if has_math else size+5


def centered_lines(svg, lines, x, y, size, color=INK, *, weight=700):
    heights = list(line_heights(lines,size,weight))
    cursor = y-sum(heights)/2
    for line, height in zip(lines,heights):
        svg.text(x,cursor+height/2,line,size,color,weight)
        cursor += height


def frame_tone(color):
    from figures import tone
    if color=='black':
        return '#e5ebf0',INK
    if color in ('gray','grey'):
        return tone('neutral')
    return tone(color)


def coordinate(value, functions):
    from figures import number, point
    if isinstance(value,list) and len(value)==2 and isinstance(value[0],str):
        import numpy as np
        name,x=value
        if name not in functions:
            raise ValueError(f'Unknown function {name!r}. Define it in functions.')
        x=number(x)
        return x,number(float(values_at(functions[name],np.asarray(x,dtype=float))))
    return point(value)


def position(value, named, functions):
    if isinstance(value,str):
        if value not in named:
            raise ValueError(f'Unknown point {value!r}. Use a name from points or supply [x,y].')
        return named[value][:2]
    return coordinate(value,functions)


def coordinate_lists(value, functions, roles):
    from figures import words
    if not isinstance(value,dict) or len(value)>36:
        raise ValueError('Use an object with at most 36 named points.')
    result = {}
    for name,entry in value.items():
        words(name,24)
        if not isinstance(entry,list) or len(entry) not in (2,3):
            raise ValueError('Named points use "name":[x,y,optionalTone] or [function,x,optionalTone].')
        x,y=coordinate(entry[:2],functions)
        color=resolve_tone(entry[2],roles) if len(entry)==3 else 'blue'
        frame_tone(color)
        result[name]=(x,y,color)
    return result


def ellipse(data):
    from figures import items, number
    x,y,rx,ry,*angle=map(number,items(data,5,4))
    if min(rx,ry)<=0:
        raise ValueError('Ellipse radii must be positive.')
    theta=math.radians(angle[0]) if angle else 0
    cos,sin=math.cos(theta),math.sin(theta)
    for step in range(73):
        u=rx*math.cos(step*math.tau/72)
        v=ry*math.sin(step*math.tau/72)
        yield (x+u*cos-v*sin,y+u*sin+v*cos)


def read_mark(mark, named, functions, roles):
    from figures import items, point, words
    kind,data,*options=items(mark,4,2)
    if not isinstance(kind,str):
        raise ValueError('Start each mark with its kind.')
    label=words(options[0],160) if options and options[0] is not None else ''
    color=resolve_tone(options[1],roles) if len(options)>1 and options[1] is not None else 'neutral'
    frame_tone(color)
    if kind in ('point','label','value'):
        coordinates=[position(data,named,functions)]
        if kind=='value':
            label=f'{label} {coordinates[0][1]:.5g}'.strip()
    elif kind in ('line','guide','arrow','span','gap','path','area','points'):
        minimum=3 if kind=='area' else 2
        maximum=minimum if kind in ('line','guide','arrow','span','gap') else 72
        coordinates=[position(v,named,functions) for v in items(data,maximum,minimum)]
        if kind == 'gap':
            a, b = coordinates
            dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
            if min(dx, dy) > 1e-8:
                raise ValueError('A gap measures two positions that share x or y.')
            if re.fullmatch(r'[+−-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?',label.strip()):
                label = ''
            label = f'{label} {max(dx, dy):.5g}'.strip()
    elif kind=='ellipse':
        coordinates=list(ellipse(data))
    elif kind=='curve':
        expression,domain=items(data,2,2)
        if isinstance(expression,str):
            expression=functions.get(expression,expression)
        xs,ys=sample(expression,point(domain))
        coordinates=list(zip(xs,ys))
    elif kind=='band':
        import numpy as np

        first,second,domain=items(data,3,3)
        first=functions.get(first,first) if isinstance(first,str) else str(first)
        second=functions.get(second,second) if isinstance(second,str) else str(second)
        xs,ys=sample(first,point(domain))
        other=values_at(second,xs)
        coordinates=list(zip(xs,np.maximum(ys,other)))+list(zip(xs[::-1],np.minimum(ys,other)[::-1]))
    elif kind=='map':
        import numpy as np
        vertices,expr_x,expr_y=items(data,3,3)
        points=[position(v,named,functions) for v in items(vertices,24,2)]
        spans=[np.linspace(p,q,97,endpoint=False) for p,q in zip(points,points[1:])]
        x,y=np.concatenate([*spans,[points[-1]]]).T
        coordinates=list(zip(values_at(expr_x,x,y=y),values_at(expr_y,x,y=y)))
    elif kind=='projection':
        p,a,b=(position(v,named,functions) for v in items(data,3,3))
        dx,dy=b[0]-a[0],b[1]-a[1]
        length=dx*dx+dy*dy
        if not length:
            raise ValueError('A projection line needs distinct endpoints.')
        t=((p[0]-a[0])*dx+(p[1]-a[1])*dy)/length
        coordinates=[p,(a[0]+t*dx,a[1]+t*dy)]
    else:
        raise ValueError('Unknown frames mark. Use point, points, label, value, line, guide, arrow, span, gap, path, area, ellipse, curve, band, map or projection.')
    return Mark(kind,coordinates,label,color)


def read_track(track,named,roles):
    from figures import items, number, words
    if not isinstance(track,dict):
        raise ValueError('Each track needs a label, sample positions and states.')
    at=items(track.get('at'),32,2)
    values=[words(v,24) for v in items(track.get('states'),32,2)]
    x=[]
    for value in at:
        if isinstance(value,str) and value not in named:
            raise ValueError(f'Unknown track point {value!r}.')
        x.append(named[value][0] if isinstance(value,str) else number(value))
    if len(x)!=len(values) or any(a>=b for a,b in zip(x,x[1:])):
        raise ValueError('Track states need one strictly increasing x coordinate per state.')
    supplied=track.get('colors',{})
    unique=list(dict.fromkeys(values))
    if not isinstance(supplied,dict) or len(supplied)>32:
        raise ValueError('Track colors map state text to a tone.')
    default=('neutral','blue','orange','purple') if len(unique)<=4 else ('neutral',)*len(unique)
    colors={v:frame_tone(resolve_tone(supplied.get(v,default[i]),roles)) for i,v in enumerate(unique)}
    symbols=track_symbols(track,values)
    return Track(words(track.get('label',''),40),x,values,colors,symbols)


def track_symbols(track,values):
    symbols=track.get('symbols',{})
    if (not isinstance(symbols,dict) or set(symbols)-set(values) or
            not all(isinstance(s,str) and 1<=len(s.strip())<=4 for s in symbols.values()) or
            len(set(symbols.values()))!=len(symbols)):
        raise ValueError('Track symbols map a known state to a distinct label of up to four characters.')
    return symbols


def canonical_frame_views(value):
    from figures import items
    frames=[]
    # A chart with only shared marks is one unlabeled view.
    for view in items([{}] if value is None else value,4):
        if not isinstance(view,dict):
            raise ValueError('Each frame must be an object.')
        if 'add' in view:
            if 'marks' in view and view['marks']!=view['add']:
                raise ValueError('Use marks for the local drawing operations in a view.')
            view=dict(view)
            view['marks']=view.pop('add')
        unknown=set(view)-FRAME_VIEW_FIELDS
        if unknown:
            raise ValueError('Unknown view field '+repr(sorted(unknown)[0])+'. Use marks for local drawing operations.')
        frames.append(view)
    return frames


def states(panel,roles):
    from figures import items
    functions=panel.get('functions',{})
    if (not isinstance(functions,dict) or len(functions)>12
            or not all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,23}',key) and isinstance(value,str)
                       for key,value in functions.items())):
        raise ValueError('Supply up to twelve named mathematical functions as "name":"expression in x".')
    original=coordinate_lists(panel.get('points',{}),functions,roles)
    base=items(panel.get('base',[]),40,0)
    for frame in items(panel['frames'],4):
        if not isinstance(frame,dict):
            raise ValueError('Each frame must be an object.')
        points={**original,**coordinate_lists(frame.get('points',{}),functions,roles)}
        moves=frame.get('move',{})
        if not isinstance(moves,dict) or moves.keys()-points.keys():
            raise ValueError('Move only named points that exist in this frame.')
        origins={}
        for name,value in moves.items():
            x,y,color=points[name]
            new=coordinate(value,functions)
            if new != (x,y):
                origins[name]=(x,y)
                points[name]=(*new,color)
        hidden=items(frame.get('hide',[]),36,0)
        focus=items(frame.get('focus',[]),12,0)
        unlabeled=items(frame.get('unlabeled',[]),36,0)
        if not all(isinstance(name,str) and name in points for name in [*hidden,*focus,*unlabeled]):
            raise ValueError('Use existing point names in focus, hide and unlabeled.')
        unlabeled = set(unlabeled) | {name for name in points if not name.strip()}
        marks=[read_mark(mark,points,functions,roles) for mark in [*base,*items(frame.get('marks',[]),64,0)]]
        visible={name:p for name,p in points.items() if name not in hidden}
        tracks=[read_track(t,points,roles) for t in items(frame.get('tracks',[]),4,0)]
        yield State(visible,{name:p for name,p in origins.items() if name in visible},focus,unlabeled,marks,tracks)


def limits(panel, frames):
    from figures import number, items
    if 'limits' in panel:
        low,high,bottom,top=map(number,items(panel['limits'],4,4))
        if high-low<1e-12 or top-bottom<1e-12:
            raise ValueError('Use increasing [xmin,xmax,ymin,ymax] limits.')
        return low,high,bottom,top
    positions=[p[:2] for state in frames for p in [*state.points.values(),*state.origins.values()]]
    positions.extend(p for state in frames for mark in state.marks for p in mark.points)
    if not positions:
        raise ValueError('Draw at least one point or mark in the frames.')
    xs,ys=zip(*positions)
    xs=(*xs,*(x for state in frames for track in state.tracks for x in track.x))
    def bounds(values):
        lo,hi=min(values),max(values)
        pad=max((hi-lo)*.13,1e-12) if hi>lo else .8
        return lo-pad,hi+pad
    return (*bounds(xs),*bounds(ys))


def steps(lo,hi):
    approx=(hi-lo)/4
    magnitude=10**math.floor(math.log10(approx))
    stride=min((magnitude*x for x in (1,2,2.5,5,10)),key=lambda x:abs(math.log(x/approx)))
    return [0 if i==0 else i*stride for i in range(math.ceil(lo/stride),math.floor(hi/stride)+1)]


def box_overlaps(a,b):
    return max(a[0],b[0])<min(a[2],b[2]) and max(a[1],b[1])<min(a[3],b[3])


def label_box(x,y,width,height):
    return x-width/2-2,y-height/2,x+width/2+2,y+height/2


def stroke_samples(points):
    if len(points)>=20:
        return points[::max(1,len(points)//180)]
    samples=[]
    for (x,y),(u,v) in zip(points,points[1:]):
        samples.extend((x+(u-x)*i/12,y+(v-y)*i/12) for i in range(12))
    return samples


def arrow_segment(a, b, start_padding, end_padding):
    distance = math.dist(a,b)
    if distance == 0:
        return a,b
    start = min(start_padding,distance*.23)/distance
    end = min(end_padding,distance*.33)/distance
    return (tuple(u+(v-u)*start for u,v in zip(a,b)),
            tuple(v+(u-v)*end for u,v in zip(a,b)))


def place_label(anchor, width, height, bounds, obstacles, strokes, *, tight=False, avoid_strokes=False):
    x,y=anchor
    distances=(8,18,30,48,70) if tight else (13,25,38,54,76)
    best=None
    for dist in distances:
        for dx,dy in ((1,-1),(-1,-1),(1,1),(-1,1),(0,-1),(0,1),(1,0),(-1,0)):
            tx=x+dx*(width/2+dist)
            ty=y+dy*dist
            rect=label_box(tx,ty,width,height)
            if (rect[0]<bounds[0] or rect[1]<bounds[1] or rect[2]>bounds[2] or rect[3]>bounds[3]):
                continue
            hits=sum(box_overlaps(rect,b) for b in obstacles)
            lines=sum(any(rect[0]<=px<=rect[2] and rect[1]<=py<=rect[3] for px,py in path) for path in strokes)
            score=(hits,lines,dist)
            if best is None or score<best[0]:
                best=score,(tx,ty),rect
            if not hits and not lines:
                return (tx,ty),rect
    # A wide annotation near an endpoint can run out of local candidates.
    # Search the plot before covering a label or obscuring a protected trace.
    low_x,low_y=bounds[0]+width/2+2,bounds[1]+height/2
    high_x,high_y=bounds[2]-width/2-2,bounds[3]-height/2
    if (best is None or best[0][0] or (avoid_strokes and best[0][1])) and low_x<=high_x and low_y<=high_y:
        xs=[low_x+i*28 for i in range(int((high_x-low_x)/28)+1)]+[high_x]
        ys=[low_y+i*18 for i in range(int((high_y-low_y)/18)+1)]+[high_y]
        locations=sorted(((tx,ty) for ty in ys for tx in xs),key=lambda p:math.dist(anchor,p))
        for tx,ty in locations:
            rect=label_box(tx,ty,width,height)
            if any(box_overlaps(rect,b) for b in obstacles):
                continue
            lines=sum(any(rect[0]<=px<=rect[2] and rect[1]<=py<=rect[3] for px,py in path) for path in strokes)
            score=(0,lines,math.dist(anchor,(tx,ty)))
            if best is None or score<best[0]:
                best=score,(tx,ty),rect
            if not lines:
                return best[1],best[2]
    if best:
        return best[1],best[2]
    tx=min(bounds[2]-width/2-2,max(bounds[0]+width/2+2,x))
    ty=min(bounds[3]-height/2,max(bounds[1]+height/2,y))
    return (tx,ty),label_box(tx,ty,width,height)


class Svg:
    def __init__(self):
        self.marks=[]

    def draw(self,tag,**attrs):
        self.marks.append([tag,attrs,''])

    def text(self,x,y,value,size=17,color=INK,weight=600,anchor='middle'):
        if value:
            self.marks.append(['text',{'x':x,'y':y,'fill':color,'font-size':size,'font-weight':weight,
                                       'text-anchor':anchor,'dominant-baseline':'middle'},value])

    def line(self,a,b,color=GRID,width=1.2,arrow=False,dash=False):
        attrs={'x1':a[0],'y1':a[1],'x2':b[0],'y2':b[1],'stroke':color,'stroke-width':width}
        if arrow:attrs['marker-end']='url(#arrow)'
        if dash:attrs['stroke-dasharray']='5 5'
        self.draw('line',**attrs)

    def dot(self,p,size,fill,stroke='none',width=1.5):
        self.draw('circle',cx=p[0],cy=p[1],r=size,fill=fill,stroke=stroke,**{'stroke-width':width})

    def span(self,a,b,color):
        length=math.dist(a,b)
        if not length:
            return
        dx,dy=(b[1]-a[1])*5/length,(a[0]-b[0])*5/length
        self.line(a,b,color,2)
        for x,y in (a,b):
            self.line((x-dx,y-dy),(x+dx,y+dy),color,2)

    def path(self,points,color,width,fill='none',closed=False):
        tag='polygon' if closed else 'polyline'
        self.draw(tag,points=' '.join(f'{x:.2f},{y:.2f}' for x,y in points),fill=fill,stroke=color,
                  **{'stroke-width':width,'stroke-linejoin':'round','stroke-linecap':'round'})


def paint_gap(svg, points, bounds, color):
    a, b = points
    if math.dist(a, b) < .5:
        return points
    axis = 0 if abs(a[0] - b[0]) < abs(a[1] - b[1]) else 1
    lo, hi = bounds[axis], bounds[axis + 2]
    origin = (a[axis] + b[axis]) / 2
    lift = 14 if hi - origin >= origin - lo else -14
    offsets = [(x + lift, y) if axis == 0 else (x, y + lift) for x, y in points]
    for actual, moved in zip(points, offsets):
        svg.line(actual, moved, color, 1.2, dash=True)
    svg.span(*offsets, color)
    return offsets


def paint(svg, frame, width, height, domain, axis, equal, *, track_column=False):
    xmin,xmax,ymin,ymax=domain
    tick_size=16 if track_column else 13
    axis_size=17 if track_column else 15
    axis_weight=700 if track_column else 600
    x_lines=wrap(axis[0],axis_size,width-48,axis_weight)
    bottom=height-34-19*len(x_lines) if x_lines else height-12
    y_lines=wrap(axis[1],axis_size,bottom-28,axis_weight)
    ys=steps(ymin,ymax) if y_lines else []
    tick_width=max((text_width(f'{v:.5g}',tick_size,600 if track_column else 500) for v in ys),default=0)
    left=max(50,tick_width+16+18*len(y_lines)) if y_lines else 18
    axis_left=left
    if track_column:
        left=max(left,TRACK_LABEL_WIDTH)
    top,right=12,width-(18 if any(axis) else 12)
    references=reference_labels(frame,domain) if track_column else {}
    if references:
        name_width=max(text_width(line,17,700) for lines in references.values() for line in lines)
        right-=min(202,name_width+26)
    sx,sy=(right-left)/(xmax-xmin),(bottom-top)/(ymax-ymin)
    if equal:
        scale=min(sx,sy)
        left+=((sx-scale)*(xmax-xmin))/2
        top+=((sy-scale)*(ymax-ymin))/2
        sx=sy=scale
        right,bottom=left+sx*(xmax-xmin),top+sy*(ymax-ymin)
    def xy(p):
        return float(left+(p[0]-xmin)*sx),float(top+(ymax-p[1])*sy)
    samples=sorted({x for track in frame.tracks for x in track.x if xmin<=x<=xmax})
    cell_ticks=track_column and len(samples)<=12 and all(
        (b-a)*sx>=34 for a,b in zip(samples,samples[1:]))
    if track_column:
        for mark in frame.marks:
            if mark.kind in ('area','band'):
                fill,color=frame_tone(mark.tone)
                svg.path([xy(p) for p in mark.points],color,1.4,fill,True)
        track_height=sum(track_layout(t.label,t.values,width,True,t.symbols)[2] for t in frame.tracks)
        highlight_samples(svg,frame,samples,xy,left,right,top,height+track_height)
    if x_lines:
        for v in samples if cell_ticks else steps(xmin,xmax):
            x,_=xy((v,0))
            svg.line((x,top),(x,bottom))
            svg.text(x,bottom+16,f'{v:.5g}',tick_size,MUTED,700 if track_column else 500)
        svg.line((left,bottom),(right,bottom),MUTED)
        for i,line in enumerate(x_lines):
            svg.text((left+right)/2,bottom+36+i*19,line,axis_size,weight=axis_weight)
    if y_lines:
        for v in ys:
            _,y=xy((0,v))
            svg.line((left,y),(right,y))
            svg.text(left-10,y,f'{v:.5g}',tick_size,MUTED,600 if track_column else 500,'end')
        svg.line((left,top),(left,bottom),MUTED)
        y=(top+bottom)/2
        for i,line in enumerate(y_lines):
            x=12+left-axis_left+i*18
            svg.marks.append(['text',{'x':x,'y':y,'fill':INK,'font-size':axis_size,'font-weight':axis_weight,
                                      'text-anchor':'middle','dominant-baseline':'middle',
                                      'transform':f'rotate(-90 {x} {y})'},line])
    label_area=(left+1 if y_lines else 4,1,width-4,bottom-1 if x_lines else height-1)
    spots,strokes,labels=[],[],[]
    explicit_dots={}
    def visible(p):
        return left-1<=p[0]<=right+1 and top-1<=p[1]<=bottom+1
    dot_radii = {xy(p): 10 if name in frame.focus else 6 for name,p in frame.points.items()}
    for mark in frame.marks:
        if mark.kind in ('point','points'):
            for p in mark.points:
                dot_radii.setdefault(xy(p),6)
    for mark in sorted(frame.marks,key=lambda m:m.kind not in ('area','band')):
        fill,color=frame_tone(mark.tone)
        points=[xy(p) for p in mark.points]
        filled=mark.kind in ('area','band')
        if mark.kind in ('point','points'):
            for x,y in points:
                explicit_dots[(x,y)]=color
        elif mark.kind in ('line','guide','arrow','projection'):
            arrow=mark.kind in ('arrow','projection')
            if arrow:
                a,b=points
                start=dot_radii[a]+1 if a in dot_radii else 0
                end=max(dot_radii.get(b,0),4 if mark.kind=='projection' else 0)
                segment=arrow_segment(a,b,start,end+2 if end else 0)
            else:
                segment=points
            weight=2 if mark.kind=='guide' else 3.5
            svg.line(*segment,color,width=weight if track_column else 2.4,arrow=arrow,dash=mark.kind=='guide')
            if mark.kind=='projection':
                svg.dot(points[-1],4,'#ffffff',color,2)
        elif mark.kind=='span':
            svg.span(*points,color)
        elif mark.kind == 'gap':
            points = paint_gap(svg, points, (left,top,right,bottom), color)
        elif mark.kind not in ('label','value') and (not track_column or not filled):
            svg.path(points,color,4 if track_column and not filled else 2.2,
                     fill if filled else 'none',filled)
        if len(points)>1 and mark.kind!='points':
            strokes.append(stroke_samples(points))
        if mark.label and id(mark) not in references:
            witness=(points[len(points)//4],points[-1-len(points)//4]) if mark.kind=='band' else points
            anchor=(tuple(sum(pair)/2 for pair in zip(*witness)) if mark.kind in ('line','arrow','projection','guide','span','gap','band')
                    else points[len(points)//2])
            if visible(anchor):
                labels.append((anchor,mark.label,color,mark.kind=='label'))
    named_dots={}
    for name,p in frame.points.items():
        at=xy(p)
        if visible(at):
            named_dots.setdefault(at,[]).append((name,frame_tone(p[2])[1]))
    for at,group in named_dots.items():
        explicit=explicit_dots.pop(at,None)
        if explicit is not None and len(group)==1:
            group=[(group[0][0],explicit)]
        for name,color in group:
            if name in frame.origins:
                origin=xy(frame.origins[name])
                distance=math.dist(origin,at)
                if distance>10:
                    edge=tuple(b+(a-b)*7/distance for a,b in zip(origin,at))
                    svg.line(origin,edge,color,width=2,arrow=True,dash=True)
                svg.dot(origin,5,'#ffffff',color)
            if name in frame.focus:
                svg.dot(at,10,'#ffffff',color,2)
            if name not in frame.unlabeled:
                labels.append((at,name,color,False))
        colors=list(dict.fromkeys(color for _,color in group))
        if explicit and explicit not in colors:
            colors.append(explicit)
        visible_colors=colors[:3]
        for i,color in enumerate(visible_colors):
            svg.dot(at,5.5+2*(len(visible_colors)-i-1),color,'#ffffff',1)
        spots.append((at[0]-9,at[1]-9,at[0]+9,at[1]+9))
    for (x,y),color in explicit_dots.items():
        svg.dot((x,y),5.5,color,'#ffffff')
        spots.append((x-8,y-8,x+8,y+8))
    for at,label,color,free in labels:
        target_width=min(285,(right-left)*.72)
        size,weight=(19,700) if track_column else (16,600)
        lines=wrap(label,size,target_width,weight)
        if not lines:
            continue
        w=max(text_width(line,size,weight) for line in lines)
        line_height=size+6
        label_height=line_height*len(lines)
        natural=label_box(*at,w,label_height)
        if (free and natural[0]>=label_area[0] and natural[1]>=label_area[1]
                and natural[2]<=label_area[2] and natural[3]<=label_area[3]
                and not any(box_overlaps(natural, spot) for spot in spots)):
            just,box=at,natural
        else:
            just,box=place_label(at,w,label_height,label_area,spots,strokes,tight=free)
        if just!=at and math.dist(just,at)>w/2+33:
            svg.line(at,just,color,.85)
        svg.draw('rect',x=box[0],y=box[1]+1,width=box[2]-box[0],height=label_height-2,rx=3,fill='#ffffff',opacity=.95)
        for i,line in enumerate(lines):
            svg.text(just[0],box[1]+(i+.5)*line_height,line,size,color,weight)
        spots.append(box)
    if references:
        paint_reference_labels(svg,frame.marks,references,xy,right,width,bottom)
    top=height
    for track in frame.tracks:
        draw_track(svg,track,[xy((x,ymin))[0] for x in track.x],left,right,top,width,track_column)
        top+=track_layout(track.label,track.values,width,track_column)[2]


def highlight_samples(svg,frame,samples,xy,left,right,top,bottom):
    for x,tone in {frame.points[key][0]:frame.points[key][2]
                   for key in frame.focus if key in frame.points}.items():
        if x not in samples:
            continue
        at=xy((x,0))[0]
        neighbors=[abs(xy((u,0))[0]-at) for u in samples if u!=x]
        half=min(31,min(neighbors,default=75)*.38)
        edge_low,edge_high=max(left-12,at-half),min(right+12,at+half)
        if edge_high>edge_low:
            svg.draw('rect',x=edge_low,y=top,width=edge_high-edge_low,height=bottom-top,
                     fill=frame_tone(tone)[0],opacity=.52)


def reference_labels(frame,domain):
    low,high,minimum,maximum=domain
    return {id(mark):wrap(mark.label,17,165,700) for mark in frame.marks
            if mark.kind=='guide' and mark.label and mark.label.strip()
            and mark.points[0][1]==mark.points[1][1]
            and minimum<=mark.points[0][1]<=maximum
            and abs(mark.points[1][0]-mark.points[0][0])>=(high-low)*.7}


def paint_reference_labels(svg,marks,labels,xy,right,width,bottom):
    gutter=[]
    for mark in sorted((m for m in marks if id(m) in labels),key=lambda m:-m.points[0][1]):
        lines=labels[id(mark)]
        size=17
        w=max(text_width(line,size,700) for line in lines)
        if w>width-right-15:
            size=max(12,int(size*(width-right-15)/w))
            w=max(text_width(line,size,700) for line in lines)
        _,y=xy(mark.points[0])
        anchor=(right+10+w/2,y)
        height=21*len(lines)
        x,center=anchor
        box=label_box(x,center,w,height)
        bounds=(right+5,2,width-4,bottom-1)
        if box[1]<bounds[1] or box[3]>bounds[3] or any(box_overlaps(box,b) for b in gutter):
            (x,center),box=place_label(anchor,w,height,bounds,gutter,[],tight=True)
        _,color=frame_tone(mark.tone)
        if abs(center-y)>3:
            svg.line((right,y),(box[0]-1,center),color,1)
        for i,line in enumerate(lines):
            svg.text(x-w/2,center+21*(i-(len(lines)-1)/2),line,size,color,700,'start')
        gutter.append(box)


def track_layout(label,values,width,track_column=False,symbols=None):
    symbols=symbols or {}
    key='  ·  '.join(f'{symbols.get(v,i)} {v}' for i,v in enumerate(dict.fromkeys(values),1))
    if track_column:
        title=wrap(label,20,TRACK_LABEL_WIDTH-27,700)
        legend=wrap(key,14,width-30,600)
        return title,legend,max(40,24*len(title)+12)+18*len(legend)
    title=wrap(label,15,width-30,700)
    legend=wrap(key,13,width-30,600)
    return title,legend,28+18*(len(title)+len(legend))


def draw_track(svg,track,centers,left,right,top,width,track_column=False):
    title,legend,_=track_layout(track.label,track.values,width,track_column,track.symbols)
    if track_column:
        row_height=max(40,24*len(title)+12)
        center=top+row_height/2
        for i,line in enumerate(title):
            svg.text(14,center+24*(i-(len(title)-1)/2),line,20,INK,700,'start')
        chip_height,chip_size=30,17
        y=center-chip_height/2
    else:
        for i,line in enumerate(title):
            svg.text(14,top+10+18*i,line,15,INK,700,'start')
        chip_height,chip_size=20,13
        y=top+18*len(title)+2
    edges=[max(left-12,centers[0]-(centers[1]-centers[0])/2),
           *((a+b)/2 for a,b in zip(centers,centers[1:])),
           min(right+12,centers[-1]+(centers[-1]-centers[-2])/2)]
    numbers={value:i for i,value in enumerate(track.colors,1)}
    dense=bool(track.symbols)
    for a,b,x,value in zip(edges,edges[1:],centers,track.values):
        chip_width=min(82,max(5,2*min(x-a,b-x)-4))
        fill,ink=track.colors[value]
        svg.draw('rect',x=x-chip_width/2,y=y,width=chip_width,height=chip_height,rx=4,fill=fill,stroke=ink,**{'stroke-width':1})
        short_label=track.symbols.get(value,value)
        minimum=14 if track_column else 12
        fit=next((size for size in range(chip_size,minimum-1,-1) if text_width(short_label,size,700)+2<=chip_width),0)
        if fit:
            svg.text(x,y+chip_height/2,short_label,fit,ink,700)
        else:
            dense=True
            if chip_width>=12:
                svg.text(x,y+chip_height/2,str(numbers[value]),11,ink,700)
    if dense:
        for i,line in enumerate(legend):
            legend_y=top+row_height+3 if track_column else y+33
            svg.text(14,legend_y+i*18,line,14 if track_column else 13,MUTED,600,'start')


def prepare_frames(panel,canvas_width=WIDTH):
    from figures import items, words
    frames=items(panel['frames'],4)
    if not all(isinstance(frame,dict) for frame in frames):
        raise ValueError('Each frame must be an object.')
    layout=panel.get('layout','row' if len(frames)<=3 else 'grid')
    if layout not in ('row','grid','stack') or (layout=='row' and len(frames)>3):
        raise ValueError('Use row for up to 3 views, grid for two columns, or stack for reading down.')
    columns={'row':len(frames),'grid':min(2,len(frames)),'stack':1}[layout]
    width=(canvas_width-2*PAD-(columns-1)*GUTTER)/columns
    track_column=canvas_width>=720 and len(frames)==1 and len(items(frames[0].get('tracks',[]),4,0))>1
    plot_height=285 if track_column else 260 if columns==3 else 300 if columns==2 else 330
    heads=[wrap(words(f.get('label',''),120),21,width-28,700) for f in frames]
    notes=[wrap(words(f.get('note',''),400),17,width-32,600) for f in frames]
    heading_height=max(1,max(map(len,heads)))*25+12 if any(heads) else 10
    rows=[]
    track_heights=[]
    for start in range(0,len(frames),columns):
        count=max(map(len,notes[start:start+columns]))
        heights=[]
        for f in frames[start:start+columns]:
            tracks=items(f.get('tracks',[]),4,0)
            if not all(isinstance(t,dict) for t in tracks):
                raise ValueError('Each track needs a label, sample positions and states.')
            spans=[]
            for track in tracks:
                label=words(track.get('label',''),40)
                values=[words(v,24) for v in items(track.get('states'),32,2)]
                spans.append(track_layout(label,values,width,track_column,track_symbols(track,values))[2])
            heights.append(sum(spans))
        track_heights.append(max(heights))
        rows.append(heading_height+plot_height+track_heights[-1]+(14+21*count if count else 10))
    setup=wrap(words(panel.get('setup',''),480),19,canvas_width-2*PAD,600)
    footer=wrap(words(panel.get('footer',''),480),17,canvas_width-2*PAD-24,600)
    return columns,width,plot_height,heading_height,heads,notes,track_heights,track_column,rows,setup,footer


def frames_height(panel,*,canvas_width=WIDTH):
    *_,rows,setup,footer=prepare_frames(panel,canvas_width)
    return sum(rows)+len(rows)*GUTTER+7+len(setup)*27+(len(footer)*22+15 if footer else 0)


def frames_svg(panel,*,canvas_width=WIDTH,roles=None,embedded=False):
    from figures import words
    palette=read_roles(panel.get('roles',{})) if roles is None else roles
    parsed=list(states(panel,palette))
    domain=limits(panel,parsed)
    axis=(words(panel.get('x',''),120),words(panel.get('y',''),120))
    equal=panel.get('equal',not any(axis))
    if type(equal) is not bool:
        raise ValueError('Use true or false for equal scales.')
    columns,width,plot_height,head_h,heads,notes,track_heights,track_column,rows,setup,footer=prepare_frames(panel,canvas_width)
    svg=Svg()
    for n,line in enumerate(setup):
        svg.text(canvas_width/2,14+n*27,line,19,MUTED)
    for i,frame in enumerate(parsed):
        row,col=divmod(i,columns)
        left=PAD+col*(width+GUTTER)
        y=7+len(setup)*27+sum(rows[:row])+row*GUTTER
        if not embedded or len(parsed)>1:
            svg.draw('rect',x=left,y=y,width=width,height=rows[row],rx=10,fill='#ffffff',stroke=GRID,**{'stroke-width':1.4})
        for n,line in enumerate(heads[i]):
            svg.text(left+14,y+16+n*25,line,21,INK,700,'start')
        plot_top=y+head_h
        visual_height=plot_height+track_heights[row]
        svg.draw('viewport',x=left,y=plot_top,width=width,height=visual_height)
        paint(svg,frame,width,plot_height,domain,axis,equal,track_column=track_column)
        svg.draw('endViewport')
        if notes[i]:
            svg.line((left+12,plot_top+visual_height),(left+width-12,plot_top+visual_height))
            for n,line in enumerate(notes[i]):
                svg.text(left+16,plot_top+visual_height+14+n*21,line,17,MUTED,600,'start')
    footer_y=sum(rows)+len(rows)*GUTTER+7+len(setup)*27
    for n,line in enumerate(footer):
        svg.text(PAD+12,footer_y+6+n*22,line,17,MUTED,600,'start')
    return marks_svg(svg.marks,footer_y+(len(footer)*22+15 if footer else 0),canvas_width=canvas_width)
