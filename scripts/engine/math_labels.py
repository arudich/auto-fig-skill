"""Handle mathematical notation at the boundary where a label becomes visible."""
import re
from functools import lru_cache
import threading

from matplotlib.font_manager import FontProperties
from matplotlib.mathtext import get_unicode_index
from matplotlib.path import Path
from matplotlib.textpath import TextPath, TextToPath
from matplotlib.transforms import Affine2D

# Paths and ordinary identifiers can contain backslashes and underscores too.
RAW_COMMAND = re.compile(r'\\([A-Za-z]+)\b')
WINDOWS_PATH = re.compile(r'(?:[A-Za-z]:\\|\\\\)[^\s]+')
BRACED_SCRIPT = re.compile(r'[_^]\{')
DELIMITERS = re.compile(r'\\\((.*?)\\\)|\\\[(.*?)\\\]|\$\$(.*?)\$\$', re.S)
DOLLAR = re.compile(r'(?<!\\)\$')
MONEY = re.compile(r'\d[\d,]*(?:\.\d+)?(?:\b|$)')
UNBRACED_FONT = re.compile(r'\\(mathbf|mathrm|mathit|mathsf|mathtt|mathcal|mathbb|mathfrak|boldsymbol)(?![A-Za-z])\s*([A-Za-z0-9]|\\[A-Za-z]+)')
# TeX takes one token after \sqrt, as in \sqrt2 or \sqrt\pi. Matplotlib needs the braces.
UNBRACED_ROOT = re.compile(r'\\sqrt\s*(\\[A-Za-z]+|[0-9A-Za-z])')
BOLD_ALIAS = re.compile(r'\\bm(?![A-Za-z])')
FRACTION_ALIAS = re.compile(r'\\[td]frac(?![A-Za-z])')
# TeX takes one token for each part of a fraction, as in \frac12, \frac b2 or \frac\pi2.
COMPACT_FRACTION = re.compile(r'\\frac\s*([0-9A-Za-z]|\\[A-Za-z]+)\s*([0-9A-Za-z]|\\[A-Za-z]+)')
HALF_BRACED_FRACTION = re.compile(r'\\frac\s*([0-9A-Za-z]|\\[A-Za-z]+)\s*(?=\{)')
RELATION_ALIAS = re.compile(r'\\(le|ge|ne)(?![A-Za-z])')
MODULO_ALIAS = re.compile(r'\\bmod(?![A-Za-z])|\\pmod\{([^{}]+)\}')
# The typesetter sets every formula in one style, so a request for a style has nothing to change.
STYLE_COMMAND = re.compile(r'\\(?:display|text|script|scriptscript)style(?![A-Za-z])\s*')
RELATION_NAMES = {'le': 'leq', 'ge': 'geq', 'ne': 'neq'}
ERROR = 'Use balanced $...$ for a body equation, or write the label in Unicode.'
MATRIX = re.compile(r'\\begin\{(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix)\}(.*?)\\end\{\1\}',re.S)
MATRIX_BRACKETS = {'pmatrix':'()', 'bmatrix':'[]', 'Bmatrix':'{}', 'vmatrix':'||', 'Vmatrix':'‖‖'}
BRACE = re.compile(r'\\(underbrace|overbrace)(?![A-Za-z])')
TEXT_LOCK = threading.RLock()


# The math face has no raised minus and few raised or lowered digits. Typeset them as scripts.
RAISED = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ', '0123456789+-=()n')
LOWERED = str.maketrans('₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎', '0123456789+-=()')
RAISED_RUN = re.compile('[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿ]+')
LOWERED_RUN = re.compile('[₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎]+')


DOUBLED_COMMAND = re.compile(r'\\\\(?=[A-Za-z])')   # Two backslashes before a command name, as in \\sin.
BARE_PERCENT = re.compile(r'(?<!\\)%')
# \bigl( and its relatives set the size of one bracket by hand. The typesetter does not know them; the bracket itself stays.
SIZED_BRACKET = re.compile(r'\\(?:big|Big|bigg|Bigg)[lrm]?(?![A-Za-z])')


