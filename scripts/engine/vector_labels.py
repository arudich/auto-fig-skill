"""Place named vector callouts near their evidence, with measured label bounds."""
from collections import defaultdict
from functools import lru_cache, partial
import math
import re
from matplotlib.font_manager import FontProperties, findfont

from evidence_frames import (
    INK, Svg, box_overlaps, centered_lines, line_heights,
    place_label, stroke_samples, text_width, wrap,
)
from math_labels import math_clauses


def labels_collide(p, q, formulas=0):
    """Whether two label boxes put letters on letters. formulas counts the typeset formulas among them.

    A plain label's line box is taller than its letters, so two stacked lines can share a thin
    strip of their boxes without touching. A formula's box is its ink, so any shared strip is a
    collision. The renderer's label mover and the layout audit both use this rule.
    """
    strip = (max(3, .28 * min(p[3] - p[1], q[3] - q[1])), 4, 1)[formulas]
    return min(p[2], q[2]) - max(p[0], q[0]) > 3 and min(p[3], q[3]) - max(p[1], q[1]) > strip


def labels_run_together(p, q):
    """Whether two labels on one line have no space between them, so they read as one."""
    height = min(p[3] - p[1], q[3] - q[1])
    gap = max(p[0], q[0]) - min(p[2], q[2])
    return min(p[3], q[3]) - max(p[1], q[1]) > .5 * height and -3 <= gap < min(6, .3 * height)


def text_box(attrs, label):
    try:
        x,y = float(attrs.get('x',0)),float(attrs.get('y',0))
        size,weight = float(attrs.get('font-size',16)),attrs.get('font-weight',400)
        weight=int(weight) if str(weight).isdigit() else weight
        width = text_width(label,size,weight,family=boxed_font_family(),padding=0)
        width = float(attrs.get('textLength',width))   # A label the renderer fitted to a frame.
        height = sum(line_heights([label],size,weight))
    except (TypeError,ValueError):
        return None
    left = x - {'middle':.5,'end':1}.get(attrs.get('text-anchor'),0)*width
    top = y-height/2 if attrs.get('dominant-baseline') in ('middle','central') else y-height
    box = left-3,top-2,left+width+3,top+height+2
    if not attrs.get('transform'):
        return box
    # A turned label, such as the title of a vertical axis: the box of the turned rectangle.
    turn = re.fullmatch(r'\s*rotate\(\s*(-?[\d.]+)(?:[\s,]+(-?[\d.]+)[\s,]+(-?[\d.]+))?\s*\)\s*',attrs['transform'])
    if not turn:
        return None   # Any other transform puts the label where this cannot measure it.
    angle,cx,cy = math.radians(float(turn.group(1))),float(turn.group(2) or 0),float(turn.group(3) or 0)
    corners = [(cx+(px-cx)*math.cos(angle)-(py-cy)*math.sin(angle),cy+(px-cx)*math.sin(angle)+(py-cy)*math.cos(angle))
               for px in box[::2] for py in box[1::2]]
    return min(c[0] for c in corners),min(c[1] for c in corners),max(c[0] for c in corners),max(c[1] for c in corners)


def shape_box(tag, attrs, area):
    try:
        if tag=='rect':
            x,y,w,h = (float(attrs[k]) for k in ('x','y','width','height'))
        elif tag in ('circle','ellipse'):
            x,y = (float(attrs[k]) for k in ('cx','cy'))
            rx = float(attrs.get('r',attrs.get('rx')))
            ry = float(attrs.get('r',attrs.get('ry')))
            x,y,w,h = x-rx,y-ry,2*rx,2*ry
        else:
            return None
        if 0 < w*h < area*.13:
            return x-2,y-2,x+w+2,y+h+2
    except (TypeError,ValueError,KeyError):
        return None
    return None


def shape_stroke(tag, attrs):
    try:
        if tag=='line':
            first = (float(attrs.get('x1',attrs.get('x',0))),float(attrs.get('y1',attrs.get('y',0))))
            last = (float(attrs.get('x2',0)),float(attrs.get('y2',0)))
            return stroke_samples([first,last])
        if tag in ('polyline', 'dataPolyline', 'polygon'):
            numbers = [float(x) for x in re.split(r'[,\s]+',attrs.get('points','').strip()) if x]
            points = list(zip(numbers[::2], numbers[1::2]))
            if tag == 'polygon' and points:
                points.append(points[0])
            return stroke_samples(points)
    except (TypeError,ValueError):
        return []
    return []


