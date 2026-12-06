"""Aligned rows of tokens for sequences, filters, messages and worked decisions."""
import re

from matplotlib.offsetbox import AnnotationBbox, HPacker, TextArea
from matplotlib.patches import FancyBboxPatch


def strips(ax, panel):
    from figures import INK, MUTED, TONES, items, text, words

    rows = items(panel['strips'], 8)
    ax.axis('off')
    # Equal-length rows are read down columns; size those columns together.
    longest_by_count={}
    for row in rows:
        values=items(row['values'],16)
        n=len(values)
        longest_by_count[n]=max(longest_by_count.get(n,0),*(len(str(v)) for v in values))
    for index, row in enumerate(rows):
        values = items(row['values'], 16)
        selected = set(items(row.get('highlight', []), 16, 0))
        if any(type(i) is not int or not 0 <= i < len(values) for i in selected):
            raise ValueError('Highlight indices must refer to visible tokens.')
        y = len(rows) - index - 1
        text(ax, 0, y + .80, words(row['label'], 76), ha='left', size=12, weight='bold')
        longest = longest_by_count[len(values)]
        step = min(max(.13, .012*longest+.025), 1 / len(values))
        for i, value in enumerate(values):
            value = words(value, 72)
            x = i * step
            fill, edge = TONES['teal' if i in selected else 'neutral']
            chip = FancyBboxPatch((x+.002,y+.08),step-.004,.48,boxstyle='round,pad=0,rounding_size=.009',
                                  facecolor=fill, edgecolor=edge if i in selected else 'none', linewidth=1)
            ax.add_patch(chip)
            color = '#a13340' if '♥' in value or '♦' in value else INK
            size = min(12, 1050 * step / max(1,len(value)))
            center=(x+step/2,y+.32)
            parts=re.split(r'((?:10|[A2-9JQK])[♥♦♠♣])',value)
            if len(parts)>1 and any(parts[::2]):
                runs=[TextArea(part,textprops=dict(color='#a13340' if re.fullmatch(r'(?:10|[A2-9JQK])[♥♦]',part) else INK,
                                                   fontsize=size,weight='bold',parse_math=False)) for part in parts if part]
                packed=HPacker(children=runs,align='baseline',pad=0,sep=0)
                ax.add_artist(AnnotationBbox(packed,center,frameon=False,pad=0))
            else:
                text(ax,*center,value,size=size,weight='bold',color=color)
    ax.set(xlim=(-.005,1.005),ylim=(0,len(rows)))
