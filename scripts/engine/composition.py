"""Lay out a reader's sequence of figure blocks at readable physical sizes."""
from dataclasses import dataclass
from functools import lru_cache
import json
import re
from xml.etree import ElementTree as ET

from drawing_roles import read_roles, resolve_tone
from evidence_frames import (
    GRID, INK, MUTED, Svg, canonical_frame_views, centered_lines,
    frame_tone, frames_height, frames_svg, line_heights, text_width, wrap,
)
from flow_block import flow_svg, min_flow_width, prepare_flow, shared_flow_direction
from graph_block import graph_height, graph_svg, min_graph_width
from math_labels import math_clauses
from vector_panel import MIN_EMBEDDED_HEIGHT, marks_svg, vector, vector_layout


WIDTH, MARGIN, GUTTER = 1000, 24, 26
BODY_WIDTH = WIDTH - 2 * MARGIN
KINDS = {'frames', 'matrix', 'steps', 'flow', 'graph', 'vector'}
IDENTIFIER = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,23}')
DATA_PATH = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,23}(?:\.(?:[A-Za-z][A-Za-z0-9_-]{0,23}|[0-9]{1,4})){0,7}')


class LayoutWidthError(ValueError):
    """A valid block needs more horizontal space to remain readable."""


@dataclass
class Block:
    name: str
    x: int
    y: int
    row_top: int
    width: int
    title: list
    title_height: int
    body_height: int
    contents: dict


def block_content(value):
    if not isinstance(value, dict) or value.get('kind') not in KINDS:
        raise ValueError('Each block needs kind frames, matrix, steps, flow, graph or vector.')
    if 'roles' in value:
        raise ValueError('Define shared color roles once on the composition.')
    if value['kind'] == 'frames':
        return dict(value, frames=canonical_frame_views(value.get('frames')))
    return value


def shared_data(panel):
    data = panel.get('data', {})
    if (not isinstance(data, dict) or len(data) > 24 or
            not all(isinstance(key, str) and IDENTIFIER.fullmatch(key) for key in data)):
        raise ValueError('Supply up to 24 shared data values keyed by short names.')
    return data


def data_at(path, data):
    if path == '':
        return data
    if not isinstance(path, str) or not DATA_PATH.fullmatch(path):
        raise ValueError('Use a shared data path such as samples or samples.0.')
    value = data
    for key in path.split('.'):
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif isinstance(value, list) and key.isascii() and key.isdecimal() and int(key) < len(value):
            value = value[int(key)]
        else:
            raise ValueError(f'Unknown shared data path {path!r}.')
    return value


def resolve_data(value, data, allowance):
    # Count the resolved tree, including references in multiple blocks.
    # Data is literal JSON, so a value copied from the data table cannot refer back.
    allowance[0] -= 1
    if allowance[0] < 0:
        raise ValueError('The resolved blocks contain too much shared data.')
    if isinstance(value, dict):
        if '$ref' in value:
            if len(value) != 1:
                raise ValueError('A shared data reference has only a $ref field.')
            if data is None:
                raise ValueError('Shared data values must be literal JSON.')
            return resolve_data(data_at(value['$ref'], data), None, allowance)
        return {key: resolve_data(item, data, allowance) for key, item in value.items()}
    if isinstance(value, list):
        return [resolve_data(item, data, allowance) for item in value]
    if isinstance(value, str):
        allowance[0] -= len(value) // 16
        if allowance[0] < 0:
            raise ValueError('The resolved blocks contain too much shared data.')
    return value


