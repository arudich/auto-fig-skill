"""Compute static SVG marks in an isolated, resource-limited QuickJS process."""
from functools import lru_cache
import base64
from io import BytesIO
import json
from xml.etree import ElementTree
import math
from pathlib import Path
import copy
import re
import subprocess
import sys
from xml.etree.ElementTree import Element, SubElement, tostring

TAGS = set('path polygon polyline rect circle ellipse line text'.split())
ATTRS = set('d points x y x1 y1 x2 y2 cx cy r rx ry width height transform fill stroke stroke-width stroke-dasharray stroke-dashoffset stroke-linecap stroke-linejoin opacity fill-opacity stroke-opacity fill-rule marker-end paint-order shape-rendering font-family font-size font-weight text-anchor dominant-baseline'.split())
TEXT_ATTRS = ATTRS | {'letter-spacing'}
MIN_EMBEDDED_HEIGHT = 36
JS_LITERAL = re.compile(r""" //[^\n]* | /\*[\s\S]*?\*/ |
                              (?P<string>"(?:[^"\\\r\n]|\\.)*"|'(?:[^'\\\r\n]|\\.)*') |
                              (?P<template>`(?:[^`\\]|\\.)*`) """, re.X)
TEMPLATE_VALUE = re.compile(r'\$\{[^{}]*\}')   # A value put into a template literal, as in `${n}`.
MATH_SPAN = re.compile(r'(?<!\\)\$(?:[^$\\\r\n]|\\.)+\$')
# A TeX control word ends before a subscript or digit. TeX spacing and brace commands such as
# \\, and \\; are one punctuation mark. JavaScript character escapes in the same literal must
# still be interpreted normally.
MATH_ESCAPE = re.compile(r'''\\(?:
    \\ | x[0-9A-Fa-f]{2} | u(?:[0-9A-Fa-f]{4}|\{[0-9A-Fa-f]+\}) |
    (?P<control>[A-Za-z]{2,}(?![A-Za-z]) | [,;:!{}|])
)''', re.X)
# A single backslash and a word in a string literal: \frac, which JavaScript reads as a form feed and rac.
TEX_NAME = re.compile(r'(?<!\\)\\([A-Za-z]{2,})(?![A-Za-z])')
# The command names the formula typesetter knows, stored so that a draw does not load the typesetter
# for them. The child process that runs a program can import nothing from this folder.
# tests/test_vector.py keeps the list equal to tex_words().
TEX_MORE = ('frac dfrac tfrac sqrt binom genfrac text mathrm mathbf mathit mathcal mathbb mathsf mathtt boldsymbol '
        'operatorname overline underline hat bar vec tilde dot ddot widehat widetilde left right begin end quad qquad '
        'displaystyle textstyle scriptstyle scriptscriptstyle substack overset underset bm bmod pmod underbrace overbrace le ge')


def tex_words():
    from matplotlib._mathtext import Parser
    from matplotlib._mathtext_data import tex2uni
    return frozenset(word for word in (*tex2uni, *Parser._function_names, *TEX_MORE.split()) if word.isalpha() and len(word) > 1)