def _math(fragment):
    # A drawer that escapes a backslash once too often writes \\sin. Only a row environment has a use for \\.
    if r'\begin' not in fragment:
        fragment = DOUBLED_COMMAND.sub(lambda _: '\\', fragment)
    # JavaScript reads '\%' as '%', and TeX reads a bare % as the start of a comment. In a label it is a percent sign.
    fragment = BARE_PERCENT.sub(lambda _: r'\%', fragment)
    fragment = SIZED_BRACKET.sub('', fragment)
    fragment = RAISED_RUN.sub(lambda m: '^{' + m[0].translate(RAISED) + '}', fragment)
    fragment = LOWERED_RUN.sub(lambda m: '_{' + m[0].translate(LOWERED) + '}', fragment)
    fragment = RELATION_ALIAS.sub(lambda m: '\\' + RELATION_NAMES[m[1]], fragment)
    fragment = MODULO_ALIAS.sub(lambda m: r'\;(\mathrm{mod}\;' + m[1] + ')' if m[1]
                               else r'\;\mathrm{mod}\;', fragment)
    fragment = BOLD_ALIAS.sub(lambda _: r'\boldsymbol', fragment)
    fragment = STYLE_COMMAND.sub('', fragment)
    fragment = FRACTION_ALIAS.sub(lambda _: r'\frac', fragment)
    fragment = COMPACT_FRACTION.sub(lambda m: r'\frac{' + m[1] + '}{' + m[2] + '}', fragment)
    fragment = HALF_BRACED_FRACTION.sub(lambda m: r'\frac{' + m[1] + '}', fragment)
    fragment = UNBRACED_ROOT.sub(lambda m: r'\sqrt{' + m[1] + '}', fragment)
    return UNBRACED_FONT.sub(lambda m: '\\' + m[1] + '{' + m[2] + '}', fragment)


def _plain(fragment):
    def symbol(match):
        if match.string[match.end():].startswith(("{", "_", "^")):
            raise ValueError(ERROR)
        try:
            return chr(get_unicode_index(match[1]))
        except ValueError:
            raise ValueError(f'Unrendered {match[0]} in a label. {ERROR}') from None
    if BRACED_SCRIPT.search(fragment) or any(mark in fragment for mark in (r'\(', r'\)', r'\[', r'\]')):
        raise ValueError(ERROR)
    # Shield file paths embedded in prose, leaving adjacent notation available.
    pieces = []
    start = 0
    for path in WINDOWS_PATH.finditer(fragment):
        pieces.extend((RAW_COMMAND.sub(symbol, fragment[start:path.start()]), path[0]))
        start = path.end()
    pieces.append(RAW_COMMAND.sub(symbol, fragment[start:]))
    return ''.join(pieces)


@lru_cache(maxsize=2048)
def prepare_label(value):
    """Return display text and whether Matplotlib must typeset part of it."""
    if not any(c in value for c in ('$', '\\', '^{', '_{')):
        return value, False
    value = DELIMITERS.sub(lambda m: '$' + next(part for part in m.groups() if part is not None) + '$', value)
    # A compact bare formula has an unambiguous extent. Typeset it using the
    # same parser as explicitly delimited equations, including syntax errors.
    if ('$' not in value and not re.search(r'\s', value) and not WINDOWS_PATH.search(value)
            and (BRACED_SCRIPT.search(value) or re.search(r'\\[A-Za-z]+\{', value))):
        return '$' + _math(value) + '$', True
    marks = list(DOLLAR.finditer(value))
    if marks and all(MONEY.match(value, m.end()) for m in marks):
        return _plain(value).replace(r'\$', '$'), False
    parts = []
    cursor = 0
    in_math = False
    has_math = False
    for index, mark in enumerate(marks):
        segment = value[cursor:mark.start()]
        parts.append(_math(segment) if in_math else _plain(segment))
        # A currency amount followed by prose can share a label with an equation.
        amount = MONEY.match(value, mark.end())
        if (not in_math and amount and (index + 1 == len(marks) or
                (len(marks) - index) % 2 and value[amount.end():].startswith(' '))):
            parts.append(r'\$')
        else:
            in_math = not in_math
            has_math = True
            parts.append('$')
            opened, after = len(parts) - 1, value[mark.end():mark.end() + 1]
        cursor = mark.end()
    if in_math:
        # A label's only dollar sign, with no formula after it, is a currency sign, as in "Cost ($)".
        if parts.count('$') != 1 or after.isalnum() or re.search(r'[\\^_{]', value[cursor:]):
            raise ValueError(ERROR)
        parts[opened] = r'\$'
        has_math = False
    parts.append(_plain(value[cursor:]))
    text = ''.join(parts)
    if has_math:   # The words of a typeset label use the math face too, which lacks raised and lowered characters.
        pieces = DOLLAR.split(text)
        for index in range(0, len(pieces), 2):
            pieces[index] = RAISED_RUN.sub(lambda m: '$^{' + m[0].translate(RAISED) + '}$', pieces[index])
            pieces[index] = LOWERED_RUN.sub(lambda m: '$_{' + m[0].translate(LOWERED) + '}$', pieces[index])
        text = '$'.join(pieces)
    return (text if has_math else text.replace(r'\$', '$')), has_math


