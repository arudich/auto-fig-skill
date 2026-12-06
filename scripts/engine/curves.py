"""Sample compact mathematical expressions locally for Matplotlib plot series."""
import ast
import math
import operator

import numpy as np

SAMPLES = 1025
FUNCTIONS = {'sin':np.sin, 'cos':np.cos, 'exp':np.exp, 'abs':np.abs, 'sqrt':np.sqrt, 'log':np.log}
BINARY = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul}


def scalar(node, limit):
    sign = 1
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        sign, node = -1, node.operand
    if isinstance(node, ast.Constant) and type(node.value) in (int,float) and abs(node.value)<=limit:
        return sign*node.value
    raise ValueError('Expected a bounded numeric literal in the curve expression.')


def evaluate(node, x, y=None):
    if isinstance(node, ast.Constant):
        return scalar(node, 1e8)
    if isinstance(node, ast.Name) and node.id in ('x','pi'):
        return x if node.id=='x' else math.pi
    if isinstance(node, ast.Name) and node.id=='y' and y is not None:
        return y
    if isinstance(node, ast.UnaryOp) and isinstance(node.op,(ast.USub,ast.UAdd)):
        value=evaluate(node.operand,x,y)
        return -value if isinstance(node.op,ast.USub) else value
    if isinstance(node, ast.BinOp):
        if type(node.op) in BINARY:
            return BINARY[type(node.op)](evaluate(node.left,x,y),evaluate(node.right,x,y))
        if isinstance(node.op,ast.Div):
            return np.divide(evaluate(node.left,x,y),evaluate(node.right,x,y))
        if isinstance(node.op,ast.Pow):
            exponent=scalar(node.right,12)
            if int(exponent)==exponent:
                return np.power(np.asarray(evaluate(node.left,x,y),dtype=float),int(exponent))
    if (isinstance(node,ast.Call) and isinstance(node.func,ast.Name)
            and node.func.id in FUNCTIONS and len(node.args)==1 and not node.keywords):
        return FUNCTIONS[node.func.id](evaluate(node.args[0],x,y))
    raise ValueError('Unsupported curve expression. Use the plot API reference.')


def values_at(expression, x, *, y=None):
    if not isinstance(expression,str) or len(expression)>180:
        raise ValueError('Use a curve expression of at most 180 characters.')
    try:
        tree=ast.parse(expression.strip().replace('^','**'),mode='eval')
    except SyntaxError as exc:
        raise ValueError('Invalid curve expression.') from exc
    if sum(1 for _ in ast.walk(tree))>90:
        raise ValueError('Curve expression is too complex.')
    with np.errstate(all='ignore'):
        values=np.broadcast_to(evaluate(tree.body,x,y),x.shape)
    if not np.isfinite(values).all() or np.max(np.abs(values))>1e12:
        raise ValueError('Curve values must be finite and bounded across the requested domain.')
    return values


def sample(expression, domain):
    if domain[0]>=domain[1]:
        raise ValueError('A curve domain needs increasing endpoints.')
    x=np.linspace(*domain,SAMPLES)
    return x,values_at(expression,x)