TEX_WORDS = frozenset("""
AA AE BbbC BbbN BbbP BbbQ BbbR BbbZ Bumpeq Cap Colon Cup DH Delta Doteq Downarrow Equiv Finv Game Gamma Im Join Lambda
Ldsh Leftarrow Leftrightarrow Lleftarrow Longleftarrow Longleftrightarrow Longrightarrow Lsh Nearrow Nwarrow OE Omega
Phi Pi Pr Psi QED Rdsh Re Rightarrow Rrightarrow Rsh Searrow Sigma Subset Supset Swarrow Theta Thorn Uparrow
Updownarrow Upsilon Vdash Vert Vvdash Xi aa ac acute acwopencirclearrow adots ae aleph alpha amalg angle approx
approxeq approxident arccos arceq arcsin arctan arg ast asterisk asymp backcong backepsilon backprime backsim
backsimeq backslash bagmember bar barleftarrow barvee barwedge because begin beta beth between bigcap bigcirc bigcup
bigodot bigoplus bigotimes bigsqcup bigstar bigtriangledown bigtriangleup biguplus bigvee bigwedge binom blacksquare
blacktriangle blacktriangledown blacktriangleleft blacktriangleright bm bmod boldsymbol bot bowtie boxbar boxdot
boxminus boxplus boxtimes breve bullet bumpeq candra cap carriagereturn cdot cdotp cdots cent check checkmark chi circ
circeq circlearrowleft circlearrowright circledR circledS circledast circledcirc circleddash circumflexaccent clubsuit
clubsuitopen colon coloneq combiningacuteaccent combiningbreve combiningdiaeresis combiningdotabove
combiningfourdotsabove combininggraveaccent combiningoverline combiningrightarrowabove combiningthreedotsabove
combiningtilde complement cong coprod copyright cos cosh cot coth csc cup cupdot cupleftarrow curlyeqprec curlyeqsucc
curlyvee curlywedge curvearrowleft curvearrowright cwopencirclearrow dag dagger daleth danger dashleftarrow
dashrightarrow dashv ddag ddagger ddddot dddot ddot ddots deg degree delta det dfrac dh diamond diamondsuit digamma
dim disin displaystyle div divideontimes dot doteq doteqdot dotminus dotplus dots dotsminusdots doublebarwedge
downarrow downdownarrows downharpoonleft downharpoonright downzigzagarrow ell emdash emptyset end endash epsilon
eqcirc eqcolon eqdef eqgtr eqless eqsim eqslantgtr eqslantless equal equalparallel equiv eta eth exists exp
fallingdotseq flat forall frac frakC frakZ frown gamma gcd ge genfrac geq geqq geqslant gg ggg gimel gnapprox gneqq
gnsim grave greater gtrapprox gtrdot gtreqless gtreqqless gtrless gtrsim guillemotleft guillemotright guilsinglleft
guilsinglright hat hbar heartsuit hermitmatrix hom hookleftarrow hookrightarrow hslash iiiint iiint iint imageof imath
in increment inf infty int intercal invnot iota isinE isindot isinobar isins isinvb jmath kappa ker kernelcontraction
lambda lambdabar langle lasp lbrace lbrack lceil ldots le leadsto left leftarrow leftarrowtail leftbrace
leftharpoonaccent leftharpoondown leftharpoonup leftleftarrows leftparen leftrightarrow leftrightarrows
leftrightharpoons leftrightsquigarrow leftsquigarrow leftthreetimes leq leqq leqslant less lessapprox lessdot
lesseqgtr lesseqqgtr lessgtr lesssim lfloor lg lgroup lhd lim liminf limsup ll llcorner lll ln lnapprox lneqq lnsim
log longleftarrow longleftrightarrow longmapsto longrightarrow looparrowleft looparrowright lq lrcorner ltimes macron
maltese mapsdown mapsfrom mapsto mapsup mathbb mathbf mathcal mathit mathrm mathsf mathtt max measeq measuredangle
measuredrightangle merge mho mid min minus minuscolon models mp mu multimap nLeftarrow nLeftrightarrow nRightarrow
nVDash nVdash nabla napprox natural ncong ne nearrow neg neq nequiv nexists ngeq ngtr ngtrless ngtrsim ni niobar nis
nisd nleftarrow nleftrightarrow nleq nless nlessgtr nlesssim nmid not notin notsmallowns nparallel nprec npreccurlyeq
nrightarrow nsim nsimeq nsqsubseteq nsqsupseteq nsubset nsubseteq nsucc nsucccurlyeq nsupset nsupseteq ntriangleleft
ntrianglelefteq ntriangleright ntrianglerighteq nu nvDash nvdash nwarrow obar ocirc odot oe oequal oiiint oiint oint
omega ominus operatorname oplus origof oslash otimes overarc overbrace overleftarrow overleftrightarrow overline
overset parallel partial perp perthousand phi pi pitchfork plus pm pmod prec precapprox preccurlyeq preceq precnapprox
precnsim precsim prime prod propto prurel psi qquad quad questeq rangle rasp ratio rbrace rbrack rceil rfloor rgroup
rhd rho right rightModels rightangle rightarrow rightarrowbar rightarrowtail rightassert rightbrace rightharpoonaccent
rightharpoondown rightharpoonup rightleftarrows rightleftharpoons rightparen rightrightarrows rightsquigarrow
rightthreetimes rightzigzagarrow ring risingdotseq rq rtimes scrB scrE scrF scrH scrI scrL scrM scrR scre scrg
scriptscriptstyle scriptstyle scro scurel searrow sec setminus sharp sigma sim simeq simneqq sin sinewave sinh slash
smallin smallintclockwise smallointctrcclockwise smallowns smallsetminus smallvarointclockwise smile solbar spadesuit
spadesuitopen sphericalangle sqcap sqcup sqrt sqsubset sqsubseteq sqsubsetneq sqsupset sqsupseteq sqsupsetneq ss star
stareq sterling subset subseteq subseteqq subsetneq subsetneqq substack succ succapprox succcurlyeq succeq succnapprox
succnsim succsim sum sup supset supseteq supseteqq supsetneq supsetneqq swarrow tan tanh tau text textasciiacute
textasciicircum textasciigrave textasciitilde textexclamdown textquestiondown textquotedblleft textquotedblright
textstyle tfrac therefore theta thickspace thorn tilde times to top triangle triangledown triangleeq triangleleft
trianglelefteq triangleq triangleright trianglerighteq turnednot twoheaddownarrow twoheadleftarrow twoheadrightarrow
twoheaduparrow ulcorner underbar underbrace underline underset unlhd unrhd uparrow updownarrow updownarrowbar
updownarrows upharpoonleft upharpoonright uplus upsilon upuparrows urcorner vDash varepsilon varisinobar varisins
varkappa varlrtriangle varniobar varnis varnothing varphi varpi varpropto varrho varsigma vartheta vartriangle
vartriangleleft vartriangleright vdash vdots vec vee veebar veeeq vert wedge wedgeq widebar widehat widetilde wp wr xi
yen zeta
""".split())
# An author who writes \begin with one backslash is writing raw TeX, where \\ ends a row.
RAW_ENVIRONMENT = re.compile(r'(?<!\\)\\begin\{')
PRELUDE = """
// Older QuickJS builds lack the standard relative array index.
if (!Array.prototype.at) Object.defineProperty(Array.prototype, 'at', {
  configurable: true, writable: true,
  value: function at(index) {
    'use strict';
    if (this == null) throw new TypeError('Array.prototype.at needs a receiver.');
    const length = Math.min(Number.MAX_SAFE_INTEGER, Math.max(0, Math.trunc(+this.length) || 0));
    const offset = Math.trunc(+index) || 0;
    const position = offset < 0 ? length + offset : offset;
    return position >= 0 && position < length ? this[position] : undefined;
  }
});
const marks=[];
function draw(tag,attrs,text=''){
  if(tag==='arrow'){
    tag='line';
    attrs={...attrs,'marker-end':'url(#arrow)'};
  }
  // A palette entry given as a color: shapes take its tint as fill and its ink as stroke; text takes the ink.
  if(attrs&&typeof attrs==='object')for(const key of ['fill','stroke','color']){
    const value=attrs[key];
    if(value&&typeof value==='object'&&typeof value.ink==='string')
      attrs={...attrs,[key]:key==='fill'&&tag!=='text'&&tag!=='callout'&&typeof value.fill==='string'?value.fill:value.ink};
  }
  marks.push([tag,attrs,String(text)]);
}
"""

def state_rows(panel):
    return vector({
        'height': panel['height'],
        'data': {'columns': panel['columns'], 'rows': panel['rows']},
        'program': """fig.stateRows([40,18,920,(data.rows.length+1)*44],data.columns,data.rows);
                      const legend = 'Blue fill: changed value' +
                        (data.rows.some(row => row.length === 3) ? ' · Blue outline: selected column' : '');
                      fig.text(44,(data.rows.length+1)*44+44,legend,18,'#355f97','start');""",
    })


INVALID_ESCAPE = re.compile(r'(?<!\\)((?:\\\\)*)\\(u(?![0-9A-Fa-f]{4}|\{[0-9A-Fa-f]+\})|x(?![0-9A-Fa-f]{2}))')


def repair_math_escapes(source):
    """Keep TeX such as \\underbrace or \\xrightarrow in a math label from becoming a syntax error.

    In a JavaScript string, a backslash before u or x must begin a hex escape. Inside a $...$
    span the author meant a TeX command, so the backslash is doubled. Other escapes are kept
    and restore_math_labels handles the TeX words they consumed.
    """
    if '$' not in source or '\\' not in source:
        return source

    def literal(match):
        text = match['string']
        if not text:
            return match[0]
        return MATH_SPAN.sub(lambda span: INVALID_ESCAPE.sub(lambda m: m[1] + '\\\\' + m[2], span[0]), text)

    return JS_LITERAL.sub(literal, source)


CONTROL = {'\x0c': 'f', '\r': 'r', '\x08': 'b', '\t': 't', '\n': 'n', '\x0b': 'v'}   # What JavaScript reads \f, \r, ... as.


def as_repaired(text):
    """A pattern for TEXT that also matches where a control character is written again as its backslash and letter."""
    return ''.join('(?:' + re.escape(ch) + '|' + re.escape('\\' + CONTROL[ch]) + ')' if ch in CONTROL else re.escape(ch)
                   for ch in text)