def placed_callouts(marks, width, height):
    count = sum(tag=='callout' for tag,_,_ in marks)
    if not count:
        return marks
    if count>24:
        raise ValueError('Use at most 24 callouts in one view.')
    obstacles=[]
    strokes=[]
    area=width*height
    for tag,attrs,text in marks:
        if not isinstance(attrs,dict):
            continue
        box=text_box(attrs,text) if tag=='text' else shape_box(tag,attrs,area)
        if box is not None:
            obstacles.append(box)
        if len(strokes)<240 and attrs.get('stroke','none')!='none':
            path = shape_stroke(tag,attrs)
            if path:
                strokes.append(path)
    additions = []
    for tag,attrs,text in marks:
        if tag!='callout':
            continue
        if not isinstance(attrs,dict) or set(attrs)-{'x','y','fill'}:
            raise ValueError('A vector callout needs one point, a color, and a label.')
        try:
            anchor=tuple(float(attrs[k]) for k in ('x','y'))
        except (KeyError,ValueError,TypeError):
            raise ValueError('A vector callout needs one finite anchor point.') from None
        if (not all(math.isfinite(x) for x in anchor) or not (0<=anchor[0]<=width and 0<=anchor[1]<=height)
                or not text.strip() or len(text)>140):
            raise ValueError('Place a callout at a point inside its view and use up to 140 characters.')
        lines=wrap(text,18,min(235,width-24),700)
        label_width=max(text_width(line,18,700) for line in lines)+6
        label_height=sum(line_heights(lines,18,700))+4
        location, box = place_label(anchor, label_width, label_height, (8,8,width-8,height-8),
                                    obstacles, strokes, avoid_strokes=True)
        if (box[0]<8 or box[1]<8 or box[2]>width-8 or box[3]>height-8 or
                any(box_overlaps(box,other) for other in obstacles)):
            raise ValueError(f'No clear space remains for callout {text!r}. Give its view more room.')
        obstacles.append(box)
        svg=Svg()
        ink=attrs.get('fill',INK)
        x1,y1,x2,y2=box
        end=(min(x2,max(x1,anchor[0])),min(y2,max(y1,anchor[1])))
        length = math.dist(anchor, end)
        if length > 2:
            if length <= 50:
                svg.line(anchor, end, '#ffffff', 5)
            svg.line(anchor, end, ink, 1.6, dash=length > 50)
        svg.draw('rect',x=x1,y=y1,width=x2-x1,height=y2-y1,rx=3,fill='#ffffff')
        centered_lines(svg,lines,*location,18,ink)
        additions.extend(svg.marks)
    return [mark for mark in marks if mark[0]!='callout']+additions


def map_viewports(marks, width, height, transform):
    generated=[]
    scope=[]
    current=(width,height)
    for mark in marks:
        tag,attrs,_=mark
        if tag in ('viewport','endViewport'):
            generated.extend(transform(scope,*current))
            generated.append(mark)
            scope=[]
            current = (attrs['width'],attrs['height']) if tag=='viewport' else (width,height)
        else:
            scope.append(mark)
    generated.extend(transform(scope,*current))
    return generated


def expand_callouts(marks, width, height):
    return map_viewports(marks,width,height,placed_callouts)


@lru_cache(maxsize=1)
def boxed_font_family():
    for family in ('Arial', 'Liberation Sans'):
        try:
            findfont(FontProperties(family=family), fallback_to_default=False)
        except ValueError:
            continue
        return family
    return 'DejaVu Sans'


class TextBoxOverflow(ValueError):
    pass


