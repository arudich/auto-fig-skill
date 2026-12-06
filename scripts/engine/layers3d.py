"""Exploded grid with a reserved text area on every visible cell face."""
from matplotlib.backends.backend_agg import RendererAgg
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Polygon


def draw_layers(ax, layers, colors, highlight=None, label_size=10):
    nz, ny, nx = len(layers), len(layers[0]), len(layers[0][0])
    # Work in physical points. An equal-aspect unit cube wastes most of a wide
    # inset and makes the type larger than the projected face that contains it.
    ax.set_aspect('auto')
    width, height = ax.get_window_extent().size * 72 / ax.figure.dpi
    gutter = 30
    cell_w = (width - gutter - 4) / (nx + .20*ny)
    shift = .20*cell_w
    thickness = min(5, height/(8*nz))
    gap = min(12, height/(6*nz))
    cell_h = (height - 4 - nz*thickness - (nz-1)*gap) / (nz*ny)
    pitch = ny*cell_h + thickness + gap
    def project(x,y,z):
        return gutter + x*cell_w + y*shift, y*cell_h + z

    # Fit the longest label across all layers, allowing for the slope of
    # both side edges across the full height of the glyphs.
    measure = RendererAgg(1, 1, 72)
    font = FontProperties(size=label_size, weight='bold')
    labels = {str(value) for layer in layers for row in layer for value in row}
    max_width = max(measure.get_text_width_height_descent(line,font,False)[0]
                    for value in labels for line in value.split('\n'))
    lines = max(value.count('\n')+1 for value in labels)
    size = label_size * min(1, (cell_w-4)/(max_width+shift/cell_h*label_size*lines*1.2),
                            (cell_h-3)/(label_size*lines*1.2))
    edge='#506574'
    for k, layer in enumerate(layers):
        top=2+thickness+k*pitch
        if k:
            for x,y in ((0,0),(nx,0),(nx,ny),(0,ny)):
                # Guides stop at each layer and sit behind all opaque faces.
                a,b=project(x,y,top-pitch),project(x,y,top-thickness)
                ax.plot([a[0],b[0]],[a[1],b[1]],color='#a2b2b6',lw=.7,ls='--',zorder=0)
        def face(vertices,fill,order):
            ax.add_patch(Polygon([project(*p) for p in vertices],closed=True,facecolor=fill,
                                 edgecolor=edge,linewidth=.8,zorder=4*k+order))
        for x in range(nx):
            face([(x,0,top),(x+1,0,top),(x+1,0,top-thickness),(x,0,top-thickness)],'#d4e1e5',1)
        for y in range(ny):
            face([(nx,y,top),(nx,y+1,top),(nx,y+1,top-thickness),(nx,y,top-thickness)],'#b5c9ce',1)
        for row,values in enumerate(layer):
            y=ny-1-row
            for x,value in enumerate(values):
                fill,ink=colors['teal' if highlight==[k,row,x] else 'neutral']
                face([(x,y,top),(x+1,y,top),(x+1,y+1,top),(x,y+1,top)],fill,2)
                ax.text(*project(x+.5,y+.5,top),value,ha='center',va='center',size=size,
                        weight='bold',color=ink,parse_math=False,zorder=4*k+3)
    base=(5,11)
    for name,end,label in [('X',(20,11),(23,6)),('Y',(12,25),(16,29)),('Z',(5,35),(5,41))]:
        ax.annotate('',end,base,arrowprops=dict(arrowstyle='-|>',color=edge,lw=1,mutation_scale=7,
                                               shrinkA=0,shrinkB=0))
        ax.text(*label,name,ha='center',va='center',size=8,weight='bold',color=edge)
    ax.set(xlim=(0,width),ylim=(0,height))
    ax.axis('off')