def restore_math_labels(ctx, source, output):
    """Restore single TeX backslashes consumed by ordinary JavaScript string literals."""
    if '$' not in source or '\\' not in source:
        return output
    from quickjs import JSException

    replacements = {}

    def restore(span):
        rows = bool(RAW_ENVIRONMENT.search(span[0]))
        return MATH_ESCAPE.sub(lambda m: '\\' + m[0] if m['control'] else m[0] * 2 if rows and m[0] == '\\\\' else m[0],
                               span[0])

    # A formula built from several literals, as in '$\frac{2}{' + n + '}$', has no whole span in any
    # one of them. There a backslash before the name of a TeX command is restored wherever it stands.
    named = lambda literal: TEX_NAME.sub(lambda m: '\\' + m[0] if m[1] in TEX_WORDS else m[0], literal)
    pieces = {}

    for match in JS_LITERAL.finditer(source):
        literal = match['string'] or match['template']
        if not literal:
            continue
        if match['template'] and TEMPLATE_VALUE.search(literal):
            # `$\frac{a}{${n}}$` cannot be read without its values. Each part between them is a piece.
            for part in TEMPLATE_VALUE.split(literal[1:-1]):
                if named(part) != part:
                    try:
                        pieces.setdefault(ctx.eval('`' + part + '`'), set()).add(ctx.eval('`' + named(part) + '`'))
                    except JSException:
                        pass
            continue
        repaired = MATH_SPAN.sub(restore, literal)
        if named(repaired) != repaired:
            try:
                pieces.setdefault(ctx.eval('(' + literal + ')'), set()).add(ctx.eval('(' + named(repaired) + ')'))
            except JSException:
                pass
        if repaired != literal:
            try:
                label = ctx.eval('(' + literal + ')')
                corrected = ctx.eval('(' + repaired + ')')
            except JSException:
                continue
            replacements.setdefault(label, set()).add(corrected)
    pieces = sorted(((piece, next(iter(fixed))) for piece, fixed in pieces.items() if len(fixed) == 1 and len(piece) > 2),
                    key=lambda pair: -len(pair[0]))
    if not replacements and not pieces:
        return output
    marks = json.loads(output)
    for mark in marks:
        if mark[0] not in ('text','callout','textBox') or not isinstance(mark[2], str):
            continue
        if mark[2] in replacements:
            corrections = replacements[mark[2]]
            if len(corrections) != 1:
                raise ValueError('Use escaped backslashes or String.raw in ambiguous math labels.')
            mark[2] = next(iter(corrections))
        elif '$' in mark[2]:
            # The program can put one backslash back itself, as in '$\frac{1}{\pi}$'.replace(/\f/g,'\\f').
            whole = [fixed for label, fixed in replacements.items()
                     if CONTROL.keys() & set(label) and re.fullmatch(as_repaired(label), mark[2])]
            if len(whole) == 1 and len(whole[0]) == 1:
                mark[2] = next(iter(whole[0]))
                continue
            for piece, fixed in pieces:   # The piece as JavaScript read it, where no backslash stands before it.
                mark[2] = re.sub(r'(?<!\\)' + as_repaired(piece), lambda m: fixed, mark[2])
    return json.dumps(marks, ensure_ascii=True, separators=(',', ':'))


def same_words(value):
    """Compare titles without case, spacing, quote style or math delimiters."""
    if not isinstance(value, str):
        return ''
    value = value.replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"').replace('$', '')
    return ' '.join(value.casefold().split())


GRAYS = {'gray','grey','darkgray','darkgrey','dimgray','dimgrey','lightgray','lightgrey','silver',
         'slategray','slategrey','lightslategray','lightslategrey'}


def washed_out(color):
    """A mid-gray text color. Dark ink, saturated inks and white on a dark fill are left alone."""
    if not isinstance(color, str):
        return False
    color = color.strip().lower()
    if color in GRAYS:
        return True
    if re.fullmatch(r'#[0-9a-f]{3}', color):
        color = '#' + ''.join(c * 2 for c in color[1:])
    if not re.fullmatch(r'#[0-9a-f]{6}', color):
        return False
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    light = (.2126 * r + .7152 * g + .0722 * b) / 255
    return max(r, g, b) - min(r, g, b) <= 45 and .33 < light < .8


READING_SIZE = 14
# The page's face has no subscript glyphs, so a fallback font draws them as specks. Draw the plain
# character small and low instead.
SUBSCRIPTS = dict(zip('₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢⱼᵣᵤᵥ', '0123456789+-=()aeoxhklmnpstijruv'))
SUBSCRIPT_RUN = re.compile('([' + ''.join(SUBSCRIPTS) + ']+)')


def _set_label(node, label):
    """Put a plain label in a text node, with Unicode subscripts drawn at a readable size."""
    runs = SUBSCRIPT_RUN.split(label)
    node.text = runs[0]
    if len(runs) == 1:
        return
    size = float(node.get('font-size', 16))
    drop = round(.22 * size, 2)
    for low, normal in zip(runs[1::2], runs[2::2]):
        SubElement(node, 'tspan', {'font-size': str(round(.72 * size, 2)), 'dy': str(drop)}).text = ''.join(SUBSCRIPTS[c] for c in low)
        if normal:
            SubElement(node, 'tspan', {'dy': str(-drop)}).text = normal
        else:   # Two subscript runs never touch, so only the label's end reaches here.
            break


def readable_text(marks, ink):
    """The reader's text guarantees: no light or thin gray text, and no phrase below the reading size.

    Gray labels take the dark ink at 600 weight or more. A label of three or more words is at least
    READING_SIZE units tall; a number or a symbol keeps the size it was given.
    """
    for tag, attrs, *rest in marks:
        keys = {'text': ('fill', 'font-weight'), 'textBox': ('color', 'weight'), 'callout': ('fill', None)}.get(tag)
        if not keys or not isinstance(attrs, dict):
            continue
        if tag == 'text' and rest and isinstance(rest[0], str) and len(rest[0].split()) >= 3:
            try:
                if float(attrs.get('font-size', 16)) < READING_SIZE:
                    attrs['font-size'] = READING_SIZE
            except (TypeError, ValueError):
                pass
        if washed_out(attrs.get(keys[0])):
            attrs[keys[0]] = ink
        if keys[1]:
            weight = attrs.get(keys[1], 400 if tag == 'text' else 600)
            number = int(weight) if str(weight).isdigit() else {'bold': 700, 'bolder': 700}.get(weight, 400)
            if number < 600:
                attrs[keys[1]] = 600
    return marks


def vector(panel, *, canvas_width=1000, roles=None):
    return vector_layout(panel, canvas_width=canvas_width, roles=roles)[0]


def vector_layout(panel, *, canvas_width=1000, roles=None):
    """Return the rendered art and its height, sharing the work with the composer."""
    from drawing_roles import read_roles, vector_palette

    palette = vector_palette(read_roles(panel.get('roles', {})) if roles is None else roles)
    encoded_palette = json.dumps(palette, ensure_ascii=True, separators=(',',':'))
    keys = ('height','program','views','viewBounds','data','fitLabels','headline')
    spec = {key:panel[key] for key in keys if key in panel}
    encoded = json.dumps(spec, ensure_ascii=True, allow_nan=False, separators=(',',':'))
    # Only a drawer's own top-level program is trimmed. Typed panels keep the height they declared.
    return _vector_layout(encoded, canvas_width, encoded_palette, roles is not None,
                          roles is None and panel.get('kind') == 'vector')


