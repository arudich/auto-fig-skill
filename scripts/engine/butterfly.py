"""A radix-two Fourier stage with both outputs derived from the same partials."""
import math

import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch


def fft_pair(samples, k):
    from figures import items, number
    values = np.array([number(v) for v in items(samples, 16, 4)])
    n = len(values)
    if n not in (4, 8, 16) or type(k) is not int or not 0 <= k < n // 2:
        raise ValueError('Use 4, 8 or 16 real samples and an integer bin from 0 through N/2 − 1.')
    even, odd = (np.fft.fft(values[offset::2])[k] for offset in (0, 1))
    rotated = odd * np.exp(-2j * math.pi * k / n)
    return even, odd, rotated, even + rotated, even - rotated


def display(z):
    def component(x):
        return f'{float(x):.3g}'.replace('-', '−')
    r, i = (0 if abs(x) < 1e-10 else x for x in (z.real, z.imag))
    if not i:
        return component(r)
    magnitude = '' if abs(i) == 1 else component(abs(i))
    sign = (' − ' if i < 0 else ' + ') if r else ('−' if i < 0 else '')
    return (component(r) if r else '') + sign + magnitude + 'i'


def butterfly(ax, panel):
    """Link the defining sum, its weights, and the two outputs they produce."""
    from figures import INK, MUTED, tone

    samples = panel.get('samples', [4, 2, 1.5, 1, 2, 4, 3.5, 3])
    k = panel.get('k', 1)
    even, _, odd_term, first, second = fft_pair(samples, k)
    n = len(samples)
    other = k + n // 2
    blue, amber = (tone(t)[1] for t in ('blue', 'orange'))
    purple = '#715096'
    top, bottom = -130, 942
    ax.set(xlim=(0, 1000), ylim=(bottom, top), aspect='equal')
    ax.axis('off')

    def label(x, y, value, size=12, color=INK, align='left', math=False):
        ax.text(x, y, value, ha=align, va='center', fontsize=size, color=color,
                weight='semibold', parse_math=math, math_fontfamily='dejavusans')

    def band(x, y, width, height, color):
        ax.add_patch(FancyBboxPatch((x,y), width,height, boxstyle='round,pad=0,rounding_size=8',
                                   linewidth=0, facecolor=color, zorder=-1))

    def inset(x, y, width, height):
        return ax.inset_axes([x/1000,(bottom-y-height)/(bottom-top),width/1000,height/(bottom-top)])

    def subscript(index):
        return str(index).translate(str.maketrans('0123456789','₀₁₂₃₄₅₆₇₈₉'))

    def phase_arrow(x, y, freq, index, radius, color):
        angle=-2*math.pi*freq*index/n
        ax.add_patch(Circle((x,y),radius,ec='#b5c2c7',fc='white',lw=.85))
        ax.plot([x,x+radius],[y,y],color='#a7b3b6',lw=1)
        tip=(x+radius*math.cos(angle),y-radius*math.sin(angle))
        ax.add_patch(FancyArrowPatch((x,y),tip,arrowstyle='-|>',color=color,lw=1.8,
                                     mutation_scale=min(radius*.8,11),shrinkA=0,shrinkB=0))

    input_color = '#146561'
    sub = subscript(k)
    exponent = 'n' if k == 1 else f'{k}n'
    weight = r'$1$' if k == 0 else rf'$e^{{-2\pi i\,{exponent}/{n}}}$'
    # Index names the frequency; the value stored there is the complex coefficient.
    label(12,-113,'One Output per Frequency',17)
    label(12,-80,'Each frequency gets an output slot called a bin.',11.7)
    label(12,-53,'X[k] is the complex measurement in slot k.',12,purple)
    cycles='cycle' if k==1 else 'cycles'
    label(12,-29,f'X[{k}] tests {k} {cycles} across N = {n} samples.',12)
    label(490,-113,f'Pair Each Frequency With the One {n//2} Slots Away',14)
    label(495,-83,'k',12,MUTED)
    label(495,-56,f'k + {n//2}',12,MUTED)
    pitch=411/(n//2)
    for index in range(n//2):
        x=575+(index+.5)*pitch
        chosen=index==k
        band(x-pitch*.42,-98,pitch*.84,57,'#eee8f5' if chosen else '#f1f4f5')
        color=purple if chosen else MUTED
        label(x,-83,str(index),13,color,'center')
        label(x,-56,str(index+n//2),13,color,'center')
    label(490,-23,f'{n//2} extra cycles ÷ {n} samples = ½ extra turn per sample step.',10.5,purple)
    ax.plot([12,981],[-6,-6],lw=1,color='#cdd9dd')
    label(12, 17, f'Split the Sum for Frequency {k} by Sample Position',18)
    label(12, 44, 'Example input values in teal. Scale each arrow by its sample value, then add within each group.',11.5)
    label(69, 92, rf'$X[{k}]$', 24, purple, 'center', True)
    label(139, 92, '=', 20, MUTED, 'center')
    label(197, 90, r'$\sum_{n=0}^{N-1}$', 19, INK, 'center', True)
    label(291, 92, r'$x[n]$', 24, input_color, 'center', True)
    label(348, 92, '·', 20, MUTED, 'center')
    label(438, 92, weight, 23, INK, 'center', True)
    label(560, 92, '=', 20, MUTED, 'center')
    label(651, 92, 'E'+sub, 23, blue, 'center')
    label(741, 92, '+', 20, MUTED, 'center')
    label(832, 92, 'T'+sub, 23, amber, 'center')
    for x, desc, color in ((69,'Complex result',purple),(197,'Sum',INK),(291,'Input value',input_color),
                           (438,'Phase weight',INK),(651,'Even sum',blue),(832,'Odd sum',amber)):
        label(x, 136, desc, 11.5, color, 'center')

    for parity, left, symbol, name, color, fill, total in (
        (0,10,'E','Even',blue,'#eff5fb',even), (1,508,'T','Odd',amber,'#fcf3e9',odd_term)
    ):
        band(left, 155, 479, 183, fill)
        label(left+15, 176, f'Sum the {name} Positions', 14.5, color)
        label(left+15, 205, 'Index n', 10.5, MUTED)
        label(left+15, 231, 'Sample x[n]', 10.5, input_color)
        label(left+15, 260, 'Phase weight', 10.5, color)
        group=range(parity,n,2)
        for col,j in enumerate(group):
            x=left+112+(col+.5)*355/len(group)
            label(x, 205, str(j), 11.5, color, 'center')
            label(x, 231, display(samples[j]), 10 if n==16 else 12, input_color, 'center')
            phase_arrow(x,260,k,j,12,color)
        desc='even' if parity==0 else 'odd'
        label(left+18, 296, symbol+sub+' =', 14, color)
        label(left+87, 291, rf'$\sum_{{n\;\mathrm{{{desc}}}}}$', 15, color, 'center', True)
        label(left+152, 296, r'$x[n]$', 15, input_color, 'center', True)
        label(left+216, 296, weight, 14, INK, 'center', True)
        label(left+457, 295, '=  '+display(total), 12.5, color, 'right')

        detail = f'{n//2}-point transform of the even samples' if parity==0 else (
            f'{n//2}-point transform of the odd samples, rotated by {display(-360*k/n)}°')
        label(left+15, 325, detail, 9.8, MUTED)

    label(12, 362, 'Use Both Sums Twice', 18)
    label(12, 390, f'Compute E{sub} and T{sub} using frequency {k}. The partner frequency {other} reuses both totals.', 12)

    # Same scale and origin across both sums; the purple chord is what the spectrum measures.
    pts = np.array([0, even, first, second])
    xmin, xmax = min(pts.real), max(pts.real)
    ymin, ymax = min(pts.imag), max(pts.imag)
    cx, cy = (xmin+xmax)/2, (ymin+ymax)/2
    scale = max(xmax-xmin, ymax-ymin) or 1
    for x, freq, sign, value in ((153,k,'+',first),(445,other,'−',second)):
        label(x-55, 425, f'X[{freq}]', 16, purple, 'center')
        label(x-16, 425, '=', 14, MUTED, 'center')
        label(x+14, 425, 'E'+sub, 16, blue, 'center')
        label(x+44, 425, sign, 14, MUTED, 'center')
        label(x+75, 425, 'T'+sub, 16, amber, 'center')
        box = inset(x-112,438,224,84)
        box.set(xlim=(cx-.83*scale,cx+.83*scale), ylim=(cy-.58*scale,cy+.58*scale), aspect='equal')
        box.axis('off')
        # Collinear contributions can retrace the same pixels. Offset the parallel
        # arrows and join equal endpoints so cancellation and addition stay visible.
        parallel = abs((even.conjugate()*odd_term).imag) <= 1e-12*scale**2
        axis = max((even,odd_term), key=abs)
        separation = .10*scale*1j*axis/abs(axis) if parallel and axis else 0
        if separation:
            for base, end in ((0,-separation),(even,even-separation),(value,value+separation)):
                box.plot([base.real,end.real],[base.imag,end.imag], color='#a9b8bd', lw=.8, ls=':')
        for a,b,color,style,offset in ((0,even,blue,'-',-separation),(even,value,amber,'-',0),
                                      (0,value,purple,'--',separation)):
            if abs(b-a) > scale*1e-12:
                a, b = a+offset, b+offset
                box.add_patch(FancyArrowPatch((a.real,a.imag),(b.real,b.imag),arrowstyle='-|>',
                              color=color,linestyle=style,lw=1.9,mutation_scale=12,
                              connectionstyle='arc3,rad=0',shrinkA=0,shrinkB=0))
        box.scatter([0],[0], s=18, color=INK, zorder=5)
        label(x, 542, f'X[{freq}] = '+display(value), 12, purple, 'center')
        label(x, 564, f'Arrow length  {display(abs(value))}', 11.5, purple, 'center')

    label(645, 423, 'Strength Across All Frequencies', 14)
    spectrum = np.abs(np.fft.fft(samples))
    chart = inset(655,440,306,70)
    indices = np.arange(n)
    chart.bar(indices, spectrum, color=[purple if j in (k,other) else '#bdcbd0' for j in indices], width=.62)
    chart.set(xlim=(-.7,n-.3), ylim=(0,max(float(max(spectrum)),1e-12)*1.35), xticks=indices, yticks=[])
    chart.tick_params(axis='x', length=0, pad=3, labelsize=8.5)
    for edge in ('top','left','right'):
        chart.spines[edge].set_visible(False)
    chart.spines['bottom'].set_color('#a6b5ba')
    for j in (k,other):
        chart.annotate(display(spectrum[j]),(j,spectrum[j]),xytext=(0,3),textcoords='offset points',
                       ha='center',color=purple,fontsize=9,weight='bold')
    label(645, 547, f'Purple bars measure |X[{k}]| and |X[{other}]|.', 10.7, purple)
    label(645, 569, 'Each bar height is the magnitude |X[k]|.', 10.7, MUTED)
    ax.plot([12,981],[592,592],lw=1,color='#cdd9dd')

    label(12, 622, f'Why Frequencies {k} and {other} Share These Sums', 18)
    label(26, 664, 'Fixed Sample', 11.5, MUTED)
    for x,freq in ((285,k),(554,other)):
        label(x, 664, f'Weight at frequency {freq}', 11.5, INK)
    label(786, 664, 'Extra Rotation', 11.5, MUTED)
    for j,y,color in ((2,707,blue),(1,781,amber)):
        band(10,y-27,972,55,'#eff5fb' if j%2==0 else '#fcf3e9')
        label(26,y,f'n = {j}   ·   '+('even' if j==2 else 'odd'),13,color)
        for x,freq in ((285,k),(554,other)):
            turns=freq*j
            phase_arrow(x,y,freq,j,20,color)
            label(x+35,y,f'{turns}/{n} turn',12,color)
        label(786,y,'1 turn  ·  same' if j==2 else '½ turn  ·  reversed',12.5,color)
    label(12, 827, 'Half a turn more per step preserves every even-position weight and reverses every odd-position weight.', 11.2)

    alt=(k+1)%(n//2)
    alt_other=alt+n//2
    alt_even,_,alt_odd,_,_=fft_pair(samples,alt)
    band(10,851,973,43,'#f2edf7')
    label(24,872,f'Pair {alt} and {alt_other}',13,purple)
    label(195,872,f'Use weights for frequency {alt}:',11.5)
    label(480,872,f'E{subscript(alt)} = '+display(alt_even),12,blue)
    label(730,872,f'T{subscript(alt)} = '+display(alt_odd),12,amber)
    label(24, 927, 'Repeat at Every Split', 13)
    label(270, 927, r'All $N$ frequencies: direct sums  $O(N^2)$     →     radix-2 FFT  $O(N\,\log_2 N)$', 13, math=True)
