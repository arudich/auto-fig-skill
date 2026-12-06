"""Lay out a small staged flow, with roles and labels tied to its routes."""
from collections import defaultdict
from dataclasses import dataclass

from evidence_frames import Svg, box_overlaps, centered_lines, frame_tone, line_heights, text_width, wrap
from drawing_roles import resolve_tone
from vector_panel import marks_svg


@dataclass(frozen=True)
class Node:
    name: str
    x: float
    y: float
    width: float
    height: float
    lines: list
    tone: str

    @property
    def center(self):
        return self.x + self.width / 2, self.y + self.height / 2


@dataclass(frozen=True)
class Link:
    source: str
    target: str
    label: str
    tone: str


def flow_inputs(block):
    from figures import items, words

    raw_nodes = block.get('nodes')
    if not isinstance(raw_nodes, dict) or not 2 <= len(raw_nodes) <= 15:
        raise ValueError('A flow needs 2–15 named nodes.')
    stage_values = items(block.get('stages'), 5, 2)
    stages = [[value] if isinstance(value, str) else items(value, 4) for value in stage_values]
    sequence = [name for stage in stages for name in stage]
    if (not all(isinstance(name, str) and name for name in sequence) or
            sorted(sequence) != sorted(raw_nodes)):
        raise ValueError('List every node exactly once in flow stages.')
    nodes = {}
    for name, value in raw_nodes.items():
        label, *tones = items(value, 2) if isinstance(value, list) else [value]
        label = words(label, 72).strip()
        if not label:
            raise ValueError('Give each flow node a readable label.')
        nodes[name] = (label, tones[0] if tones else 'neutral')
    layers = {name: i for i, stage in enumerate(stages) for name in stage}
    links, seen = [], set()
    for route in items(block.get('links'), 24):
        a, b, *extra = items(route, 4, 2)
        if (not isinstance(a, str) or not isinstance(b, str) or a not in layers or b not in layers or
                layers[a] + 1 != layers[b]):
            raise ValueError('A flow link joins a node to a node in the next stage.')
        if (a, b) in seen:
            raise ValueError('List each flow link once.')
        seen.add((a, b))
        links.append(Link(a, b, words(extra[0], 42) if extra else '',
                          extra[1] if len(extra) > 1 else nodes[b][1]))
    direction = block.get('direction', 'auto')
    if direction not in ('auto', 'across', 'down'):
        raise ValueError('Use auto, across or down for flow direction.')
    return stages, nodes, links, direction


def min_flow_width(block):
    stages, _, _, direction = flow_inputs(block)
    if direction == 'across':
        return across_minimum(len(stages))
    columns = max(map(len, stages))
    return max(370, columns * 83 + (columns - 1) * 17 + 20)


def across_minimum(stage_count):
    return stage_count * 122 + (stage_count - 1) * 56 + 20


def shared_flow_direction(blocks, widths):
    """Use the same axis for neighboring flows that leave direction automatic."""
    if len(blocks)<2 or any(b['kind']!='flow' or b.get('direction','auto')!='auto' for b in blocks):
        return blocks
    across=all(width>=across_minimum(len(block['stages'])) for block,width in zip(blocks,widths))
    direction='across' if across else 'down'
    return [dict(block,direction=direction) for block in blocks]


def flow_layout(stages, specs, links, direction, width):
    across = direction != 'down' and width >= across_minimum(len(stages))
    if not across and direction == 'across':
        raise ValueError('The flow is too wide for this row. Use direction:"down" or give it its own row.')
    longest_edge = max((text_width(edge.label, 16, 700) for edge in links if edge.label), default=0)
    padding, separation = 10, 17
    if across:
        gap = min(max(56, longest_edge + 20), 126, (width - padding*2 - 122*len(stages))/(len(stages)-1))
        stage_width = (width-padding*2-gap*(len(stages)-1))/len(stages)
        node_width = min(248, stage_width)
    else:
        columns = max(map(len, stages))
        node_width = min(248, (width-padding*2-(columns-1)*separation)/columns)
        if node_width < 83:
            raise ValueError('The flow has too many side-by-side nodes for this row.')
        gap = 78
    texts = {name: wrap(label, 19, node_width-16, 700) for name, (label, _) in specs.items()}
    sizes = {name: max(49, sum(line_heights(lines, 19, 700)) + 16) for name, lines in texts.items()}
    boxes = {}
    if across:
        stage_heights = [sum(sizes[name] for name in stage) + separation*(len(stage)-1) for stage in stages]
        height = max(stage_heights) + 42
        for i, (stage, stage_height) in enumerate(zip(stages, stage_heights)):
            x = padding+i*(stage_width+gap)+(stage_width-node_width)/2
            y = (height-stage_height)/2
            for name in stage:
                boxes[name] = Node(name,x,y,node_width,sizes[name],texts[name],specs[name][1])
                y += sizes[name]+separation
    else:
        y = 16
        for stage in stages:
            stage_height = max(sizes[name] for name in stage)
            step = min(width/len(stage), node_width+65)
            for i,name in enumerate(stage):
                x = width/2+(i-(len(stage)-1)/2)*step-node_width/2
                boxes[name] = Node(name,x,y+(stage_height-sizes[name])/2,node_width,sizes[name],texts[name],specs[name][1])
            y += stage_height+gap
        height = y-gap+18
    return boxes, across, int(height + .999)