@lru_cache(maxsize=48)
def _vector_layout(encoded, canvas_width, encoded_palette, embedded, trim=False):
    panel = json.loads(encoded)
    height=panel.get('height',600)
    source=panel.get('program')
    minimum=MIN_EMBEDDED_HEIGHT if embedded else 180
    if type(height) is not int or not minimum<=height<=1800:
        raise ValueError(f'Vector height must be {minimum}–1800.')
    if not isinstance(source,str) or not 1<=len(source)<=40000:
        raise ValueError('Supply a vector program of at most 40000 characters.')
    if 'views' in panel:
        views = panel['views']
        margin = 12 if embedded else 40
        bounds = panel.get('viewBounds', [margin, 0, canvas_width-2*margin, height])
        if (not isinstance(views,list) or not 2<=len(views)<=4 or
                not all(isinstance(v,dict) and isinstance(v.get('label'),str) and
                        1<=len(v['label'].strip())<=52 for v in views)):
            raise ValueError('Supply two to four views with short labels.')
        if (not isinstance(bounds,list) or len(bounds)!=4 or
                not all(type(v) in (int,float) and math.isfinite(v) for v in bounds)):
            raise ValueError('Supply finite left, top, width and height for viewBounds.')
        x,y,w,h = bounds
        if x<0 or y<0 or w<=0 or h<=0 or x+w>canvas_width or y+h>height:
            raise ValueError('Give the matched views enough space inside the panel.')
        # Per-view values nested under "view" read the same as values placed beside the label.
        views = [dict(v['view'], **{k: value for k, value in v.items() if k != 'view'})
                 if isinstance(v.get('view'), dict) else v for v in views]
        encoded = json.dumps(views,ensure_ascii=True,allow_nan=False,separators=(',',':'))
        source = ('fig.compare('+json.dumps(bounds)+',JSON.parse('+json.dumps(encoded)+'),'
                  '(view,w,h)=>{\n'+source+'\n});')
    elif 'viewBounds' in panel:
        raise ValueError('Supply views when setting viewBounds.')
    if 'data' in panel:
        encoded=json.dumps(panel['data'],ensure_ascii=True,allow_nan=False,separators=(',',':'))
        source='const data=JSON.parse('+json.dumps(encoded)+');\n'+source
    source = f'((w,h,colors)=>{{fig.use(colors);(()=>{{\n{source}\n}})()}})({canvas_width},{height},{encoded_palette});'
    try:
        proc=subprocess.run([sys.executable,'-I',str(Path(__file__).resolve())],input=source,
                            capture_output=True,text=True,timeout=4)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Vector calculation timed out.') from exc
    if proc.returncode:
        raise ValueError('Vector calculation failed: '+proc.stderr.strip()[:400])
    fit_labels = panel.get('fitLabels', True)
    if type(fit_labels) is not bool:
        raise ValueError('Use true or false for fitLabels.')
    marks = json.loads(proc.stdout)
    # The page already shows the headline above the panel. A copy drawn in the body is dropped.
    headline = same_words(panel.get('headline'))
    if headline:
        marks = [mark for mark in marks if not (mark[0] in ('text','textBox') and same_words(mark[2]) == headline)]
        if not marks:
            raise ValueError('Draw the evidence in the panel. The headline is shown above it.')
    marks = readable_text(marks, json.loads(encoded_palette).get('black', {}).get('ink', '#263445'))
    if fit_labels and 'views' in panel:
        from vector_labels import grow_matched_views
        marks, height = grow_matched_views(marks, height)
    from vector_labels import protect_vector_labels
    marks = protect_vector_labels(marks, canvas_width, height)
    if not fit_labels and any(mark[0]=='viewport' for mark in marks):
        from vector_labels import fit_viewport_text
        marks = fit_viewport_text(marks,canvas_width,height,nudge_only=True)
    return finish_svg(marks_svg(marks, height, canvas_width=canvas_width, fit_labels=fit_labels),
                      canvas_width, height, trim=trim)


def raster_grid(parent, attrs, index):
    """One continuous image keeps adjacent cells free of SVG antialiasing seams."""
    from matplotlib import colormaps
    import numpy as np
    from PIL import Image

    required = {'bounds','grid','scale','range','palette'}
    if not isinstance(attrs,dict) or not required<=attrs.keys() or attrs.keys()-required-{'clip'}:
        raise ValueError('Invalid raster grid.')
    bounds = attrs['bounds']
    clip = attrs.get('clip')
    for region in (bounds,) if clip is None else (bounds,clip):
        if (not isinstance(region,list) or len(region)!=4 or
                not all(type(n) in (int,float) and math.isfinite(n) for n in region) or min(region[2:])<=0):
            raise ValueError('Raster bounds must be finite and have positive area.')
    grid = np.asarray(attrs['grid'],dtype=float)
    if grid.ndim!=2 or not 0<grid.size<=16000 or not np.isfinite(grid).all():
        raise ValueError('Use a rectangular heatmap with 1–16000 finite values.')
    if attrs['palette'] not in ('magma','viridis','cividis','inferno','plasma'):
        raise ValueError('Choose a supported heatmap palette.')
    low,high = attrs['range']
    scale = attrs['scale']
    if not all(type(n) in (int,float) and math.isfinite(n) for n in (low,high,scale)) or high<=low or scale<=0:
        raise ValueError('Use increasing color limits and a positive divisor.')
    colors = colormaps[attrs['palette']](np.clip((grid[::-1]/scale-low)/(high-low),0,1),bytes=True)
    buffer = BytesIO()
    Image.fromarray(colors).save(buffer,format='PNG')
    geometry = ('x','y','width','height')
    image = dict(zip(geometry,map(str,bounds)), preserveAspectRatio='none',
                 href='data:image/png;base64,'+base64.b64encode(buffer.getvalue()).decode())
    image['image-rendering']='pixelated'
    if clip is not None:
        ident=f'autofig-raster-{index}'
        region=SubElement(parent,'clipPath',id=ident)
        SubElement(region,'rect',dict(zip(geometry,map(str,clip))))
        image['clip-path']=f'url(#{ident})'
    SubElement(parent,'image',image)


SVG_NS = 'http://www.w3.org/2000/svg'
NUMBER = re.compile(r'-?\d*\.?\d+(?:e-?\d+)?')


def _leaves(node, dx=0.0, dy=0.0, clip=None):
    """Yield each drawn element with the offset of its view and the rectangle that view shows."""
    if clip is None:
        clip = (0.0, 0.0, float(node.get('width', 1000)), float(node.get('height', 1000)))
    for child in node:
        tag = child.tag.split('}')[-1]
        if tag == 'svg':
            x, y = dx + float(child.get('x', 0)), dy + float(child.get('y', 0))
            yield from _leaves(child, x, y, (x, y, x + float(child.get('width', 0)), y + float(child.get('height', 0))))
        elif tag == 'g' and child.get('role') != 'img':
            yield from _leaves(child, dx, dy, clip)
        elif tag != 'defs':
            yield tag, child, dx, dy, clip


def _crosses(a, b, box):
    """Does the segment from a to b pass through the box?"""
    t0, t1, dx, dy = 0.0, 1.0, b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]), (-dy, a[1] - box[1]), (dy, box[3] - a[1])):
        if p == 0:
            if q < 0:
                return False
            continue
        t = q / p
        t0, t1 = (max(t0, t), t1) if p < 0 else (t0, min(t1, t))
        if t0 > t1:
            return False
    return True