def boxed_text(attrs, label, width, height, top=False):
    keys = {'x','y','width','height','size','minSize','weight','color','align'}
    if (not isinstance(attrs, dict) or set(attrs) != keys or not isinstance(label, str)
            or not label.strip() or len(label) > 420):
        raise ValueError('Give textBox a rectangle and a short readable label.')
    x, y, w, h = (attrs[key] for key in ('x','y','width','height'))
    if (not all(type(v) in (int,float) and math.isfinite(v) for v in (x,y,w,h)) or
            min(x,y) < 0 or min(w,h) <= 0 or x+w > width+.05 or y+h > height+.05):
        raise ValueError('Place textBox inside its drawing view.')
    size, minimum, weight = (attrs[key] for key in ('size','minSize','weight'))
    if (not all(type(v) is int for v in (size,minimum,weight)) or
            not 14 <= minimum <= size <= 72 or weight not in (400,500,600,700,800,900)):
        raise ValueError('Use readable textBox sizes of 14–72 and a weight of 400–900.')
    anchors = {'left':(2,'start'), 'center':(w/2,'middle'), 'right':(w-2,'end')}
    align = attrs['align']
    if not isinstance(align, str) or align not in anchors:
        raise ValueError('Align textBox left, center or right.')
    family = boxed_font_family()
    measure = partial(text_width, family=family, padding=0)
    available = w - 4
    paragraphs = [paragraph for paragraph in label.splitlines() if paragraph.strip()]
    for chosen in range(size,minimum-1,-1):
        lines = [part for paragraph in paragraphs for line in wrap(paragraph,chosen,available,weight,measure)
                 for part in ([line] if measure(line,chosen,weight)<=available else math_clauses(line))]
        heights = list(line_heights(lines,chosen,weight))
        if chosen == minimum and len(heights) > 1 and sum(heights) > h + 4:
            heights = [row_height-2 for row_height in heights]
        # Line heights include interline spacing. The outer faces of the
        # first and last line can use that space without clipping text.
        if sum(heights)>h+4 or any(measure(line,chosen,weight)>available for line in lines):
            continue
        offset, anchor = anchors[align]
        cursor = y if top else y + (h-sum(heights))/2
        svg = Svg()
        for line, row_height in zip(lines,heights):
            svg.text(x+offset,cursor+row_height/2,line,chosen,attrs['color'],weight,anchor)
            svg.marks[-1][1]['font-family'] = family + ', Arial, sans-serif'
            cursor += row_height
        return svg.marks
    # Say what the label needs, so that the author can give it that room.
    widest, tall = max(measure(line,minimum,weight) for line in lines), sum(heights)
    need = ' and '.join(part for part in (f'{math.ceil(widest+4)} units of width' if widest>available else '',
                                            f'{math.ceil(tall-4)} units of height' if tall>h+4 else '') if part)
    raise TextBoxOverflow(f'Give {label[:64]!r} a larger textBox or shorten the label. The textBox is {w:g} units wide and '
                          f'{h:g} units high. At size {minimum}, the smallest it permits, the label is {len(lines)} '
                          f"line{'s' if len(lines)>1 else ''} and needs {need}.")


def text_box_growth(scope, index, attrs, height):
    """Use at most one extra line of clear space directly below a text box."""
    x, y, w, h = (attrs[key] for key in ('x','y','width','height'))
    bottom = y + h
    limit = min(height, bottom + attrs['minSize'] + 4)
    for i, (tag, other, label) in enumerate(scope):
        if index == i or not isinstance(other, dict):
            continue
        if tag in ('textBox', 'rect'):
            values = [other.get(key) for key in ('x','y','width','height')]
            if not all(type(v) in (int,float) and math.isfinite(v) for v in values):
                continue
            a, top, wide, high = values
            b, end = a + wide, top + high
            if tag == 'rect' and a <= x and b >= x+w and top <= y and end >= bottom:
                limit = min(limit,end-4)
                continue
        elif tag == 'text' and (bounds := text_box(other, label)):
            a, top, b, end = bounds
        else:
            continue
        if x < b and a < x+w and top >= y and end > bottom:
            limit = min(limit, top-4)
    return max(h,limit-y)


