"""A range bracket in data coordinates; the caption has its own line."""
def range_bracket(ax, left, right, tip, spine, color):
    ax.plot([left,left,right,right],[tip,spine,spine,tip],
            color=color,linewidth=1.45,solid_capstyle='round',solid_joinstyle='round')
