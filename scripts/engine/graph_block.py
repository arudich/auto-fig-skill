"""Render a named network and its changing links in matched coordinates."""
from dataclasses import dataclass
import math

from drawing_roles import resolve_tone
from evidence_frames import (
    GRID, INK, Svg, arrow_segment, box_overlaps, centered_lines,
    frame_tone, line_heights, place_label, stroke_samples, text_width, wrap,
)
from vector_panel import marks_svg


@dataclass(frozen=True)
class Vertex:
    center: tuple
    half_width: float
    half_height: float
    lines: list
    fill: str
    ink: str

    def bounds(self, margin=0):
        x,y=self.center
        w,h=self.half_width+margin,self.half_height+margin
        return x-w,y-h,x+w,y+h


def read_graph(block):
    from figures import items, number, words

    raw=block.get('nodes')
    if not isinstance(raw,dict) or not 1<=len(raw)<=24:
        raise ValueError('Supply between one and 24 named graph vertices.')
    nodes={}
    for key,value in raw.items():
        x,y,*style=items(value,4,2)
        tone=style[0] if style else 'neutral'
        label=words(style[1] if len(style)>1 else key,48)
        if not label.strip():
            raise ValueError('Each graph vertex needs a visible name.')
        nodes[key]=(number(x),number(y),tone,label)
    directed=block.get('directed',True)
    if type(directed) is not bool:
        raise ValueError('Use true or false for a directed graph.')
    views=[]
    for frame in items(block.get('views',[{}]),3):
        if not isinstance(frame,dict) or set(frame)-{'label','links','hide','groups','colors'}:
            raise ValueError('Each graph view can set label, links, hide, groups and colors.')
        hidden=items(frame.get('hide',[]),24,0)
        if any(not isinstance(name,str) or name not in nodes for name in hidden):
            raise ValueError('Use existing vertex names in graph hide.')
        paint=frame.get('colors',{})
        if not isinstance(paint,dict) or paint.keys()-nodes.keys():
            raise ValueError('Graph view colors map existing vertex names to tones.')
        visible={name:(a,b,paint.get(name,tone),title) for name,(a,b,tone,title) in nodes.items()
                 if name not in hidden}
        if not visible:
            raise ValueError('Leave at least one vertex in each graph view.')
        edges=[]
        used=set()
        for link in items(frame.get('links',block.get('links',[])),48,0):
            a,b,*style=items(link,4,2)
            if (not isinstance(a,str) or not isinstance(b,str) or
                    a not in nodes or b not in nodes or a==b):
                raise ValueError('A graph link connects two distinct named vertices.')
            pair=(a,b) if directed else tuple(sorted((a,b)))
            if pair in used:
                raise ValueError('List each directed graph link once.')
            used.add(pair)
            if a in visible and b in visible:
                edges.append((a,b,words(style[0],52) if style else '',style[1] if len(style)>1 else 'neutral'))
        groups=[]
        used_nodes=set()
        for group in items(frame.get('groups',block.get('groups',[])),6,0):
            members,label,*styles=items(group,3,2)
            names=items(members,24)
            if (any(not isinstance(name,str) or name not in visible for name in names) or
                    len(set(names))!=len(names) or used_nodes.intersection(names)):
                raise ValueError('Each graph grouping uses distinct visible vertices.')
            used_nodes.update(names)
            groups.append((names,words(label,42),styles[0] if styles else 'neutral'))
        views.append((words(frame.get('label',''),60),visible,edges,groups))
    return nodes,views,directed


def min_graph_width(block):
    views=block.get('views',[{}])
    if isinstance(views,list) and 2<=len(views)<=3:
        return 900 if len(views)==3 else 700
    return 370


def graph_height(block):
    height=block.get('height',325)
    if type(height) is not int or not 185<=height<=720:
        raise ValueError('Graph height must be 185–720 units.')
    return height