def text_box_reach(scope, index, attrs, width, label):
    """Wider rectangles a left-aligned text box can take from clear space beside it, inside its view.

    The first uses the space on its right. The second also starts further left, by only as much
    as one line at the smallest size needs.
    """
    x, y, w, h = (attrs[key] for key in ('x','y','width','height'))
    if attrs['align'] != 'left':
        return []
    left, right = 4, width - 4
    for i, (tag, other, text) in enumerate(scope):
        if index == i or not isinstance(other, dict):
            continue
        if tag in ('textBox', 'rect'):
            values = [other.get(key) for key in ('x','y','width','height')]
            if not all(type(v) in (int,float) and math.isfinite(v) for v in values):
                continue
            a, top, b, end = values[0], values[1], values[0] + values[2], values[1] + values[3]
            if tag == 'rect' and a <= x and b >= x + w and top <= y and end >= y + h:
                left, right = max(left, a + 4), min(right, b - 4)   # The box that holds this text.
                continue
        elif tag == 'text' and (bounds := text_box(other, text)):
            a, top, b, end = bounds
        else:
            continue
        if top < y + h and end > y:
            if a >= x + w - 1:
                right = min(right, a - 4)
            elif b <= x + 1:
                left = max(left, b + 4)
    found = [dict(attrs, width=right - x)] if right - x > w else []
    need = text_width(label, attrs['minSize'], attrs['weight'], family=boxed_font_family(), padding=0) + 5
    start = min(x, right - need)
    if left <= start < x:
        found.append(dict(attrs, x=start, width=right - start))
    return found


def expand_text_boxes(marks, width, height, *, fit_labels=False):
    # The same box in matched views can hold one line in one view and two in the next. Start such
    # boxes at the top, so their first lines share a baseline across the views.
    place = lambda attrs: tuple(attrs.get(key) for key in ('x','y','width','height')) if isinstance(attrs, dict) else None
    counts = {}

    def count(scope, w, h):
        for tag, attrs, text in scope:
            if tag == 'textBox':
                try:
                    counts.setdefault(place(attrs), set()).add(len(boxed_text(attrs,text,w,h)))
                except (ValueError, TypeError):
                    pass
        return scope

    map_viewports(marks,width,height,count)
    uneven = {key for key, found in counts.items() if len(found) > 1}

    def expand(scope, w, h):
        result = []
        for index, (tag, attrs, text) in enumerate(scope):
            if tag != 'textBox':
                result.append([tag,attrs,text])
                continue
            top = place(attrs) in uneven
            try:
                result.extend(boxed_text(attrs,text,w,h,top))
            except TextBoxOverflow:
                if not fit_labels:
                    raise
                grown = dict(attrs,height=text_box_growth(scope,index,attrs,h))
                for revised in [grown] + text_box_reach(scope,index,attrs,w,text):
                    if revised == attrs:
                        continue
                    try:
                        result.extend(boxed_text(revised,text,w,h,top))
                        break
                    except TextBoxOverflow:
                        pass
                else:
                    raise
        return result

    return map_viewports(marks,width,height,expand)


def grow_matched_views(marks, panel_height):
    """Give side-by-side view bodies the same measured bottom edge."""
    panes = []
    required = 0
    current = None
    result = list(marks)
    for index, (tag, attrs, label) in enumerate(marks):
        if tag == 'viewport':
            current = attrs
            panes.append(index)
        elif tag == 'endViewport':
            current = None
        elif current is not None and isinstance(attrs, dict):
            bottom = None
            if tag == 'text' and 'transform' not in attrs and label.strip():
                bounds = text_box(attrs, label)
                if bounds:
                    bottom = bounds[3]
            elif tag == 'textBox' and all(type(attrs.get(key)) in (int, float) for key in ('y','height')):
                bottom = attrs['y'] + attrs['height']
                if 0 <= current['height']-bottom <= 10:
                    # A bottom caption can borrow one line below the matching views.
                    try:
                        boxed_text(attrs,label,current['width'],current['height'])
                    except TextBoxOverflow:
                        start = panes[-1]+1
                        end = next(i for i in range(index+1,len(marks)) if marks[i][0]=='endViewport')
                        grown = text_box_growth(marks[start:end],index-start,attrs,
                                                current['height']+attrs['minSize']+4)
                        revised = dict(attrs,height=grown)
                        new_bottom = attrs['y']+grown
                        try:
                            boxed_text(revised,label,current['width'],new_bottom+5)
                        except TextBoxOverflow:
                            pass
                        else:
                            result[index] = [tag,revised,label]
                            bottom = new_bottom
            if bottom is not None and math.isfinite(bottom) and bottom > current['height']:
                required = max(required, math.ceil(bottom + 5))
    if not required:
        return marks, panel_height
    for index in panes:
        tag, attrs, label = marks[index]
        height = max(attrs['height'], required)
        result[index] = [tag, dict(attrs, height=height), label]
        panel_height = max(panel_height, math.ceil(attrs['y'] + height + 5))
    if panel_height > 1800:
        raise ValueError('Matched views need more than 1800 units to fit their labels. Shorten or split the figure.')
    return result, panel_height