def check_caption(value):
    # Titles and legends are composed independently by the browser and PNG exporter.
    text, math = prepare_label(value)
    if math or value != text:
        raise ValueError('Use Unicode for mathematical notation in the headline, title or key. '
                         'Place typeset equations inside the drawing.')


def math_clauses(text):
    """Break a long display formula at commas or a top-level implication."""
    if not (text.startswith('$') and text.endswith('$') and text.count('$')==2):
        return [text]
    body=text[1:-1]
    if any('\\'+command in body for command in ('begin', 'left', 'right')):
        return [text]
    depth, start = 0, 0
    pieces=[]
    for match in re.finditer(r'\\(?:Rightarrow|Longrightarrow|implies)\b|\\.|[{},]',body):
        token=match[0]
        if token=='{':
            depth+=1
        elif token=='}':
            depth-=1
        elif token==',' and depth==0:
            pieces.append(body[start:match.end()].strip())
            start=match.end()
        elif depth==0 and token in (r'\Rightarrow', r'\Longrightarrow', r'\implies') and match.start()>start:
            pieces.append(body[start:match.start()].strip())
            start=match.start()
    if pieces and body[start:].strip():
        pieces.append(body[start:].strip())
        return ['$'+re.sub(r'^(?:\\[;,]\s*|\\quad\s*)+', '', piece)+'$' for piece in pieces]
    return [text]


def math_shape(text,font):
    outline = TextPath((0,0),text,size=font.get_size_in_points(),prop=font,usetex=False)
    advance,height,depth = TextToPath().get_text_width_height_descent(text,font,ismath=True)
    return outline,advance,height,depth


def matrix_shape(match,font):
    size=font.get_size_in_points()
    entries=[[cell.strip() for cell in row.split('&')] for row in re.split(r'\\\\',match[2])]
    if not 1<=len(entries)<=8 or not 1<=len(entries[0])<=8 or any(len(row)!=len(entries[0]) for row in entries):
        raise ValueError('Use a rectangular math matrix with up to eight rows and columns.')
    if not any(cell for row in entries for cell in row):
        raise ValueError('A math matrix needs at least one visible entry.')
    cells=[[math_shape('$'+cell+'$',font) if cell else None for cell in row] for row in entries]
    widths=[max(max((cell[1] for cell in col if cell),default=0),size*.42) for col in zip(*cells)]
    row_extents=[(max([size*.75,*[cell[2]-cell[3] for cell in row if cell]]),
                  max([size*.12,*[cell[3] for cell in row if cell]])) for row in cells]
    gap=size*.28
    content_height=sum(above+below for above,below in row_extents)+gap*(len(entries)-1)
    top=content_height/2+size*.2
    bottom=top-content_height
    left=0
    fragments=[]
    pair=MATRIX_BRACKETS.get(match[1])
    if pair:
        bracket,advance,_,_=math_shape('$'+('\\'+pair[0] if pair[0]=='{' else pair[0])+'$',font)
        bounds=bracket.get_extents()
        fragments.append(bracket.transformed(Affine2D().translate(0,-bounds.y0)
                         .scale(1,(content_height+size*.14)/bounds.height).translate(0,bottom-size*.07)))
        left=advance+gap
    starts=[]
    x=left
    for width in widths:
        starts.append(x)
        x+=width+size*.40
    right=x-size*.40
    y=top
    for row,(above,below) in zip(cells,row_extents):
        baseline=y-above
        for cell,x,width in zip(row,starts,widths):
            if cell:
                fragments.append(cell[0].transformed(Affine2D().translate(x+(width-cell[1])/2,baseline)))
        y=baseline-below-gap
    if pair:
        bracket,advance,_,_=math_shape('$'+('\\'+pair[1] if pair[1]=='}' else pair[1])+'$',font)
        bounds=bracket.get_extents()
        fragments.append(bracket.transformed(Affine2D().translate(0,-bounds.y0)
                         .scale(1,(content_height+size*.14)/bounds.height).translate(right+gap,bottom-size*.07)))
        right+=gap+advance
    path=Path.make_compound_path(*fragments)
    extent=path.get_extents()
    return path,right,extent.height,max(0,-extent.y0)


def math_group(text, start):
    while start < len(text) and text[start].isspace():
        start += 1
    if start >= len(text) or text[start] != '{':
        raise ValueError('Supply a braced expression after an equation brace.')
    depth, cursor = 1, start + 1
    while cursor < len(text):
        char = text[cursor]
        if char == '\\':
            cursor += 2
            continue
        depth += int(char=='{') - int(char=='}')
        if not depth:
            return text[start+1:cursor], cursor+1
        cursor += 1
    raise ValueError('Close the equation brace with a matching } mark.')