def node_port(node, peers, peer, across, source):
    x,y = node.center
    fraction = ((peers.index(peer)+1)/(len(peers)+1) - .5) * .72
    if across:
        return (node.x+node.width+3 if source else node.x-4, y+fraction*node.height)
    return (x+fraction*node.width, node.y+node.height+3 if source else node.y-4)


def flow_links(boxes, links, across):
    outgoing, incoming = defaultdict(list), defaultdict(list)
    for edge in links:
        outgoing[edge.source].append(edge.target)
        incoming[edge.target].append(edge.source)
    coord = int(across)
    for group in (*outgoing.values(), *incoming.values()):
        group.sort(key=lambda name: boxes[name].center[coord])
    for edge in links:
        a, b = boxes[edge.source], boxes[edge.target]
        start = node_port(a, outgoing[a.name], b.name, across, True)
        end = node_port(b, incoming[b.name], a.name, across, False)
        yield edge, start, end


def flow_labels(paths, boxes, width, height, across):
    reserved = [(n.x-4,n.y-4,n.x+n.width+4,n.y+n.height+4) for n in boxes.values()]
    placed, notes = [], []
    for edge, start, end in paths:
        if not edge.label:
            continue
        lines = wrap(edge.label, 16, 132, 700)
        w = max(text_width(line,16,700) for line in lines)+12
        h = sum(line_heights(lines,16,700))+2
        anchor = ((start[0]+end[0])/2,(start[1]+end[1])/2)
        x,y = anchor
        offsets = ((0,0),(0,-h-2),(0,h+2),(0,-2*h-4),(0,2*h+4)) if across else (
            (0,0),(-w-6,0),(w+6,0),(-w/2,-h-5),(w/2,h+5))
        for dx,dy in offsets:
            a,b = x+dx,y+dy
            rect = (a-w/2,b-h/2,a+w/2,b+h/2)
            if (rect[0]>=6 and rect[1]>=4 and rect[2]<=width-6 and rect[3]<=height-4
                    and not any(box_overlaps(rect, other) for other in reserved)):
                placed.append((edge,lines,anchor,(a,b),rect))
                reserved.append(rect)
                break
        else:
            notes.append(edge)
    return placed, notes


def prepare_flow(block, width):
    stages, specs, links, direction = flow_inputs(block)
    boxes, across, base_height = flow_layout(stages,specs,links,direction,width)
    paths = list(flow_links(boxes,links,across))
    labels, overflow = flow_labels(paths,boxes,width,base_height,across)
    notes = [(edge, wrap(f'{specs[edge.source][0]} → {specs[edge.target][0]} · {edge.label}',16,width-36,700))
             for edge in overflow]
    height = base_height+sum(sum(line_heights(label,16,700)) for _,label in notes)+(12 if notes else 0)
    return boxes,paths,labels,notes,base_height,height


def flow_svg(block, width, roles):
    boxes, paths, labels, notes, base_height, height = prepare_flow(block,width)
    svg=Svg()
    for edge, start, end in paths:
        _, ink = frame_tone(resolve_tone(edge.tone,roles))
        svg.line(start,end,ink,2.6,arrow=True)
    for node in boxes.values():
        fill, ink = frame_tone(resolve_tone(node.tone,roles))
        svg.draw('rect',x=node.x,y=node.y,width=node.width,height=node.height,rx=8,
                 fill=fill,stroke=ink,**{'stroke-width':1.5})
        centered_lines(svg,node.lines,*node.center,19,ink)
    for edge, lines, anchor, location, (x1,y1,x2,y2) in labels:
        _, ink = frame_tone(resolve_tone(edge.tone,roles))
        if anchor!=location:
            svg.line(anchor,location,ink,1)
        svg.draw('rect',x=x1,y=y1,width=x2-x1,height=y2-y1,rx=4,fill='#ffffff')
        centered_lines(svg,lines,*location,16,ink)
    y = base_height+6
    for edge, lines in notes:
        _, ink = frame_tone(resolve_tone(edge.tone,roles))
        for line, h in zip(lines,line_heights(lines,16,700)):
            svg.text(12,y+h/2,line,16,ink,700,'start')
            y += h
    return marks_svg(svg.marks,height,canvas_width=width)
