"""Link measured curvature on a quadratic to a limited-memory search direction."""
import numpy as np


def trace_with_coefficients(panel):
    from figures import items, point
    matrix = np.array([point(v) for v in items(panel.get('matrix', [[1,0],[0,9]]), 2, 2)])
    path = np.array([point(v) for v in items(panel.get('path', [[5,3],[4,2],[3,2]]), 3, 3)])
    if not np.array_equal(matrix, matrix.T) or np.linalg.eigvalsh(matrix)[0] <= 0:
        raise ValueError('Choose a symmetric positive-definite quadratic.')
    steps = np.diff(path, axis=0)
    changes = steps @ matrix
    products = (steps*changes).sum(axis=1)
    if np.any(products <= 0) or not np.any(path[-1]):
        raise ValueError('Choose distinct consecutive iterates and a nonstationary endpoint.')
    gradient = matrix @ path[-1]
    q = gradient.copy()
    alpha = np.empty(len(steps))
    backward, forward = [], []
    for i in reversed(range(len(steps))):
        alpha[i] = steps[i] @ q / products[i]
        q = q - alpha[i]*changes[i]
        backward.append(q)
    gamma = products[-1] / (changes[-1] @ changes[-1])
    r = gamma*q
    beta = np.empty(len(steps))
    for i in range(len(steps)):
        beta[i] = changes[i] @ r / products[i]
        r = r + (alpha[i]-beta[i])*steps[i]
        forward.append(r)
    return (matrix, path, steps, changes, gradient, backward, gamma, forward), alpha, beta


def curvature_trace(panel):
    return trace_with_coefficients(panel)[0]


def curvature(ax, panel):
    from figures import INK, MUTED, tone
    trace,alpha,beta = trace_with_coefficients(panel)
    matrix, path, steps, changes, g, backward, gamma, forward = trace
    colors = [tone(t)[1] for t in ('blue', 'purple')]
    descent = '#ba541f'
    if panel.get('showCoefficients') is True:
        ax.set_axis_off()
        for x,title,equation,update,order,symbol,weights in (
                (.025,'Backward · Remove Along Δg','α = (Δx · q) / (Δx · Δg)','q ← q − α Δg',[1,0],'α',alpha),
                (.515,'Forward · Restore Along Δx','β = (Δg · r) / (Δx · Δg)','r ← r + (α − β) Δx',[0,1],'β',beta)):
            ax.text(x,.20,title,transform=ax.transAxes,fontsize=14,weight='bold',color=INK)
            ax.text(x,.143,equation,transform=ax.transAxes,fontsize=12,color=INK)
            ax.text(x,.093,update,transform=ax.transAxes,fontsize=12,color=INK)
            for j,i in enumerate(order):
                ax.text(x+j*.22,.05,f"{('Older','Newer')[i]}   {symbol} = {weights[i]:.3g}",
                        transform=ax.transAxes,fontsize=11,color=colors[i],weight='semibold')
        ax=ax.inset_axes([0,.24,1,.76])
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis('off')

    def label(x, y, value, size=11, color=INK, align='left'):
        ax.text(x, y, value, ha=align, va='center', fontsize=size, color=color, weight='semibold')

    def fmt(v):
        return '(' + ', '.join(f'{a:.3g}'.replace('-', '−') if abs(a) > 1e-12 else '0' for a in v) + ')'

    label(.02, .95, 'Two Steps Across a Quadratic Valley', 15)
    chart = ax.inset_axes([.015, .22, .46, .61])
    center = path[-1]
    span = np.ptp(np.vstack([path, [0., 0.]]), axis=0).max()
    vectors = [-g, -forward[-1]]
    ends = [center + .34*span*v/np.linalg.norm(v) for v in vectors]
    bounds = np.vstack([path, [0., 0.], ends])
    midpoint = (bounds.max(axis=0) + bounds.min(axis=0))/2
    radius = np.ptp(bounds, axis=0).max()*.65
    ticks = np.linspace(-radius, radius, 180)
    x, y = np.meshgrid(ticks+midpoint[0], ticks+midpoint[1])
    energy = (matrix[0,0]*x*x + 2*matrix[0,1]*x*y + matrix[1,1]*y*y)/2
    levels = np.square(np.linspace(0, np.sqrt(energy.max())*1.001, 18))
    chart.contourf(x, y, energy, levels=levels, cmap='Blues', alpha=.24)
    chart.contour(x, y, energy, levels=levels[1:], colors='#9ab2c0', linewidths=.65)
    chart.set_aspect('equal')
    chart.set_axis_off()
    chart.scatter(0, 0, marker='*', color='#203447', s=120, zorder=4, edgecolor='white')
    for i, (start, end) in enumerate(zip(path, path[1:])):
        chart.plot(*np.vstack([start, end]).T, color=colors[i], lw=3, solid_capstyle='round')
        chart.scatter(*start, color=colors[i], edgecolor='white', s=48, zorder=4)
    for end, color, style in zip(ends, (MUTED, descent), ('--', '-')):
        chart.annotate('', xy=end, xytext=center, arrowprops=dict(arrowstyle='-|>', color=color,
                       lw=2.4, linestyle=style, mutation_scale=16, shrinkA=0, shrinkB=0))
    chart.scatter(*center, color='white', edgecolor=INK, s=46, lw=1.8, zorder=5)
    ax.scatter(.032, .155, marker='*', s=85, color='#203447')
    label(.049, .155, 'Minimum', 10)
    ax.scatter(.205, .155, s=40, facecolor='white', edgecolor=INK)
    label(.222, .155, 'Current iterate', 10)
    label(.025, .085, '⇢  Steepest descent', 10, MUTED)
    label(.238, .085, '➜  L-BFGS direction', 10, descent)
    label(.025, .03, 'Direction arrows shown at equal length.', 9.3, MUTED)

    label(.515, .95, 'Save What Each Step Changed', 15)
    for x, text in ((.515, 'Pair'), (.62, 'Step  Δx'), (.80, 'Gradient  Δg')):
        label(x, .845, text, 10, MUTED)
    for i in range(2):
        y = .77 - .082*i
        for x, txt in ((.515, ('Older','Newer')[i]), (.62, fmt(steps[i])), (.80, fmt(changes[i]))):
            label(x, y, txt, 10.5, colors[i])
    label(.515, .605, 'm pairs store 2mn numbers in n dimensions', 9, MUTED)
    label(.515, .53, 'Apply the Stored Curvature', 15)
    label(.515, .466, 'Start with gradient', 10.5)
    label(.975, .466, fmt(g), 11, INK, 'right')
    for y, heading, order, values in ((.358, 'Subtract Along Δg', [1,0], backward),
                                      (.179, 'Add Along Δx', [0,1], forward)):
        label(.515, y, heading, 10.5)
        for j, i in enumerate(order):
            label(.725+j*.165, y+.023, ('Older','Newer')[i], 9, colors[i], 'center')
            label(.725+j*.165, y-.027, fmt(values[j]), 10, colors[i], 'center')
        label(.808, y, '→', 11, MUTED, 'center')
    label(.515, .268, f'Scale by {gamma:.3g}', 9.5, MUTED)
    label(.515, .064, 'Reverse sign for descent', 10.5, descent)
    label(.975, .064, fmt(-forward[-1]), 11, descent, 'right')
