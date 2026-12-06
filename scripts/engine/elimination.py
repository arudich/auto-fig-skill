"""An aligned explanation of a narrowing interval, with optional sequential baseline."""
from matplotlib.patches import Rectangle
from brackets import range_bracket


def elimination(ax, p):
    from figures import items, words, text, INK, MUTED, TONES
    vals = [words(v,10) for v in items(p['values'],32)]
    n = len(vals)
    probes = items(p['probes'],12)
    target = words(p['target'],10)
    lo,hi = 0,n-1
    rows=[]
    numeric=all(type(v) in (int,float) for v in p['values']) and type(p['target']) in (int,float)
    for step in probes:
        i = step['at']
        action = step['keep']
        if type(i) is not int or not lo<=i<=hi or action not in ('left','right','found'):
            raise ValueError('Each probe needs an active index and left, right or found.')
        rows.append((lo,i,hi,action))
        if action=='found':
            if vals[i]!=target or len(rows)!=len(probes):
                raise ValueError('The final probe must identify the target.')
            break
        if action=='left': hi=i-1
        else: lo=i+1
    if rows[-1][-1]!='found':
        raise ValueError('Supply all probes through the match.')
    baseline = p.get('linear',False)
    ax.axis('off')
    ax.set(xlim=(0,1),ylim=(0,1))
    chart_w=.75 if baseline else 1
    dx=chart_w/n
    row_h=1/(len(rows)+(2.67 if baseline else .38))
    first_y=1-.94*row_h if baseline else .94
    def draw_row(y, low, high, checked, surviving, label):
        text(ax,.008,y,label,ha='left',size=12,weight='bold')
        offset=(n-(high-low+1))*dx/2
        for j in range(low,high+1):
            x=offset+(j-low)*dx+.003
            fill,edge=TONES['orange' if j==checked else 'teal' if j in surviving else 'neutral']
            ax.add_patch(Rectangle((x,y-row_h*.52),dx-.005,row_h*.34,fc=fill,ec='none'))
            text(ax,x+(dx-.005)/2,y-row_h*.35,vals[j],size=min(12,165/n),color=edge,weight='bold')
        if surviving:
            a=offset+(surviving.start-low)*dx+.004;b=offset+(surviving.stop-low)*dx-.004
            range_bracket(ax,a,b,y-row_h*.55,y-row_h*.62,TONES['teal'][1])
    for k,(lo,i,hi,action) in enumerate(rows):
        surviving=range(lo,i) if action=='left' else range(i+1,hi+1) if action=='right' else range(0)
        decision='match' if action=='found' else 'keep '+action
        if numeric:
            relation='=' if action=='found' else '<' if p['values'][i]<p['target'] else '>'
            decision=f'{vals[i]} {relation} {target}   ·   {decision}'
        else:
            decision=f'{vals[i]}   →   {decision}'
        draw_row(first_y-k*row_h,lo,hi,i,surviving,f'Check {k+1}   ·   {decision}')
    if baseline:
        i=vals.index(target)
        midpoint=all(probe in ((left+right)//2,(left+right+1)//2) for left,probe,right,_ in rows)
        method='Binary Search' if midpoint and numeric and p['values']==sorted(p['values']) else 'Range Search'
        boundary=first_y-(len(rows)-.21)*row_h
        ax.axhline(boundary,color='#b2c6c2',linewidth=1.35)
        ax.plot([.762,.762],[.045,.97],color='#d7e2e0',lw=1)
        def heading(y,name):
            text(ax,.008,y,name,size=17,weight='bold',color=INK,ha='left')
        heading(1-.29*row_h,method)
        heading(boundary-.43*row_h,'Linear Search')
        draw_row(boundary-1.02*row_h,0,n-1,i,range(0,i),'Check From the Left')
        def result(y,count,cost):
            text(ax,.79,y,f'{count} checks',size=16,ha='left',color=TONES['orange'][1],weight='bold')
            if cost:
                text(ax,.79,y-.49*row_h,'Worst case',size=10,ha='left',color=MUTED)
                text(ax,.79,y-.89*row_h,words(cost,16),size=14,ha='left',weight='bold')
        result(first_y+(.32*row_h if len(rows)==1 else 0),len(rows),p.get('cost'))
        result(boundary-.52*row_h,i+1,'O(n)')
        if len(rows)>=3:
            sizes=' → '.join(str(high-low+1) for low,_,high,_ in rows)
            if len(sizes)<=32:
                text(ax,.79,first_y-1.65*row_h,'Candidates',size=10,ha='left',color=MUTED)
                text(ax,.79,first_y-2.02*row_h,sizes,size=10,ha='left',weight='bold')