def read_plan(panel):
    from figures import items

    blocks = panel.get('blocks')
    if not isinstance(blocks, dict) or not 1 <= len(blocks) <= 8:
        raise ValueError('Supply 1–8 blocks keyed by identifier.')
    if not all(isinstance(key, str) and IDENTIFIER.fullmatch(key) for key in blocks):
        raise ValueError('Use short identifiers for blocks.')
    arrangement = normalize_arrangement(panel).get('rows')
    rows = []
    for row in items(arrangement, 8):
        widths = None
        if isinstance(row, list) and len(row) == 1 and isinstance(row[0], dict):
            row = row[0]  # A weighted row wrapped in a row list means the same thing.
        if isinstance(row, dict):
            if set(row) != {'columns', 'widths'}:
                raise ValueError('A weighted row supplies columns and widths.')
            columns = items(row['columns'], 3)
            widths = items(row['widths'], len(columns), len(columns))
            if any(type(weight) is not int or not 1 <= weight <= 9 for weight in widths):
                raise ValueError('Use a relative width from 1 to 9 for each column.')
        else:
            columns = [row] if isinstance(row, str) else items(row, 3)
        rows.append([([column] if isinstance(column, str) else items(column, 4), weight)
                     for column, weight in zip(columns, widths or [None] * len(columns))])
    ordered = [name for row in rows for column, _ in row for name in column]
    if not all(isinstance(name, str) for name in ordered) or sorted(ordered) != sorted(blocks):
        raise ValueError('List each block exactly once in rows.')
    if type(panel.get('numbered', False)) is not bool:
        raise ValueError('Use true or false for numbered sections.')
    data = shared_data(panel)
    allowance = [15000]
    return rows, {name: block_content(resolve_data(block, data, allowance)) for name, block in blocks.items()}


def normalize_arrangement(panel):
    if 'composition' not in panel:
        return panel
    plan = panel['composition']
    if not isinstance(plan,dict) or plan.keys() != {'rows'}:
        raise ValueError('Put the reading order in rows or composition.rows.')
    if 'rows' in panel and panel['rows'] != plan['rows']:
        raise ValueError('Supply one reading order for the composition.')
    resolved = {key:value for key,value in panel.items() if key != 'composition'}
    return dict(resolved,rows=plan['rows'])


def minimum_width(block):
    kind = block['kind']
    if kind == 'frames':
        views = block['frames']
        if len(views) > 2 and block.get('layout', 'row') == 'row':
            return 888
        if len(views) > 1 and block.get('layout') != 'stack':
            return 700
        if any(len(frame.get('tracks', [])) > 1 for frame in views):
            return 720
        equal = block.get('equal', not (block.get('x') or block.get('y')))
        return 365 if equal else 415
    if kind == 'matrix':
        columns, rows, _ = matrix_data(block)
        return min(850, max(250, 68 * len(columns) + (112 if rows else 12)))
    if kind == 'steps':
        return min(BODY_WIDTH,max(260,int(step_word_width(block)+36)))
    if kind == 'flow':
        return min_flow_width(block)
    if kind == 'graph':
        return min_graph_width(block)
    if kind == 'vector' and isinstance(block.get('views'),list) and 2<=len(block['views'])<=3:
        return 190*len(block['views'])+30
    return 260


def fitted_rows(rows, content):
    for row in rows:
        current, required = [], 0
        for column, weight in row:
            need = max(minimum_width(content[name]) for name in column)
            if current and required + GUTTER + need > BODY_WIDTH:
                yield current
                current, required = [], 0
            required += (GUTTER if current else 0) + need
            current.append((column, need, weight))
        yield current


def column_widths(row):
    available = BODY_WIDTH - GUTTER * (len(row) - 1)
    minimums = [need for _, need, _ in row]
    weights = [weight for _, _, weight in row]
    if weights[0] is None:
        equal, remainder = divmod(available, len(row))
        if max(minimums) <= equal:
            return [equal + (i < remainder) for i in range(len(row))]
        extra, remainder = divmod(available - sum(minimums), len(row))
        return [need + extra + (i < remainder) for i, need in enumerate(minimums)]

    widths = [0] * len(row)
    pending = list(range(len(row)))
    while pending:
        total = sum(weights[i] for i in pending)
        too_small = [i for i in pending if available * weights[i] < total * minimums[i]]
        if not too_small:
            for i in pending:
                widths[i] = available * weights[i] // total
            widths[pending[0]] += available - sum(widths[i] for i in pending)
            break
        for i in too_small:
            widths[i] = minimums[i]
            available -= widths[i]
            pending.remove(i)
    return widths


