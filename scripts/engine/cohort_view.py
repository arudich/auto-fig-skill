"""Expand a selected subset while retaining the scale of its source population."""
from textwrap import fill

from matplotlib.patches import FancyBboxPatch, Polygon, Rectangle


def share_headline(panel):
    """Use validated route counts for the headline of a newly generated focal comparison."""
    groups = panel['groups']
    group = next(g for g in groups if str(g['label']) == panel['focus'])
    total = sum(g['total'] for g in groups)
    selected = sum(g['selected'] for g in groups)
    incoming = f"{100 * group['total'] / total:.3g}%"
    outgoing = f"{100 * group['selected'] / selected:.3g}%" if selected else 'empty selection'
    return f"{panel['population']} · {panel['focus']}: {incoming} → {outgoing}"


def cohort(ax, panel):
    from figures import INK, LINE, MUTED, items, tone, words
    groups=items(panel['groups'],4,2)
    population=words(panel['population'],36)
    selection=words(panel['selection'],64 if 'destinations' in panel else 36)
    counts=[]
    palette=('blue','teal','purple','orange')
    for i,group in enumerate(groups):
        total,selected=group['total'],group['selected']
        if type(total) is not int or type(selected) is not int or not 0<=selected<=total<=100_000_000:
            raise ValueError('Supply integer counts with selected between zero and total.')
        counts.append((words(group['label'],24),total,selected,tone(group.get('tone',palette[i]))[1]))
    n=sum(total for _,total,_,_ in counts)
    k=sum(selected for _,_,selected,_ in counts)
    if n==0:
        raise ValueError('The source population must contain at least one item.')

    if 'destinations' in panel:
        destinations = [words(label, 36) for label in items(panel['destinations'], 2, 2)]
        focus = panel.get('focus')
        if focus is not None and sum(label == focus for label, *_ in counts) != 1:
            raise ValueError('Choose a unique group label for focus.')
        selected_style = tone(panel.get('selectedTone', 'neutral'))
        draw_destinations(ax, population, selection, destinations, counts, n, k, focus, selected_style)
        return

    height=3.4+1.15*((len(counts)+1)//2)
    ax.set(xlim=(0,1),ylim=(0,height))
    ax.axis('off')
    left,width=.03,.94
    selected_width=width*k/n
    source_y,detail_y=height-.65,height-1.95
    ax.text(left,height-.29,f'{population}   {n:,}',weight='bold',color=INK,fontsize=15)
    ax.barh(source_y,width,left=left,height=.34,color=LINE)
    if k:
        ax.add_patch(Polygon([(left,source_y-.17),(left+selected_width,source_y-.17),
                              (left+width,detail_y+.19),(left,detail_y+.19)],
                             closed=True,facecolor='#eff4f6',edgecolor=LINE,lw=.9))
    ax.text(left+.012,height-1.38,f'{selection}   {k:,} of {n:,}  ({100*k/n:.3g}%)',
            fontsize=12,color=INK,weight='bold',bbox=dict(facecolor='white',edgecolor='none',pad=2))
    start=0
    for _,_,selected,color in counts:
        if selected:
            for y,h,denominator in ((source_y,.34,n),(detail_y,.38,k)):
                ax.add_patch(Rectangle((left+width*start/denominator,y-h/2),
                                       width*selected/denominator,h,facecolor=color))
        start+=selected
    if not k:
        ax.text(left,detail_y,'Empty selection',color=MUTED,fontsize=12)
    # Equal-length tracks let readers compare proportions across different denominators.
    for i,(label,total,selected,color) in enumerate(counts):
        x=left+.49*(i%2)
        y=height-2.62-1.15*(i//2)
        ax.text(x,y+.09,label,va='center',fontsize=13,weight='bold',color=color)
        rate=f'{selected:,} of {total:,} selected ({100*selected/total:.3g}%)' if total else 'No items in this group'
        ax.text(x,y-.14,rate,va='center',fontsize=10,color=INK)
        for j,(scope,count,denominator) in enumerate([('All',total,n),('Selected',selected,k)]):
            row=y-.47-.33*j
            begin=x+.09
            ax.text(x,row,scope,va='center',fontsize=10,color=MUTED)
            ax.plot([begin,begin+.115],[row,row],lw=5,color=LINE,solid_capstyle='butt')
            if denominator:
                fraction=count/denominator
                ax.plot([begin,begin+.115*fraction],[row,row],lw=5,color=color,solid_capstyle='butt')
                value=f'{count:,} of {denominator:,}  ·  {100*fraction:.3g}%'
            else:
                value='0 items'
            ax.text(begin+.126,row,value,va='center',fontsize=10,weight='bold',color=INK)

def draw_destinations(ax, population, selection, destinations, counts, total, selected, focus, selected_style):
    """Trace two exhaustive outcomes. Each arrow means movement, and each count names its denominator."""
    from figures import INK, LINE, MUTED

    ax.set(xlim=(0, 100), ylim=(0, 100))
    ax.axis('off')

    def label(x, y, value, size, color=INK, **kwargs):
        ax.text(x, y, value, fontsize=size, color=color, va='center',
                weight='bold', parse_math=False, **kwargs)

    def box(x, y, w, h, face, edge):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=.15,rounding_size=1',
                                    facecolor=face, edgecolor=edge, lw=1.2))

    # Separate the branch labels from the numbers. Neither path has a quantitative width.
    src_y = 58 if focus else 51
    top, bottom = src_y+19, src_y-19
    box(1, src_y-19, 28, 38, '#f1f5f5', LINE)
    label(3, src_y+12, fill(population, 22), 12)
    label(3, src_y+2, f'{total:,}', 19)
    for i, (name, n, _, color) in enumerate(counts):
        y = src_y-7-(i//2)*6
        x = 3+(i%2)*13
        label(x, y, fill(f'{n:,} {name}', 16), 9, color)
    ax.plot([29.3, 34, 34], [src_y, src_y, top], color=MUTED, lw=1.7)
    ax.plot([34, 34], [src_y, bottom], color=MUTED, lw=1.7)
    for idx, (y, count, dest) in enumerate(zip((top, bottom), (total-selected, selected), destinations)):
        ax.annotate('', xy=(40, y), xytext=(33.8, y),
                    arrowprops=dict(arrowstyle='-|>', color=MUTED, lw=1.7))
        face, edge = selected_style if idx else ('white', LINE)
        box(40, y-16, 59, 32, face, edge)
        label(42, y+7, fill(dest, 33), 13)
        label(97, y+7, f'{count:,}', 16, ha='right')
        for i, (name, n, take, color) in enumerate(counts):
            amount = take if idx else n-take
            x = 42 + (i%2)*28.5
            row = y-3-(i//2)*8
            rate = f'{100*amount/n:.3g}%' if n else '—'
            label(x, row, fill(f'{amount:,} of {n:,} {name} · {rate}', 32), 9, color)
    if focus:
        name, n, take, color = next(group for group in counts if group[0]==focus)
        ax.axhline(y=17, xmin=.01, xmax=.99, color=LINE, lw=1)
        label(2, 9, fill(name, 17), 13, color)
        def share(amount, denom):
            return f'{100*amount/denom:.3g}%  ({amount:,}/{denom:,})' if denom else 'No items'
        for x, amount, denom, scope in [(25,n,total,population),(67,take,selected,selection)]:
            label(x, 11, share(amount,denom), 15, color)
            label(x, 4, fill(scope, 34), 10, MUTED)
        ax.annotate('', xy=(61,10), xytext=(54,10),
                    arrowprops=dict(arrowstyle='-|>', color=MUTED, lw=1.7))