def fit_scope_text(marks, width, height, *, nudge_only=False):
    boxes={i:text_box(attrs,text) for i,(tag,attrs,text) in enumerate(marks)
           if tag=='text' and isinstance(attrs,dict) and text.strip()}
    bounds=(5,5,width-5,height-5)
    result=list(marks)
    wrapped_marks={}
    for index,box in list(boxes.items()):
        tag,attrs,text=marks[index]
        if box is None or 'transform' in attrs:
            continue
        x0,y0,x1,y1=box
        if x1-x0>bounds[2]-bounds[0] or y1-y0>bounds[3]-bounds[1]:
            continue
        dx=max(0,bounds[0]-x0)-max(0,x1-bounds[2])
        dy=max(0,bounds[1]-y0)-max(0,y1-bounds[3])
        if not (dx or dy) or abs(dy)>28:
            continue
        if nudge_only and (max(abs(dx),abs(dy))>12 or
                           x0>=0 and y0>=0 and x1<=width and y1<=height):
            continue
        revised = dict(attrs,x=float(attrs.get('x',0))+dx,y=float(attrs.get('y',0))+dy)
        moved=(x0+dx,y0+dy,x1+dx,y1+dy)
        if abs(dx)>28:
            # Turn a label inward at its authored anchor before moving it
            # far enough to disconnect it from the marks it describes.
            anchor=attrs.get('text-anchor','start')
            inward='start' if dx>0 else 'end'
            if anchor==inward:
                continue
            revised.update(x=attrs.get('x',0), **{'text-anchor':inward})
            moved=text_box(revised,text)
            if moved[0]<bounds[0] or moved[1]<bounds[1] or moved[2]>bounds[2] or moved[3]>bounds[3]:
                continue
        if any(other is not None and i!=index and box_overlaps(moved,other)
               for i,other in boxes.items()):
            if abs(dx)>28:
                others=[other for i,other in boxes.items() if i!=index and other is not None]
                wrapped=wrap_edge_caption(revised,text,others,bounds)
                if wrapped is not None:
                    wrapped_marks[index]=wrapped
                    boxes[index]=None
                    boxes.update({len(marks)+len(boxes)+j:text_box(a,s) for j,(_,a,s) in enumerate(wrapped)})
            continue
        result[index]=[tag,revised,text]
        boxes[index]=moved
    return [mark for i,item in enumerate(result) for mark in wrapped_marks.get(i,[item])]


def wrap_edge_caption(attrs, text, others, bounds):
    """Keep an edge caption in its column when the next label limits its width."""
    try:
        x,y=float(attrs['x']),float(attrs['y'])
        size,weight=int(attrs['font-size']),int(attrs.get('font-weight',600))
    except (KeyError,TypeError,ValueError):
        return None
    top=max(bounds[1],y-12)
    height=min(44,bounds[3]-top)
    neighbors=[(left,right) for left,above,right,below in others if top<below and above<top+height]
    if attrs['text-anchor']=='start':
        left=x
        right=min([bounds[2],*(a-8 for a,_ in neighbors if a>x)])
        align='left'
    else:
        left=max([bounds[0],*(b+8 for _,b in neighbors if b<x)])
        right=x
        align='right'
    if right-left<135 or height<28:
        return None
    try:
        wrapped=boxed_text(dict(x=left,y=top,width=right-left,height=height,size=size,minSize=size,
                                weight=weight,color=attrs.get('fill',INK),align=align),
                           text,bounds[2]+5,bounds[3]+5)
    except ValueError:
        return None
    if any(box_overlaps(box,other) for _,a,s in wrapped
           if (box:=text_box(a,s)) for other in others):
        return None
    return wrapped