def size_columns(row, content, widths, roles):
    columns = [column for column, _, _ in row]
    contents = [[content[name] for name in column] for column in columns]
    if all(len(column) == 1 for column in columns):
        contents = [[block] for block in shared_flow_direction([col[0] for col in contents], widths)]
    return [[(name, width, block_height(block, width, roles), block) for name, block in zip(column, specs)]
            for column, specs, width in zip(columns, contents, widths)]


def sized_rows(rows, content, roles):
    for row in fitted_rows(rows, content):
        try:
            yield size_columns(row, content, column_widths(row), roles)
        except LayoutWidthError:
            if len(row) == 1:
                raise
            if row[0][2] is not None:
                # Preserve the side-by-side relationship when long labels need
                # more space than their preliminary widths allowed.
                balanced = [(column, need, None) for column, need, _ in row]
                try:
                    yield size_columns(balanced, content, column_widths(balanced), roles)
                    continue
                except LayoutWidthError:
                    pass
            yield from sized_rows([[(column, None)] for column, _, _ in row], content, roles)


def legend_layout(roles):
    x, y = MARGIN, 15
    entries = []
    for tone, label in roles.values():
        if not label:
            continue
        width = text_width(label, 17, 700) + 45
        if x + width > WIDTH - MARGIN:
            x, y = MARGIN, y + 28
        entries.append((x, y, tone, label))
        x += width
    return entries, y + 18 if entries else 0


def figure_layout(panel):
    # The saved scene and SVG use the same layout, with different surrounding
    # metadata. Cache by the fields that actually determine block geometry.
    keys=('rows','composition','blocks','roles','data','numbered')
    return _figure_layout(json.dumps({key:panel[key] for key in keys if key in panel},
                                     ensure_ascii=False,separators=(',',':'),allow_nan=False))


@lru_cache(maxsize=48)
def _figure_layout(encoded):
    from figures import words

    panel=json.loads(encoded)
    requested, content = read_plan(panel)
    roles = read_roles(panel.get('roles', {}))
    legend, legend_height = legend_layout(roles)
    y = max(8, legend_height)
    numbered = panel.get('numbered', False)
    blocks = []
    for row in sized_rows(requested, content, roles):
        x = MARGIN
        headings = [[wrap(words(spec.get('title',''),100),23,
                           width-(54 if numbered else 12),700) for _,width,_,spec in column]
                    for column in row]
        head_size = max(title_space(column[0],numbered) for column in headings)
        depths = []
        for column,titles in zip(row,headings):
            pos = y
            for n,((name,width,height,spec),title) in enumerate(zip(column,titles)):
                above = head_size if n==0 else title_space(title,numbered)
                blocks.append(Block(name,x,pos,y,width,title,above,height,spec))
                pos += above+height+25
            depths.append(pos)
            x += width + GUTTER
        y = max(depths)
    if y > 4800:
        raise ValueError('The composition is too tall. Combine related blocks or shorten the sequence.')
    return blocks, legend, roles, y


def title_space(lines,numbered):
    height=sum(line_heights(lines,23,700))
    return max(28,height)+16 if height or numbered else 0


def block_height(block,width,roles):
    kind=block['kind']
    if kind=='frames':
        return frames_height(block,canvas_width=width)
    if kind=='matrix':
        return matrix_layout(block,width)[-1]
    if kind=='steps':
        return steps_layout(block,width)[-1]
    if kind=='flow':
        return prepare_flow(block,width)[-1]
    if kind=='graph':
        return graph_height(block)
    h=block.get('height',250)
    if type(h) is not int or not MIN_EMBEDDED_HEIGHT<=h<=900:
        raise ValueError(f'Use a custom block height of {MIN_EMBEDDED_HEIGHT}–900.')
    if 'views' in block and block.get('fitLabels', True):
        return vector_layout(dict(block,height=h),canvas_width=width,roles=roles)[1]
    return h


def composition_summary(panel):
    blocks, _, _, height = figure_layout(panel)
    rows = []
    for block in blocks:
        if not rows or rows[-1]['top'] != block.row_top:
            rows.append(dict(top=block.row_top, blocks=[]))
        rows[-1]['blocks'].append(dict(id=block.name,x=block.x,y=block.y,width=block.width,
                                      height=block.title_height+block.body_height))
    return dict(height=height,rows=rows)