def annotated_brace(body, label, font, over, depth):
    size = font.get_size_in_points()
    annotation = font.copy()
    annotation.set_size(max(10, size * .69))
    main, advance, _, _ = display_shape('$'+body+'$',font,depth+1)
    caption, span, _, _ = display_shape('$'+label+'$',annotation,depth+1) if label else (None,0,0,0)
    width = max(advance, span)
    glyph = math_shape(r'$\{$',font)[0].transformed(Affine2D().rotate_deg(-90 if over else 90))
    bound = glyph.get_extents()
    main_bounds = main.get_extents()
    brace_height = .34 * size
    bottom = main_bounds.y1 + .10*size if over else main_bounds.y0 - .44*size
    glyph = glyph.transformed(Affine2D().translate(-bound.x0,-bound.y0)
                  .scale(advance/bound.width,brace_height/bound.height)
                  .translate((width-advance)/2,bottom))
    fragments = [main.transformed(Affine2D().translate((width-advance)/2,0)),glyph]
    if caption is not None:
        bounds = caption.get_extents()
        baseline = (bottom+brace_height+.10*size-bounds.y0 if over else bottom-.12*size-bounds.y1)
        fragments.append(caption.transformed(Affine2D().translate((width-span)/2,baseline)))
    return Path.make_compound_path(*fragments),width


def structured_math(part, font, depth):
    cursor = 0
    while cursor < len(part):
        matrix = MATRIX.search(part,cursor)
        brace = BRACE.search(part,cursor)
        if matrix and (not brace or matrix.start() < brace.start()):
            shape, advance, _, _ = matrix_shape(matrix,font)
            start, cursor = matrix.span()
        elif brace:
            start = brace.start()
            body, cursor = math_group(part,brace.end())
            label = ''
            trailing = part[cursor:].lstrip()
            over = brace[1]=='overbrace'
            if trailing.startswith('^' if over else '_'):
                label, cursor = math_group(part,len(part)-len(trailing)+1)
            shape, advance = annotated_brace(body,label,font,over,depth)
        else:
            break
        yield start, cursor, shape, advance


def display_shape(text,font,depth=0):
    if depth > 8:
        raise ValueError('Give nested equation annotations their own display lines.')
    if not (MATRIX.search(text) or BRACE.search(text)):
        return math_shape(text,font)
    fragments=[]
    x=0
    in_math=False
    for part in DOLLAR.split(text):
        matches=list(structured_math(part,font,depth)) if in_math else []
        cursor=0
        for match in [*matches,(len(part),len(part),None,0)]:
            end,next_cursor,structure,advance=match
            rest=part[cursor:end]
            if rest.strip():
                if in_math:
                    shape,rest_width,_,_=math_shape('$'+rest+'$',font)
                else:
                    shape=TextPath((0,0),rest,size=font.get_size_in_points(),prop=font)
                    rest_width=TextToPath().get_text_width_height_descent(rest,font,ismath=False)[0]
                fragments.append(shape.transformed(Affine2D().translate(x,0)))
                x+=rest_width
            elif rest and not in_math:
                x+=TextToPath().get_text_width_height_descent(rest,font,ismath=False)[0]
            if structure is not None:
                fragments.append(structure.transformed(Affine2D().translate(x,0)))
                x+=advance
            cursor=next_cursor
        in_math=not in_math
    shape=Path.make_compound_path(*fragments)
    bounds=shape.get_extents()
    return shape,x,bounds.height,max(0,-bounds.y0)


@lru_cache(maxsize=1)
def label_family():
    """The face the page draws plain labels in, so the words of a typeset label match their neighbors."""
    from matplotlib.font_manager import findfont
    for family in ('Arial', 'Liberation Sans'):
        try:
            findfont(FontProperties(family=family), fallback_to_default=False)
        except ValueError:
            continue
        return family
    return 'DejaVu Sans'


@lru_cache(maxsize=256)
def svg_math(text, size, weight):
    """Produce a self-contained glyph path with an advance width in SVG units."""
    with TEXT_LOCK:
        font = FontProperties(family=label_family(), size=size, weight=weight)
        outline, advance, height, depth = display_shape(text,font)
    letters = {Path.MOVETO:'M', Path.LINETO:'L', Path.CURVE3:'Q', Path.CURVE4:'C', Path.CLOSEPOLY:'Z'}
    pieces = []
    for coords, code in outline.iter_segments(curves=True, simplify=False):
        pieces.append(letters[code])
        if code != Path.CLOSEPOLY:
            pieces.append(' '.join(format(x, '.5g') for x in coords))
    return ' '.join(pieces), advance, height, depth