def fit_viewport_text(marks, width, height, *, nudge_only=False):
    """Correct small edge overruns while keeping all text in its authored view."""
    return map_viewports(marks,width,height,partial(fit_scope_text,nudge_only=nudge_only))


def filled_rect(attrs):
    try:
        if ('transform' in attrs or attrs.get('fill') in (None,'none','transparent') or
                float(attrs.get('opacity',1))*float(attrs.get('fill-opacity',1)) < .95):
            return None
        x,y,w,h = (float(attrs[key]) for key in ('x','y','width','height'))
        return (x,y,x+w,y+h) if w>=120 and h>=40 else None
    except (KeyError,TypeError,ValueError):
        return None


def protect_scope(marks, width, height):
    """Keep labels just above plot backgrounds and stop same-ink leaders at labels."""
    rects = [(i,box) for i,(tag,attrs,_) in enumerate(marks)
             if tag=='rect' and isinstance(attrs,dict) and (box:=filled_rect(attrs))]
    labels = {i:box for i,(tag,attrs,text) in enumerate(marks)
              if tag=='text' and isinstance(attrs,dict) and 'transform' not in attrs
              and text.strip() and (box:=text_box(attrs,text))}
    moved = list(marks)
    front = []
    for i, (x0,y0,x1,y1) in labels.items():
        for j,(left,top,right,bottom) in rects:
            horizontal = min(x1,right)-max(x0,left)
            if j<=i or horizontal < .7*(x1-x0) or not y0 < top < y1 or y1 > bottom:
                continue
            tag,attrs,label = moved[i]
            dy=top-y1-3
            above=(x0,y0+dy,x1,y1+dy)
            if above[1]>=4 and not any(box_overlaps(above,other) for k,other in labels.items() if k!=i):
                moved[i]=[tag,dict(attrs,y=float(attrs['y'])+dy),label]
                labels[i]=above
            else:
                # If the heading has no free lane, keep it visible over the
                # background. Don't change its coordinates or obscure the trace.
                front.append(i)
            break
    same_ink = defaultdict(list)
    for i,box in labels.items():
        same_ink[moved[i][1].get('fill')].append(box)
    for i,(tag,attrs,value) in enumerate(moved):
        if tag!='polyline' or not isinstance(attrs,dict) or 'transform' in attrs or 'marker-end' in attrs:
            continue
        boxes=same_ink.get(attrs.get('stroke'))
        if not boxes or not attrs.get('points'):
            continue
        points=leader_points(attrs['points'])
        # An untyped, long polyline is likely to be data or geometry.
        if not 2<=len(points)<=3:
            continue
        for box in boxes:
            if inside(points[-1],box) and any(not inside(p,box) for p in points[:-1]):
                points=stop_at_label(points,box)
                moved[i]=[tag,dict(attrs,points=' '.join(f'{x:.3f},{y:.3f}' for x,y in points)),value]
                break
    if not front:
        return moved
    deferred=set(front)
    return [mark for i,mark in enumerate(moved) if i not in deferred] + [moved[i] for i in front]


def leader_points(value):
    try:
        values=[float(n) for n in re.split(r'[,\s]+',value.strip()) if n]
    except (AttributeError,ValueError):
        return []
    return list(zip(values[::2],values[1::2]))


def inside(point, box):
    x,y=point
    return box[0]<=x<=box[2] and box[1]<=y<=box[3]


def stop_at_label(points, box):
    first=len(points)-1
    while inside(points[first-1],box):
        first-=1
    a,b=points[first-1:first+1]
    t=max((lo-v)/(w-v) if v<lo else (hi-v)/(w-v)
          for v,w,lo,hi in zip(a,b,box[:2],box[2:]) if v<lo or v>hi)
    return [*points[:first],tuple(v+t*(w-v) for v,w in zip(a,b))]


def protect_vector_labels(marks, width, height):
    return map_viewports(marks,width,height,protect_scope)