def vertex_positions(nodes, visible, roles, bounds, equal, group_space):
    x,y,width,height=bounds
    xs,ys=zip(*[node[:2] for node in nodes.values()])
    smallest_x,largest_x=min(xs),max(xs)
    smallest_y,largest_y=min(ys),max(ys)
    # Reserve equal screen margins in every view, including the widest name.
    names={key:wrap(node[3],18,min(112,width*.27),700) for key,node in nodes.items()}
    margin_x=max(42,max(text_width(line,18,700) for lines in names.values() for line in lines)/2+21)
    margin_y=max(32,max(sum(line_heights(lines,18,700)) for lines in names.values())/2+20)+group_space
    max_x=(width-2*margin_x)/(largest_x-smallest_x or 1)
    max_y=(height-2*margin_y)/(largest_y-smallest_y or 1)
    scale_x,scale_y=(min(max_x,max_y),)*2 if equal else (max_x,max_y)
    if min(scale_x,scale_y)<=0:
        raise ValueError('Give the graph enough room for its vertex labels.')
    center_x,center_y=(smallest_x+largest_x)/2,(smallest_y+largest_y)/2
    vertices={}
    for key,(a,b,tone,_) in visible.items():
        lines=names[key]
        fill,ink=frame_tone(resolve_tone(tone,roles))
        position=(x+width/2+(a-center_x)*scale_x,y+height/2-(b-center_y)*scale_y)
        half_width=max(18,max(text_width(line,18,700) for line in lines)/2+9)
        half_height=max(18,sum(line_heights(lines,18,700))/2+6)
        vertices[key]=Vertex(position,half_width,half_height,lines,fill,ink)
    return vertices


def endpoint(vertex, toward, gap):
    x,y=vertex.center
    dx,dy=toward[0]-x,toward[1]-y
    if not (dx or dy):
        raise ValueError('Give connected graph vertices distinct locations.')
    stretch=min(vertex.half_width/abs(dx) if dx else math.inf,
                vertex.half_height/abs(dy) if dy else math.inf)
    ratio=stretch+gap/math.hypot(dx,dy)
    return x+dx*ratio,y+dy*ratio


def edge_path(source, target, blocking, bounds, paired):
    x,y=source.center
    u,v=target.center
    length=math.hypot(u-x,v-y)
    mx,my=(x+u)/2,(y+v)/2
    normal=((y-v)/length,(u-x)/length)
    curve=min(24,length*.18) if paired else 0
    offsets=(curve,curve+32,curve+58,curve+90) if paired else (0,32,-32,58,-58,90,-90)
    lx,ty,w,h=bounds
    for offset in offsets:
        middle=(mx+normal[0]*offset,my+normal[1]*offset)
        if not (lx+5<=middle[0]<=lx+w-5 and ty+5<=middle[1]<=ty+h-5):
            continue
        start=endpoint(source,middle,3)
        end=endpoint(target,middle,5)
        points=stroke_samples([start,middle,end])
        if not any(a<=px<=c and b<=py<=d for a,b,c,d in blocking for px,py in points):
            return start,middle,end,offset
    raise ValueError('Spread the graph vertices to make a clear route for every link.')


def draw_groups(svg, vertices, groups, roles):
    labels=[]
    for names,title,tone in groups:
        boxes=[vertices[name].bounds(12) for name in names]
        left=min(a for a,_,_,_ in boxes)
        top=min(b for _,b,_,_ in boxes)
        right=max(c for _,_,c,_ in boxes)
        bottom=max(d for _,_,_,d in boxes)
        fill,ink=frame_tone(resolve_tone(tone,roles))
        svg.draw('rect',x=left,y=top,width=right-left,height=bottom-top,rx=10,
                 fill=fill,stroke=ink,opacity=.51,**{'stroke-width':1.2})
        if title:
            lines=wrap(title,16,max(right-left,100),700)
            height=sum(line_heights(lines,16,700))
            width=max(text_width(line,16,700) for line in lines)
            loc=((left+right)/2,top-height/2-5)
            centered_lines(svg,lines,*loc,16,ink)
            labels.append((loc[0]-width/2-3,loc[1]-height/2-2,loc[0]+width/2+3,loc[1]+height/2+2))
    return labels


