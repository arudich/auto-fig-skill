"""Draw a 2D linear map from its matrix, on a common length scale."""
import numpy as np



def linear_map(ax, panel):
    from figures import INK, LINE, MUTED, items, point, tone
    matrix = np.array([point(row) for row in items(panel['matrix'], 2, 2)])
    basis = panel.get('basis', 'coordinate')
    if basis not in ('coordinate', 'principal'):
        raise ValueError('Choose coordinate or principal directions.')
    left, stretch, right = np.linalg.svd(matrix)
    # Choose reproducible signs for the paired arrows without changing the map.
    for i, row in enumerate(right):
        if row[np.argmax(np.abs(row))] < 0:
            right[i] *= -1
            left[:, i] *= -1
    identity = np.eye(2)
    if basis == 'principal':
        stages = [('Input Directions', right.T, ('v₁','v₂')),
                  ('Align With Vᵀ', identity, ('e₁','e₂')),
                  ('Stretch With Σ', np.diag(stretch), ('σ₁e₁','σ₂e₂')),
                  ('Orient With U', matrix @ right.T, ('σ₁u₁','σ₂u₂'))]
    else:
        stages = [('Input Directions', identity, ('e₁','e₂')),
                  ('Apply A', matrix, ('Ae₁','Ae₂'))]
    angles = np.linspace(0, 2*np.pi, 1025)
    circle = np.array([np.cos(angles), np.sin(angles)])
    ax.axis('off')
    n = len(stages)
    limit = 1.16 * max(1, stretch[0])
    for i, (name, transform, labels) in enumerate(stages):
        cx = (i + .5) / n
        ax.text(cx,.96,name,ha='center',va='center',weight='bold',fontsize=12,color=INK,transform=ax.transAxes)
        chart = ax.inset_axes([i/n+.012,.24,1/n-.024,.63])
        chart.set(xlim=(-limit,limit),ylim=(-limit,limit),aspect='equal')
        chart.axis('off')
        chart.axhline(0,color=LINE,lw=.9)
        chart.axvline(0,color=LINE,lw=.9)
        curve = transform @ circle
        chart.fill(*curve, color='#edf3f7')
        chart.plot(*curve, color='#71858e',lw=1.25)
        for j, label in enumerate(labels):
            color = tone(('blue','teal')[j])[1]
            end = transform[:,j]
            chart.annotate('',xy=end,xytext=(0,0),
                           arrowprops=dict(arrowstyle='-|>',color=color,lw=2,shrinkA=0,shrinkB=0))
            chart.scatter(*end,s=15,facecolor=color,zorder=4)
            ax.text(cx,.17-.11*j,f'{label}    length {np.linalg.norm(end):.3g}',ha='center',
                    va='center',weight='bold',color=color,fontsize=10,transform=ax.transAxes)
        if i+1<n:
            ax.text((i+1)/n,.55,'→',ha='center',va='center',color=MUTED,fontsize=15,transform=ax.transAxes)
    matrix_label = '      '.join('['+'   '.join(f'{x:g}' for x in row)+']' for row in matrix)
    ax.set_title('A   (rows)     '+matrix_label,loc='left',fontsize=11,color=INK,pad=5)