def _path_points(d):
    """The corner points of each subpath of an SVG path, with curves sampled. Arcs are not measured."""
    tokens = re.findall(r'[A-Za-z]|-?\d*\.?\d+(?:e-?\d+)?', d)
    paths, points, i, command, at, begin = [], [], 0, '', (0.0, 0.0), (0.0, 0.0)
    take = lambda n: [float(v) for v in tokens[i:i + n]]
    while i < len(tokens):
        if tokens[i].isalpha():
            command, i = tokens[i], i + 1
            if command in 'Zz':
                if points:
                    paths.append(points + [begin])
                points, at = [], begin
            continue
        low, rel = command.lower(), command.islower()
        size = {'m': 2, 'l': 2, 'h': 1, 'v': 1, 'c': 6, 's': 4, 'q': 4, 't': 2}.get(low)
        if not size:
            raise ValueError('Unmeasured path command.')
        values, i = take(size), i + size
        if len(values) < size:
            raise ValueError('Short path.')
        if low == 'h':
            values = [values[0], 0.0 if rel else at[1]]
        elif low == 'v':
            values = [0.0 if rel else at[0], values[0]]
        pairs = [(x + at[0], y + at[1]) if rel else (x, y) for x, y in zip(values[::2], values[1::2])]
        if low == 'm':
            if points:
                paths.append(points)
            points, begin, command = [pairs[0]], pairs[0], 'l' if rel else 'L'
        elif low in 'lhvt':
            points.append(pairs[-1])
        else:  # A curve: sample its control polygon as a Bezier.
            control = [at] + pairs
            for step in range(1, 9):
                u, line = step / 8, control
                while len(line) > 1:
                    line = [((1 - u) * a[0] + u * b[0], (1 - u) * a[1] + u * b[1]) for a, b in zip(line, line[1:])]
                points.append(line[0])
        at = pairs[-1]
    if points:
        paths.append(points)
    return paths


def _faint(node):
    """A stroke the reader hardly sees through a label: a light color, or a mostly transparent one such as a contour line."""
    try:
        seen = float(node.get('opacity', 1)) * float(node.get('stroke-opacity', 1))
    except ValueError:
        seen = 1
    return seen < .6 or _pale(node.get('stroke'))


def _pale(color):
    """A grid-line color: every channel light. The browser's stroke check uses the same threshold."""
    color = (color or '').strip().lower()
    if re.fullmatch(r'#[0-9a-f]{3}', color):
        color = '#' + ''.join(c * 2 for c in color[1:])
    if re.fullmatch(r'#[0-9a-f]{6}', color):
        return all(int(color[i:i + 2], 16) > 168 for i in (1, 3, 5))
    channels = re.fullmatch(r'rgba?\(([^)]*)\)', color)
    return bool(channels) and all(float(v) > 168 for v in NUMBER.findall(channels.group(1))[:3])