def draw_network(svg, vertices, links, directed, roles, bounds, groups):
    obstacles=[node.bounds(4) for node in vertices.values()]
    for i, a in enumerate(obstacles):
        if any(box_overlaps(a,b) for b in obstacles[i+1:]):
            raise ValueError('Spread overlapping graph vertices or increase the drawing area.')
    obstacles.extend(draw_groups(svg,vertices,groups,roles))
    paths=[]
    pairs={(a,b) for a,b,*_ in links}
    for a,b,label,tone in links:
        source,target=vertices[a],vertices[b]
        blocking=[node.bounds(5) for name,node in vertices.items() if name not in (a,b)]
        start,middle,end,bend=edge_path(source,target,blocking,bounds,directed and (b,a) in pairs)
        _,ink=frame_tone(resolve_tone(tone,roles))
        if bend:
            svg.line(start,middle,ink,2.3)
            svg.line(middle,end,ink,2.3,arrow=directed)
        else:
            svg.line(start,end,ink,2.3,arrow=directed)
        paths.append((start,middle,end,label,ink))
    strokes=[stroke_samples([start,middle,end]) for start,middle,end,_,_ in paths]
    x,y,w,h=bounds
    for _,middle,_,label,ink in paths:
        if not label:
            continue
        lines=wrap(label,17,min(168,w*.35),700)
        width=max(text_width(line,17,700) for line in lines)+6
        height=sum(line_heights(lines,17,700))+6
        location,box=place_label(middle,width,height,(x+3,y+3,x+w-3,y+h-3),obstacles,strokes,tight=True)
        if (box[0]<x+3 or box[1]<y+3 or box[2]>x+w-3 or box[3]>y+h-3 or
                any(box_overlaps(box,other) for other in obstacles)):
            raise ValueError('Give the graph edge labels more space or use fewer labels.')
        obstacles.append(box)
        if math.dist(middle,location)>22:
            a,b=arrow_segment(middle,location,3,10)
            svg.line(a,b,ink,1)
        svg.draw('rect',x=box[0],y=box[1],width=box[2]-box[0],height=box[3]-box[1],fill='white',rx=3)
        centered_lines(svg,lines,*location,17,ink)
    for node in vertices.values():
        x1,y1,x2,y2=node.bounds()
        svg.draw('rect',x=x1,y=y1,width=x2-x1,height=y2-y1,rx=7,fill=node.fill,
                 stroke=node.ink,**{'stroke-width':1.6})
        centered_lines(svg,node.lines,*node.center,18,node.ink)


def graph_svg(block,width,roles):
    nodes, views, directed=read_graph(block)
    height=graph_height(block)
    equal=block.get('equal',False)
    if type(equal) is not bool:
        raise ValueError('Use true or false for an equal graph scale.')
    svg=Svg()
    pane=(width-20-26*(len(views)-1))/len(views)
    titles=[wrap(label,20,pane-14,700) for label,_,_,_ in views]
    space=max((sum(line_heights(lines,20,700)) for lines in titles),default=0)+10
    group_labels=[title for *_,groups in views for _,title,_ in groups if title]
    group_space=max((sum(line_heights(wrap(title,16,100,700),16,700))+10 for title in group_labels),default=0)
    for i,((_,visible,edges,groups),title) in enumerate(zip(views,titles)):
        left=10+i*(pane+26)
        centered_lines(svg,title,left+pane/2,space/2,20,INK)
        box=(left,space,pane,height-space-3)
        vertices=vertex_positions(nodes,visible,roles,box,equal,group_space)
        draw_network(svg,vertices,edges,directed,roles,box,groups)
        if i:
            svg.line((left-13,space),(left-13,height-7),GRID,1.2)
    return marks_svg(svg.marks,height,canvas_width=width)