def matrix_data(block):
    from figures import items, words

    values = [items(row, 10) for row in items(block.get('values'), 12)]
    widths = [sum(matrix_span(cell) for cell in row) for row in values]
    width = widths[0]
    if width > 10 or any(length != width for length in widths[1:]):
        raise ValueError('Use equal-width matrix rows.')
    cols = [words(label, 42) for label in items(block.get('cols', []), 10, 0)]
    rows = [words(label, 42) for label in items(block.get('rows', []), 12, 0)]
    if cols and len(cols)!=width or rows and len(rows)!=len(values):
        raise ValueError('Matrix labels must match its row and column counts.')
    return cols or ['']*width, rows, values


def matrix_span(value):
    if not isinstance(value,list) or len(value) != 3:
        return 1
    span = value[2]
    if type(span) is not int or not 1 <= span <= 10:
        raise ValueError('A spanned matrix cell needs a positive column count up to ten.')
    return span


def matrix_overlays(block, rows, columns, cell):
    from figures import items, words

    groups = [[] for _ in range(rows)]
    links = [[] for _ in range(rows)]
    for entry in items(block.get('groups', []), 20, 0):
        row, start, end, label, *tone = items(entry, 5, 4)
        if (not all(type(n) is int for n in (row, start, end)) or
                not (0 <= row < rows and 0 <= start <= end < columns)):
            raise ValueError('A matrix group uses [row, first column, last column, label, optional tone].')
        lines = wrap(words(label,64), 17, max(cell,(end-start+1)*cell-8), 700)
        groups[row].append((start,end,lines,tone[0] if tone else 'blue'))
    for entry in items(block.get('links', []), 36, 0):
        source,target,*tone = items(entry,3,2)
        row,col_a = items(source,2,2)
        next_row,col_b = items(target,2,2)
        if (not all(type(n) is int for n in (row,next_row,col_a,col_b)) or
                not (0 <= row < rows-1 and next_row==row+1 and 0 <= min(col_a,col_b)
                     and max(col_a,col_b)<columns)):
            raise ValueError('A matrix link uses [[row, column], [next row, column], optional tone].')
        links[row].append((col_a,col_b,tone[0] if tone else 'blue'))
    lanes=[]
    for series in groups:
        row_lanes=[]
        for group in sorted(series,key=lambda g:g[:2]):
            for lane in row_lanes:
                if lane[-1][1]<group[0]:
                    lane.append(group)
                    break
            else:
                row_lanes.append([group])
        lanes.append(row_lanes)
    return lanes,links


def bracket_height(lane):
    return 15+max(sum(line_heights(lines,17,700)) for _,_,lines,_ in lane)


def fit_cell_label(text, width, default_size):
    allowance = width-8
    for size in range(default_size,13,-1):
        lines=[]
        for line in wrap(text,size,allowance,700):
            if text_width(line,size,700) > allowance:
                lines.extend(math_clauses(line))
            else:
                lines.append(line)
        if all(text_width(line,size,700)<=allowance for line in lines):
            return lines,size
    raise LayoutWidthError(f'The matrix label {text!r} is too wide. Use a wider block or a shorter label.')


def matrix_layout(block,width):
    from figures import items, words

    columns, rows, values = matrix_data(block)
    left = min(width*.31, max(34, max((text_width(label,17,700) for label in rows),default=0)+16)) if rows else 4
    cell = (width-left-4)/len(columns)
    cols = [fit_cell_label(label,cell,16) for label in columns]
    top = max((sum(line_heights(lines,size,700)) for lines,size in cols),default=0)+12
    cells, heights = [], []
    for i,row in enumerate(values):
        current=[]
        for value in row:
            if isinstance(value,list):
                content,tone,*_ = items(value,3,2)
            else:
                content,tone=value,None
            text=words(content,80) if content is not None else ''
            span=matrix_span(value)
            lines,size=fit_cell_label(text,cell*span,18)
            current.append((lines,size,text,tone,content is None,span))
        label,label_size=fit_cell_label(rows[i],left,17) if rows else ([],17)
        height=max(38,max(sum(line_heights(label,label_size,700)),
                          *(sum(line_heights(lines,size,700)) for lines,size,_,_,_,_ in current))+14)
        cells.append((label,label_size,current))
        heights.append(height)
    lanes, links = matrix_overlays(block,len(values),len(columns),cell)
    overlay_heights = [sum(bracket_height(lane) for lane in row) + (44 if edges else 0)
                       for row,edges in zip(lanes,links)]
    return cols,left,cell,top,cells,heights,lanes,links,top+sum(heights)+sum(overlay_heights)+6