def prioritize_tick_labels(marks, width, height):
    """An emphasized value takes precedence over an adjacent routine tick."""
    def choose(scope, _, __):
        lanes=defaultdict(list)
        for i,(tag,attrs,label) in enumerate(scope):
            if (tag!='text' or not isinstance(attrs,dict) or 'transform' in attrs or
                    attrs.get('dominant-baseline')!='middle' or
                    not re.fullmatch(r'[−-]?\d+(?:\.\d+)?',label)):
                continue
            try:
                point=(float(attrs['x']),float(attrs['y']))
                size=float(attrs.get('font-size',16))
                value=float(label.replace('−','-'))
            except (KeyError,TypeError,ValueError):
                continue
            box=text_box(attrs,label)
            if box is None or not all(math.isfinite(v) for v in (*point,size,value)):
                continue
            for fixed in (0,1):
                lanes[(fixed,point[fixed],str(attrs.get('text-anchor')))].append(
                    (i,point[1-fixed],size,value,box,str(attrs.get('fill'))))
        dropped=set()
        for candidates in lanes.values():
            styles=defaultdict(list)
            for mark in candidates:
                styles[(mark[2],mark[5])].append(mark)
            for (size,_),ticks in styles.items():
                if len(ticks)<4:
                    continue
                ticks.sort(key=lambda mark:mark[3])
                _,start,_,low,*_=ticks[0]
                _,end,_,high,*_=ticks[-1]
                if high==low or abs(end-start)<30:
                    continue
                scale=(end-start)/(high-low)
                position=lambda value: start+scale*(value-low)
                if any(abs(point-position(value))>1 for _,point,_,value,*_ in ticks):
                    continue
                for _,point,emphasis,value,box,_ in candidates:
                    if emphasis>=size+2 and abs(point-position(value))<=1:
                        dropped.update(i for i,_,_,_,other,_ in ticks if box_overlaps(box,other))
        return [mark for i,mark in enumerate(scope) if i not in dropped]
    return map_viewports(marks,width,height,choose)


def split_guides_at_labels(marks, width, height):
    """Leave a small blank in straight dashed guides where they meet text."""
    def split(scope, _, __):
        guides=[i for i,(tag,attrs,_) in enumerate(scope)
                if tag=='line' and isinstance(attrs,dict) and
                attrs.get('stroke-dasharray') not in (None,'none') and
                'transform' not in attrs and 'marker-end' not in attrs]
        if not guides:
            return scope
        boxes=[box for tag,attrs,label in scope if tag=='text' and isinstance(attrs,dict)
               and 'transform' not in attrs and label.strip() and (box:=text_box(attrs,label))]
        replacements={}
        for i in guides:
            tag,attrs,value=scope[i]
            try:
                x,y,x2,y2=(float(attrs[k]) for k in ('x1','y1','x2','y2'))
                weight=float(attrs.get('stroke-width',1))
                offset=float(attrs.get('stroke-dashoffset',0))
            except (KeyError,TypeError,ValueError):
                continue
            dx,dy=x2-x,y2-y
            if min(abs(dx),abs(dy))>.01 or not 0<weight<=2.25:
                continue
            horizontal=abs(dx)>abs(dy)
            origin,delta,cross=(x,dx,y) if horizontal else (y,dy,x)
            if abs(delta)<24 or not all(math.isfinite(v) for v in (delta,origin,cross,offset)):
                continue
            cuts=[]
            for left,top,right,bottom in boxes:
                low,high,a,b=(left,right,top,bottom) if horizontal else (top,bottom,left,right)
                if a-weight/2<=cross<=b+weight/2:
                    u,v=sorted(((low-origin)/delta,(high-origin)/delta))
                    if v>0 and u<1:
                        cuts.append((max(0,u),min(1,v)))
            if not cuts:
                continue
            replacements[i]=segments=[]
            cursor=0.
            for start,end in [*sorted(cuts),(1,1)]:
                if start>cursor:
                    segments.append([tag,dict(attrs,x1=x+dx*cursor,y1=y+dy*cursor,
                                              x2=x+dx*start,y2=y+dy*start,
                                              **{'stroke-dashoffset':offset-abs(delta)*cursor}),value])
                cursor=max(cursor,end)
        return [mark for i,source in enumerate(scope) for mark in replacements.get(i,[source])]
    return map_viewports(marks,width,height,split)
