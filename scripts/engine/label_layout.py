"""Place geometry labels in display pixels while preserving the authored geometry."""
import math
import textwrap

from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.path import Path
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D
from matplotlib.transforms import Bbox


def place_labels(ax):
    if not ax.texts:
        return
    ax.apply_aspect()
    bounds = ax.bbox
    renderer = RendererAgg(math.ceil(ax.figure.bbox.width), math.ceil(ax.figure.bbox.height), ax.figure.dpi)
    to_data = ax.transData.inverted().transform
    occupied = []
    strokes = []
    horizontal,vertical=[],[]
    for artist in [*ax.lines,*ax.patches]:
        path = artist.get_path().transformed(artist.get_transform())
        # Arrowheads are separate closed subpaths. CLOSEPOLY's placeholder
        # vertex must never be treated as a stroke running back to the origin.
        for vertices in path.to_polygons(closed_only=False):
            if len(vertices)>1:
                outline=Path(vertices)
                strokes.append((outline.get_extents(),outline))
                if isinstance(artist,(Line2D,Rectangle)):
                    for a,b in zip(vertices,vertices[1:]):
                        if a[0]==b[0] and abs(a[1]-b[1])>16:
                            vertical.append((a[0],min(a[1],b[1]),max(a[1],b[1])))
                        if a[1]==b[1] and abs(a[0]-b[0])>16:
                            horizontal.append((a[1],min(a[0],b[0]),max(a[0],b[0])))
    # Reserve the small plotted objects themselves, including unlabeled points.
    for patch in ax.patches:
        box = patch.get_window_extent(renderer)
        if max(box.width, box.height) <= 16:
            occupied.append(box.padded(1))
    for label in list(ax.texts):
        anchor = ax.transData.transform(label.get_position())
        size = label.get_window_extent(renderer)
        if size.width > bounds.width * .8:
            n = max(8, int(len(label.get_text()) * bounds.width * .8 / size.width))
            label.set_text('\n'.join(textwrap.wrap(label.get_text(), n)))
            size = label.get_window_extent(renderer)
        w,h = size.width+5,size.height+3
        # Keep a label in its original grid cell or enclosure when it fits.
        def limits(edges,along,across,lo,hi,extent):
            lines=[at for at,a,b in edges if a<=across<=b]
            left=max([lo]+[at for at in lines if lo<at<along-1])
            right=min([hi]+[at for at in lines if along+1<at<hi])
            if right-left>=extent:
                return left+extent/2,right-extent/2
            return lo+extent/2,hi-extent/2
        xmin,xmax=limits(vertical,*anchor,bounds.x0,bounds.x1,w)
        ymin,ymax=limits(horizontal,*anchor[::-1],bounds.y0,bounds.y1,h)
        best = None
        for radius in (0, .35, .65, .9, 1.2, 1.6, 2.1, 3.2, 5, 8):
            for dx,dy in ((0,1),(1,0),(0,-1),(-1,0),(1,1),(-1,1),(1,-1),(-1,-1)):
                x = min(max(anchor[0]+dx*radius*(w/2+4),xmin),xmax)
                y = min(max(anchor[1]+dy*radius*(h/2+4),ymin),ymax)
                box = Bbox.from_bounds(x-w/2,y-h/2,w,h)
                overlap = sum(max(0,min(box.x1,b.x1)-max(box.x0,b.x0)) *
                              max(0,min(box.y1,b.y1)-max(box.y0,b.y0)) for b in occupied)
                hits = sum(1 for extent,path in strokes if extent.overlaps(box)
                           and path.intersects_bbox(box,filled=False))
                cost = (overlap, hits, math.hypot(x-anchor[0],y-anchor[1]))
                if best is None or cost < best[0]:
                    best = cost,box,(x,y)
                if cost == (0,0,0):
                    break
            if best[0][:2] == (0,0) and best[0][2] <= radius*(min(w,h)/2+4):
                break
        cost,box,position = best
        if cost[2] > h:
            ax.annotate('',xy=to_data(anchor),xytext=to_data(position),
                        arrowprops=dict(arrowstyle='-',color=label.get_color(),lw=.65),zorder=3)
        if cost[1] or cost[2]>h:
            label.set_bbox(dict(facecolor=ax.get_facecolor(),edgecolor='none',pad=.8))
        label.set_position(to_data(position))
        occupied.append(box)