def matrix_svg(block,width,roles):
    cols,left,cell,y,cells,heights,lanes,links,height=matrix_layout(block,width)
    colors=block.get('colors',{})
    if not isinstance(colors,dict):
        raise ValueError('Matrix colors map value text to a tone or color role.')
    svg=Svg()
    for i,(lines,size) in enumerate(cols):
        centered_lines(svg,lines,left+(i+.5)*cell,y/2,size,MUTED)
    for (label,label_size,row),h,brackets,edges in zip(cells,heights,lanes,links):
        centered_lines(svg,label,left/2,y+h/2,label_size)
        x=left
        for lines,size,value,tone,empty,span in row:
            span_width=cell*span
            if empty and block.get('sparse') is True:
                x+=span_width
                continue
            tone=resolve_tone(tone or colors.get(value,'neutral'),roles)
            bg,fg=frame_tone(tone)
            svg.draw('rect',x=x+1.5,y=y+1.5,width=span_width-3,height=h-3,rx=4,
                     fill=bg,stroke=fg if tone!='neutral' else GRID,**{'stroke-width':1})
            centered_lines(svg,lines,x+span_width/2,y+h/2,size,fg)
            x+=span_width
        y+=h
        if edges:
            for col_a,col_b,tone in edges:
                _,ink=frame_tone(resolve_tone(tone,roles))
                svg.line((left+(col_a+.5)*cell,y+4),(left+(col_b+.5)*cell,y+39),ink,2.3,arrow=True)
            y+=44
        for lane in brackets:
            lane_height=bracket_height(lane)
            for start,end,lines,tone in lane:
                x1=left+start*cell+4
                x2=left+(end+1)*cell-4
                _,ink=frame_tone(resolve_tone(tone,roles))
                svg.path([(x1,y+4),(x1,y+10),(x2,y+10),(x2,y+4)],ink,2.3)
                centered_lines(svg,lines,(x1+x2)/2,y+14+(lane_height-15)/2,17,ink)
            y+=lane_height
    return marks_svg(svg.marks,height,canvas_width=width)


def step_data(block):
    from figures import items, words

    for item in items(block.get('items'),6):
        label,value,*details=items(item,4,2)
        tone = details[0] if details else 'neutral'
        note = details[1] if len(details)>1 else ''
        yield words(label,68),words(value,320),tone,words(note,420)


def result_emphasis(style, value):
    return style=='results' and len(value)<=58 and len(value.split())<=10


def step_word_width(block):
    widths=[]
    for label,value,_,note in step_data(block):
        value_style=(29,700) if result_emphasis(block.get('style'),value) else (18,600)
        for text,size,weight in ((label,20,700),(value,*value_style),(note,17,600)):
            widths.extend(text_width(word,size,weight) for word in wrap(text,size,1,weight))
    return max(widths,default=0)


def steps_layout(block,width):
    steps=[]
    raw=list(step_data(block))
    style=block.get('style','sequence')
    if style not in ('sequence','compare','results'):
        raise ValueError('Use sequence, compare or results for steps style.')
    minimum=max(220,step_word_width(block)+32)
    columns=min(3,len(raw),max(1,int((width+28)/(minimum+28))))
    gutter=28 if columns>1 else 12
    card_width=(width-(columns-1)*gutter)/columns
    for title,value,tone,note in raw:
        standout=result_emphasis(style,value)
        fonts=[(title,20,700),(value,29,700) if standout else (value,18,600),(note,17,600)]
        lines=[(wrap(text,size,card_width-30,weight),size,weight) for text,size,weight in fonts]
        steps.append((lines,tone))
    rows=[steps[i:i+columns] for i in range(0,len(steps),columns)]
    heights=[max(74,max(sum(sum(line_heights(text,size,weight)) for text,size,weight in lines)+29
                        for lines,_ in row)) for row in rows]
    return card_width,gutter,rows,heights,sum(heights)+gutter*(len(heights)-1)+8