def finish_svg(svg, width, height, *, trim):
    """Keep text readable where a stroke runs through it, and close the empty band under the headline.

    A free label or typeset formula that a dark line or curve crosses moves to the nearest clear
    spot. A label that cannot move gets an outline in the color behind it. With trim, the view
    starts just above the first mark, so the gap between the headline and the figure is the same
    for every drawing. Shapes the renderer cannot measure leave the view as drawn.
    """
    from vector_labels import labels_collide, labels_run_together, text_box
    ElementTree.register_namespace('', SVG_NS)
    root = ElementTree.fromstring(svg)
    number = lambda node, key: float(node.get(key, 0))
    texts, segments, fills, frames, cards, tops, measured = [], [], [], [], [], [], True
    stroked = lambda node: node.get('stroke', 'none') != 'none'
    # The order in which marks are painted. A stroke under an opaque shape is not seen on that shape:
    # an edge drawn to the centre of a tree node does not run through the number in the node.
    painted, covers, shown, index = [], [], {}, -1
    opaque = lambda node: (node.get('fill', '#000000') not in ('none', 'transparent') and 'rgba' not in node.get('fill', '')
                           and float(node.get('fill-opacity', 1)) > .99 and float(node.get('opacity', 1)) > .99)
    for index, (tag, node, dx, dy, clip) in enumerate(_leaves(root)):
        shown[id(node)] = index
        painted.extend([index - 1] * (len(segments) - len(painted)))   # The strokes of the mark before this one.
        try:
            if tag == 'text':
                label = ''.join(node.itertext())
                box = text_box(node.attrib, label) if label.strip() else None
                if box:
                    box = (box[0] + 3 + dx, box[1] + 2 + dy, box[2] - 3 + dx, box[3] - 2 + dy)
                    texts.append([node, box, clip, None, (dx, dy)])
                    tops.append(box[1])
            elif tag == 'line':
                a = (number(node, 'x1') + dx, number(node, 'y1') + dy)
                b = (number(node, 'x2') + dx, number(node, 'y2') + dy)
                segments.append((a, b, _faint(node)))
                tops.append(min(a[1], b[1]))
            elif tag in ('polyline', 'polygon'):
                values = [float(v) for v in NUMBER.findall(node.get('points', ''))]
                points = [(x + dx, y + dy) for x, y in zip(values[::2], values[1::2])]
                if points:
                    tops.append(min(y for _, y in points))
                if stroked(node):
                    ends = points[1:] + points[:1] if tag == 'polygon' else points[1:]
                    segments.extend((a, b, _faint(node)) for a, b in zip(points, ends))
            elif tag == 'rect':
                x, y, w, h = (number(node, key) for key in ('x', 'y', 'width', 'height'))
                tops.append(y + dy)
                fills.append((x + dx, y + dy, x + dx + w, y + dy + h, node.get('fill', '#000000')))
                if opaque(node):
                    covers.append((fills[-1][:4], index))
                frames.append(fills[-1][:4])
                if stroked(node) and w >= 120 and h >= 60:   # A bordered card or chart frame.
                    cards.append(fills[-1][:4])
            elif tag in ('circle', 'ellipse'):
                cx, cy = number(node, 'cx') + dx, number(node, 'cy') + dy
                rx = float(node.get('r', node.get('rx', 0)))
                ry = float(node.get('r', node.get('ry', 0)))
                tops.append(cy - ry)
                fills.append((cx - rx, cy - ry, cx + rx, cy + ry, node.get('fill', '#000000')))
                if opaque(node):
                    covers.append((fills[-1][:4], index))
                if stroked(node) and min(rx, ry) >= 12:   # A drawn ring is a stroke; a dot is a marker.
                    ring = [(cx + rx * math.cos(i * math.pi / 16), cy + ry * math.sin(i * math.pi / 16)) for i in range(33)]
                    segments.extend((a, b, _faint(node)) for a, b in zip(ring, ring[1:]))
            elif tag == 'g':  # A typeset math label: its baseline is known, its height is not.
                shift = re.search(r'translate\(\s*(\S+?)[ ,]+(\S+?)\s*\)', node[0].get('transform', '')) if len(node) else None
                tops.append(float(shift.group(2)) + dy - 26 if shift else 0)
                values = [float(v) for v in NUMBER.findall(node[0].get('d', ''))] if shift else []
                if len(values) > 1:  # The glyph outline is drawn upward from the baseline.
                    x, y = float(shift.group(1)), float(shift.group(2))
                    box = (x + dx + min(values[::2]), y + dy - max(values[1::2]),
                           x + dx + max(values[::2]), y + dy - min(values[1::2]))
                    texts.append([node, box, clip, (x, y), (dx, dy)])
            else:
                if tag == 'path' and stroked(node) and not node.get('transform'):
                    pale = _faint(node)
                    for points in _path_points(node.get('d', '')):
                        segments.extend(((a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy), pale) for a, b in zip(points, points[1:]))
                measured = False
        except (TypeError, ValueError, IndexError):
            measured = False
    overlap = lambda p, q: p[0] < q[2] and q[0] < p[2] and p[1] < q[3] and q[1] < p[3]
    painted.extend([index] * (len(segments) - len(painted)))
    fills = [f for f in fills if f[4] not in ('none', 'transparent')]
    # Two labels drawn over each other: their boxes share more than a sliver, and they are not copies.
    def over(a, b):
        p, q = a[1], b[1]
        return (labels_collide(p, q, (a[3] is not None) + (b[3] is not None))
                and max(abs(p[0] - q[0]), abs(p[1] - q[1]), abs(p[2] - q[2]), abs(p[3] - q[3])) > 3)
    area = lambda item: (item[1][2] - item[1][0]) * (item[1][3] - item[1][1])
    # A sentence that starts in a card and runs past its right edge is fitted inside it: first a
    # smaller size, no smaller than the reading size, then letters set slightly closer. A sentence
    # too long for that gets a second line, where the card has free room for one.
    parents = {child: parent for parent in root.iter() for child in parent}
    for item in list(texts):
        node, box, clip, formula = item[:4]
        if formula is not None or node.get('font-family') or node.get('text-anchor', 'start') != 'start' or len(node) or node.get('transform'):
            continue
        left, right, h = box[0], box[2], box[3] - box[1]
        near = [f for f in frames if f[0] <= left and f[1] <= box[1] and box[3] <= f[3] and left < f[2] - 2 < right
                and f[3] - f[1] > 3.5 * h]
        homes = [f for f in near if right - f[2] < .12 * (right - left)]
        size = float(node.get('font-size', 16))
        if homes:
            factor = (max(f[2] for f in homes) - 6 - left) / (right - left)
            fitted = max(min(size, READING_SIZE), size * factor)
            if factor * size / fitted >= .94:
                node.set('font-size', str(round(fitted, 2)))
                if factor * size / fitted < .999:
                    node.attrib.update({'textLength': str(round((right - left) * factor, 2)), 'lengthAdjust': 'spacingAndGlyphs'})
                item[1] = (box[0], box[1], left + (right - left) * factor, box[3])
                continue
        words = ''.join(node.itertext()).split()
        held = [c for c in cards if c in near and c[2] - left >= .5 * (right - left)]
        if not held or len(words) < 2 or node.get('textLength'):
            continue
        card = min(held, key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
        room = card[2] - 6 - left
        def span(text, at):
            measured = text_box(dict(node.attrib, **{'font-size': str(at)}), text)
            return measured[2] - measured[0] - 6
        for at in dict.fromkeys((size, max(min(size, READING_SIZE), size * .9))):
            first = next((i for i in range(len(words) - 1, 0, -1) if span(' '.join(words[:i]), at) <= room), 0)
            if first and span(' '.join(words[first:]), at) <= room:
                break
        else:
            continue
        lines = (' '.join(words[:first]), ' '.join(words[first:]))
        pitch, tall = 1.2 * at, h * at / size
        middle = (box[1] + box[3]) / 2
        under = [f for f in fills if overlap(box, f)]
        for up, down in ((-pitch / 2, pitch / 2), (0, pitch), (-pitch, 0)):
            boxes = [(left, middle + shift - tall / 2, left + span(line, at), middle + shift + tall / 2) for line, shift in zip(lines, (up, down))]
            block = (left, boxes[0][1], max(boxes[0][2], boxes[1][2]), boxes[1][3])
            inner = (block[0] + 2, block[1] + 2, block[2] - 2, block[3] - 2)
            if (card[1] <= block[1] and block[3] <= card[3]
                    and not any(overlap(block, other[1]) for other in texts if other is not item)
                    and not any(_crosses(p, q, block) for p, q, pale in segments if not pale)
                    and not any(overlap(inner, f) and f not in under and not (f[0] <= block[0] and f[1] <= block[1] and block[2] <= f[2] and block[3] <= f[3])
                                for f in fills)):
                break
        else:
            continue
        second = copy.deepcopy(node)
        for line, shift, element in zip(lines, (up, down), (node, second)):
            element.text = line
            element.set('font-size', str(round(at, 2)))
            element.set('y', str(round(float(node.get('y', 0)) + shift, 2)) if element is second else element.get('y'))
        second.tail = node.tail
        home = parents[node]
        home.insert(list(home).index(node) + 1, second)
        node.set('y', str(round(float(node.get('y', 0)) + up, 2)))
        item[1] = boxes[0]
        texts.append([second, boxes[1], clip, None, item[4]])
        tops.append(boxes[0][1])
    for item in sorted(texts, key=area):   # Of two labels that collide, the smaller one moves.
        node, box, clip, formula = item[:4]
        ink = node if formula is None else node[0]   # The element that carries the glyphs.
        # A stroke crosses the label unless an opaque shape that holds the label was painted between the two.
        last = shown.get(id(node), -1)
        hidden = lambda at: any(at < k < last and f[0] - 2 <= box[0] and box[2] <= f[2] + 2 and f[1] - 2 <= box[1] and box[3] <= f[3] + 2
                                for f, k in covers)
        crossing = [seg for at, seg in zip(painted, segments) if _crosses(seg[0], seg[1], box) and not hidden(at)]
        # A number is a tick or a data value: it keeps its place when another label lands on it.
        words = node.get('aria-label') if formula else ''.join(node.itertext())
        clash = [] if re.fullmatch(r'[\s$+−\-.,\d%π/]*', words or '') else [other[1] for other in texts if other is not item and over(item, other)]
        if ink.get('stroke') or not (crossing or clash):
            continue
        w, h = box[2] - box[0], box[3] - box[1]
        # The shapes that hold the whole label, smallest last. A dot under a label does not hold it.
        holds = lambda f, b: f[0] - 2 <= b[0] and b[2] <= f[2] + 2 and f[1] - 2 <= b[1] and b[3] <= f[3] + 2
        homes = sorted((f for f in fills if holds(f, box)), key=lambda f: -(f[2] - f[0]) * (f[3] - f[1]))
        home = homes[-1] if homes else None
        behind = [f[4] for f in homes]
        # A label in a box or node belongs there and stays. A label in a wide region moves inside it.
        roomy = home is None or (home[3] - home[1] > 3.5 * h and home[2] - home[0] > 1.5 * w)
        # A free label moves off a dark line to the nearest clear spot. One line of a fitted block,
        # or a label that only a pale grid line crosses, stays where it is.
        # A turned label keeps its place: it is measured, and other labels move away from it.
        if roomy and not node.get('font-family') and not node.get('transform') and (clash or not all(pale for a, b, pale in crossing)):
            if home:
                clip = (max(clip[0], home[0]), max(clip[1], home[1]), min(clip[2], home[2]), min(clip[3], home[3]))
            reach = 3.2 * h
            near = [(a, b, pale) for a, b, pale in segments if min(a[0], b[0]) < box[2] + reach and max(a[0], b[0]) > box[0] - reach
                    and min(a[1], b[1]) < box[3] + reach and max(a[1], b[1]) > box[1] - reach]
            others = [other[1] for other in texts if other is not item]
            # A move stays within two label heights up or down and three sideways, so the label
            # still reads as belonging to its mark.
            steps = [(0, -.9 * h), (0, .9 * h), (0, -1.4 * h), (0, 1.4 * h), (-1.5 * h, 0), (1.5 * h, 0),
                     (1.5 * h, -.9 * h), (-1.5 * h, -.9 * h), (1.5 * h, .9 * h), (-1.5 * h, .9 * h),
                     (-3 * h, 0), (3 * h, 0), (0, -2 * h), (0, 2 * h)]
            # The shortest straight moves that clear the dark strokes now in the label.
            dark = [(a, b) for a, b, pale in crossing if not pale]
            beside = [other for other in others if overlap(box, other)]   # Labels on it, or stacked close to it.
            xs = [x for a, b in dark for x in (a[0], b[0])] + [x for other in beside for x in (other[0], other[2])]
            ys = [y for a, b in dark for y in (a[1], b[1])] + [y for other in beside for y in (other[1], other[3])]
            steps = [(0, min(ys) - box[3] - 4), (0, max(ys) - box[1] + 4), (max(xs) - box[0] + 5, 0), (min(xs) - box[2] - 5, 0)] + steps
            steps = sorted((s for s in steps if abs(s[0]) <= 3 * h + 1 and abs(s[1]) <= 2 * h + 1),
                           key=lambda s: s[0] * s[0] + s[1] * s[1])
            # A move must not put the label on a dark stroke or on the edge of a shape. A stroke or
            # shape that only touches the label's edge, or a shape already partly under it, does not block the move.
            under = [f for f in fills if overlap(box, f) and not holds(f, box)]
            for mx, my in steps:
                moved = (box[0] + mx, box[1] + my, box[2] + mx, box[3] + my)
                inner = (moved[0] + 2, moved[1] + 2, moved[2] - 2, moved[3] - 2)
                if (moved[0] < clip[0] + 2 or moved[1] < clip[1] + 2 or moved[2] > clip[2] - 2 or moved[3] > clip[3] - 2
                        or any(_crosses(a, b, (moved[0] + 1, moved[1] + 1, moved[2] - 1, moved[3] - 1)) for a, b, pale in near if not pale)
                        or any(overlap((moved[0] - 2, moved[1] - 2, moved[2] + 2, moved[3] + 2), other) for other in others)
                        or any(overlap(inner, f) and not holds(f, moved) and f not in under for f in fills)):
                    continue
                if formula is None:
                    node.set('x', str(round(float(node.get('x', 0)) + mx, 2)))
                    node.set('y', str(round(float(node.get('y', 0)) + my, 2)))
                else:
                    ink.set('transform', f'translate({round(formula[0] + mx, 2)} {round(formula[1] + my, 2)}) scale(1 -1)')
                item[1] = moved
                break
            if item[1] is not box:
                continue
        if not crossing:
            continue   # An outline does not help one label that sits on another.
        ink.attrib.update({'stroke': behind[-1] if behind else '#ffffff', 'stroke-width': '4',
                           'stroke-linejoin': 'round', 'paint-order': 'stroke'})
        if all(pale for a, b, pale in crossing):
            ink.set('data-crossing', 'pale')   # Only a grid line: the outline is enough, and the check does not report it.
    # A label that lies mostly in a bordered card and crosses its border is brought back inside. It
    # moves when the spot is free. A formula with no free spot is drawn smaller, not below 75%.
    def shift(item, mx, my):
        node, box, formula = item[0], item[1], item[3]
        ink = node if formula is None else node[0]
        if formula is None:
            node.set('x', str(round(float(node.get('x', 0)) + mx, 2)))
            node.set('y', str(round(float(node.get('y', 0)) + my, 2)))
        else:
            place = re.search(r'translate\(\s*(\S+?)[ ,]+(\S+?)\s*\)', ink.get('transform', ''))
            if not place or 'scale(1 -1)' not in ink.get('transform', ''):
                return False
            ink.set('transform', f'translate({round(float(place.group(1)) + mx, 2)} {round(float(place.group(2)) + my, 2)}) scale(1 -1)')
        item[1] = (box[0] + mx, box[1] + my, box[2] + mx, box[3] + my)
        return True
    free = lambda item, moved: (not any(overlap(moved, other[1]) for other in texts if other is not item)
                                and not any(_crosses(a, b, moved) for a, b, pale in segments if not pale))
    inside = lambda box, c: c[0] <= box[0] and c[1] <= box[1] and box[2] <= c[2] and box[3] <= c[3]
    # Digits and separators set side by side, as in 00|01, are one written value.
    wordless = lambda item: not any(ch.isalpha() for ch in (item[0].get('aria-label') if item[3] else ''.join(item[0].itertext())) or '')
    # Two labels on one line with no space between them read as one. One of them steps aside.
    row = sorted((item for item in texts if not item[0].get('font-family') and not item[0].get('transform')), key=lambda item: item[1][0])
    for i, a in enumerate(row):
        for b in row[i + 1:]:
            if not labels_run_together(a[1], b[1]) or (wordless(a) and wordless(b)):
                continue
            first, second = (a, b) if a[1][0] <= b[1][0] else (b, a)
            need = min(6, .3 * min(a[1][3] - a[1][1], b[1][3] - b[1][1])) - (second[1][0] - first[1][2]) + 1
            for item, step in ((second, need), (first, -need)):
                box = item[1]
                moved = (box[0] + step, box[1], box[2] + step, box[3])
                if (moved[0] >= item[2][0] + 2 and moved[2] <= item[2][2] - 2 and free(item, moved)
                        and all(inside(moved, c) for c in cards if inside(box, c)) and shift(item, step, 0)):
                    break
    for item in texts:
        node, box, clip, formula, (ox, oy) = item
        if node.get('transform'):
            continue
        w, h = box[2] - box[0], box[3] - box[1]
        for c in cards:
            shared = (min(box[2], c[2]) - max(box[0], c[0])) * (min(box[3], c[3]) - max(box[1], c[1]))
            if (min(box[2], c[2]) <= max(box[0], c[0]) or shared < .5 * w * h or (c[2] - c[0]) * (c[3] - c[1]) < 6 * w * h
                    or not (box[0] < c[0] - 1 or box[1] < c[1] - 1 or box[2] > c[2] + 1 or box[3] > c[3] + 1)):
                continue
            left, top, right, bottom = c[0] + 4 - box[0], c[1] + 4 - box[1], box[2] - c[2] + 4, box[3] - c[3] + 4
            mx, my = max(left, 0) - max(right, 0), max(top, 0) - max(bottom, 0)
            moved = (box[0] + mx, box[1] + my, box[2] + mx, box[3] + my)
            ink = node if formula is None else node[0]
            place = re.search(r'translate\(\s*(\S+?)[ ,]+(\S+?)\s*\)', ink.get('transform', '')) if formula is not None else None
            if w <= c[2] - c[0] - 8 and h <= c[3] - c[1] - 8 and free(item, moved):
                shift(item, mx, my)
            elif place and 'scale(1 -1)' in ink.get('transform', ''):
                scale = min(1, (w - max(left, 0) - max(right, 0)) / w, (h - max(top, 0) - max(bottom, 0)) / h)
                if scale < .75 or (left > 0 and right > 0) or (top > 0 and bottom > 0):
                    break   # Too large for the card. The audit reports it.
                ax, ay = (box[2] if left > 0 else box[0]), (box[3] if top > 0 else box[1])   # The corner that stays.
                x, y = float(place.group(1)), float(place.group(2))
                ink.set('transform', f'translate({round((ax - ox) * (1 - scale) + scale * x, 2)} {round((ay - oy) * (1 - scale) + scale * y, 2)}) '
                                     f'scale({round(scale, 3)} {round(-scale, 3)})')
                item[1] = (ax + scale * (box[0] - ax), ay + scale * (box[1] - ay), ax + scale * (box[2] - ax), ay + scale * (box[3] - ay))
            break
    start = int(min(tops) - 10) if trim and measured and tops else 0
    if start >= 8:
        height -= start
        root.set('viewBox', f'0 {start} {width} {height}')
        root.set('height', str(height))
    return ElementTree.tostring(root, encoding='unicode'), height


def marks_svg(marks, canvas_height, *, canvas_width=1000, fit_labels=False):
    from math_labels import prepare_label, svg_math
    if not isinstance(marks,list) or not 1<=len(marks)<=16000:
        raise ValueError('Draw 1–16000 static vector marks.')
    if any(mark[0]=='textBox' for mark in marks):
        from vector_labels import expand_text_boxes
        marks=expand_text_boxes(marks,canvas_width,canvas_height,fit_labels=fit_labels)
    if fit_labels:
        from vector_labels import fit_viewport_text, prioritize_tick_labels
        marks=prioritize_tick_labels(marks,canvas_width,canvas_height)
        marks=fit_viewport_text(marks,canvas_width,canvas_height)
    if any(mark[0]=='callout' for mark in marks):
        from vector_labels import expand_callouts
        marks = expand_callouts(marks,canvas_width,canvas_height)
    if fit_labels:
        from vector_labels import split_guides_at_labels
        marks = split_guides_at_labels(marks,canvas_width,canvas_height)
    root=Element('svg',{'xmlns':'http://www.w3.org/2000/svg','viewBox':f'0 0 {canvas_width} {canvas_height}',
                        'width':str(canvas_width),'height':str(canvas_height),'font-family':'Arial, sans-serif'})
    arrow_ids={}
    definitions=None
    parent = root
    for index,(tag,attrs,value) in enumerate(marks):
        if tag == 'g' and attrs == {} and value == '':
            continue
        if tag == 'viewport':
            if (parent is not root or not isinstance(attrs, dict) or set(attrs) != {'x', 'y', 'width', 'height'}
                    or not all(type(v) in (int, float) and math.isfinite(v) for v in attrs.values())
                    or min(attrs['width'], attrs['height']) <= 0):
                raise ValueError('Invalid snapshot bounds.')
            parent = SubElement(root, 'svg', {**{k:str(v) for k,v in attrs.items()}, 'overflow':'hidden'})
            continue
        if tag == 'endViewport':
            if parent is root:
                raise ValueError('Unmatched snapshot boundary.')
            parent = root
            continue
        if tag == 'rasterGrid':
            raster_grid(parent,attrs,index)
            continue
        if tag == 'dataPolyline':
            tag = 'polyline'
        if tag not in TAGS or not isinstance(attrs,dict) or attrs.keys()-(TEXT_ATTRS if tag=='text' else ATTRS):
            raise ValueError(f'Unsupported vector element or attribute on {tag}.')
        if tag=='line':
            attrs=dict(attrs)
            for start,coord in [('x','x1'),('y','y1')]:
                if start in attrs:
                    attrs.setdefault(coord,attrs.pop(start))
        clean={}
        for k,v in attrs.items():
            if v is None:
                # JavaScript null means "no value". A missing fill would paint black.
                if k not in ('fill','stroke'):
                    continue
                v='none'
            if type(v) not in (str,int,float):
                raise ValueError('SVG attributes must be strings or numbers.')
            v=str(v)
            if k in ('fill','stroke') and not re.fullmatch(r'#[a-fA-F0-9]{3,8}|[a-zA-Z]+|rgba?\([0-9.,% ]+\)',v):
                raise ValueError('Use a literal SVG color.')
            if k=='letter-spacing' and not re.fullmatch(r'-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)',v):
                raise ValueError('Use numeric letter spacing in SVG units.')
            if k=='font-family' and not re.fullmatch(r'[a-zA-Z0-9 ,_-]{1,100}',v):
                raise ValueError('Use literal font family names.')
            if k=='paint-order' and v!='normal':
                parts=v.split()
                if not parts or len(parts)!=len(set(parts)) or set(parts)-{'fill','stroke','markers'}:
                    raise ValueError('Paint order uses fill, stroke and markers.')
            if k=='shape-rendering' and v not in ('auto','optimizeSpeed','crispEdges','geometricPrecision'):
                raise ValueError('Use a supported SVG shape-rendering mode.')
            clean[k]=v
        if 'marker-end' in clean:
            if tag not in ('line','path','polyline') or not re.fullmatch(r'url\(#[A-Za-z][\w-]{0,64}\)',clean['marker-end']):
                raise ValueError('Use a local arrow marker on a line or path.')
            color=clean.get('stroke','black')
            if color not in arrow_ids:
                if definitions is None:
                    definitions=SubElement(root,'defs')
                ident='autofig-arrow-'+str(len(arrow_ids))
                arrow_ids[color]=ident
                marker=SubElement(definitions,'marker',dict(id=ident,viewBox='0 0 10 10',refX='10',refY='5',
                                                            markerWidth='3',markerHeight='3',orient='auto'))
                SubElement(marker,'path',dict(d='M0 0 L10 5 L0 10 Z',fill=color))
            clean['marker-end']='url(#'+arrow_ids[color]+')'
        if not isinstance(value,str):
            raise ValueError('Vector text must be a string.')
        if tag != 'text':
            SubElement(parent, tag, clean)
            continue
        label, needs_math = prepare_label(value)
        if not needs_math:
            _set_label(SubElement(parent, tag, clean), label)
            continue
        size = float(clean.pop('font-size', 16))
        weight = clean.pop('font-weight', 'normal')
        if weight.isdigit():
            weight = int(weight)
        outline, width, height, depth = svg_math(label, size, weight)
        anchor = clean.pop('text-anchor', 'start')
        x = float(clean.pop('x', 0)) - {'middle': .5, 'end': 1}.get(anchor, 0) * width
        y = float(clean.pop('y', 0))
        baseline = clean.pop('dominant-baseline', 'alphabetic')
        if baseline in ('middle', 'central'):
            y += height / 2 - depth
        elif baseline in ('hanging', 'text-before-edge'):
            y += height - depth
        elif baseline == 'text-after-edge':
            y -= depth
        outer = SubElement(parent, 'g', {**clean, 'role': 'img', 'aria-label': label})
        SubElement(outer, 'path', {'d': outline, 'transform': f'translate({x} {y}) scale(1 -1)'})
    if parent is not root:
        raise ValueError('Unclosed snapshot boundary.')
    return tostring(root,encoding='unicode')


if __name__=='__main__':
    import quickjs
    ctx=quickjs.Context()
    ctx.set_time_limit(1.5)
    ctx.set_memory_limit(32*1024*1024)
    ctx.set_max_stack_size(256*1024)
    try:
        ctx.eval(PRELUDE)
        ctx.eval(Path(__file__).with_name('vector_tools.js').read_text())
        source = repair_math_escapes(sys.stdin.read())
        ctx.eval('(()=>{'+source+'\n})()')
        output=ctx.eval('JSON.stringify(marks)')
        if not isinstance(output,str) or len(output)>1500000:
            raise ValueError('Vector output too large.')
        output=restore_math_labels(ctx,source,output)
        print(output)
    except Exception as exc:
        sys.exit(str(exc))