def steps_svg(block,width,roles):
    card,gutter,rows,heights,height=steps_layout(block,width)
    svg=Svg()
    style=block.get('style','sequence')
    results=style=='results'
    y=4
    for steps,h in zip(rows,heights):
        for i,(lines,tone) in enumerate(steps):
            x=i*(card+gutter)
            bg,fg=frame_tone(resolve_tone(tone,roles))
            if results:
                svg.line((x+2,y+4),(x+card-2,y+4),fg,3)
            else:
                svg.draw('rect',x=x+1,y=y,width=card-2,height=h,rx=6,fill=bg,stroke=GRID,**{'stroke-width':1})
            cursor=y+12
            label_colors=(INK,fg,MUTED) if results else (fg,INK,MUTED)
            for (texts,size,weight),color in zip(lines,label_colors):
                for text,line_height in zip(texts,line_heights(texts,size,weight)):
                    svg.text(x+15,cursor+line_height/2,text,size,color,weight,'start')
                    cursor+=line_height
            if style=='sequence' and i+1<len(steps):
                svg.line((x+card+4,y+h/2),(x+card+gutter-4,y+h/2),MUTED,2,arrow=True)
        y+=h+gutter
    return marks_svg(svg.marks,height,canvas_width=width)


def rename_svg_ids(root,prefix):
    identities={node.get('id'):prefix+node.get('id') for node in root.iter() if node.get('id')}
    for node in root.iter():
        if node.get('id'):
            node.set('id',identities[node.get('id')])
        for key,value in node.attrib.items():
            if 'url(#' in value:
                node.set(key,re.sub(r'url\(#([^)]*)\)',lambda m:f'url(#{identities.get(m[1],m[1])})',value))
            if key.endswith('href') and value.startswith('#') and value[1:] in identities:
                node.set(key,'#'+identities[value[1:]])


def rendered_block(block,roles):
    value,width=block.contents,block.width
    kind=value['kind']
    if kind=='frames':
        return frames_svg(value,canvas_width=width,roles=roles,embedded=True)
    if kind=='matrix':
        return matrix_svg(value,width,roles)
    if kind=='steps':
        return steps_svg(value,width,roles)
    if kind=='flow':
        return flow_svg(value,width,roles)
    if kind=='graph':
        return graph_svg(value,width,roles)
    return vector(dict(value,height=value.get('height',250)),canvas_width=width,roles=roles)


def composition_svg(panel):
    blocks,legend,roles,height=figure_layout(panel)
    svg=Svg()
    svg.draw('rect',x=0,y=0,width=WIDTH,height=height,fill='#ffffff')
    for x,y,tone,label in legend:
        bg,fg=frame_tone(tone)
        svg.draw('rect',x=x,y=y-8,width=17,height=16,rx=3,fill=bg,stroke=fg,**{'stroke-width':1})
        svg.text(x+25,y,label,17,fg,700,'start')
    for i,block in enumerate(blocks,1):
        x = block.x
        y = block.y+14
        if panel.get('numbered',False):
            svg.dot((x+14,y),13,INK,width=0)
            svg.text(x+14,y,str(i),15,'#ffffff',700)
            x+=37
        cursor=block.y
        for line, line_height in zip(block.title, line_heights(block.title, 23, 700)):
            svg.text(x, cursor + line_height / 2, line, 23, INK, 700, 'start')
            cursor += line_height
        if block.title_height:
            edge=block.y+block.title_height-6
            svg.line((block.x,edge),(block.x+block.width,edge),GRID,1.4)
    root=ET.fromstring(marks_svg(svg.marks,height))
    for block in blocks:
        child=ET.fromstring(rendered_block(block,roles))
        rename_svg_ids(child,block.name+'-')
        child.attrib.update(x=str(block.x),y=str(block.y+block.title_height),overflow='hidden')
        root.append(child)
    return ET.tostring(root,encoding='unicode')
