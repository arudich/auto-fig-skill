"""Read a drawer's answer into drawing commands, outside the streaming page as well as inside it."""
import json
import re

STRING_CALL = re.compile(r'\s*\.\s*(replaceAll|replace)\s*\(\s*("(?:[^"\\]|\\.)*")\s*,\s*("(?:[^"\\]|\\.)*")\s*\)')
FENCE = re.compile(r'\A\s*```[A-Za-z]*[ \t]*\n(.*?)\n[ \t]*```\s*\Z', re.S)


def with_string_calls(buffer, at):
    """Return BUFFER with a string value that is followed by JavaScript string calls replaced by their result.

    A drawer can end a program string with .replace("a","b") or .replaceAll("a","b"), as it would in JavaScript.
    JSON has no calls, so the command could not be read. AT is where the JSON reader stopped. None: nothing to repair.
    """
    end = len(buffer[:at].rstrip())
    calls, after = [], end
    while True:
        call = STRING_CALL.match(buffer, after)
        if not call:
            break
        calls.append(call)
        after = call.end()
    if not calls or end < 2 or buffer[end - 1] != '"':
        return None
    start = end - 2
    while start >= 0 and not (buffer[start] == '"' and (start - len(buffer[:start].rstrip('\\'))) % 2 == 0):
        start -= 1   # A quote inside the string has an odd number of backslashes before it.
    if start < 0:
        return None
    try:
        value = json.loads(buffer[start:end])
        for call in calls:
            find, put = json.loads(call[2]), json.loads(call[3])
            value = value.replace(find, put) if call[1] == 'replaceAll' else value.replace(find, put, 1)
    except ValueError:
        return None
    return buffer[:start] + json.dumps(value) + buffer[after:]


def read_answer(text):
    """The JSON objects in a whole answer, in order. One code fence around the answer is allowed.

    Raises ValueError with a sentence the drawer can act on when the answer holds no complete command.
    """
    fenced = FENCE.match(text)
    buffer, decoder, commands = fenced[1] if fenced else text, json.JSONDecoder(), []
    while buffer.strip():
        buffer = buffer.lstrip()
        if buffer[0] != '{':
            raise ValueError('Unexpected text after a drawing command.' if commands else 'Expected a JSON drawing command.')
        try:
            command, end = decoder.raw_decode(buffer)
        except json.JSONDecodeError as error:
            repaired = with_string_calls(buffer, error.pos)
            if repaired is None:
                raise ValueError(f'The drawing command is not complete JSON: {error.msg} at character {error.pos}.') from error
            buffer = repaired
            continue
        commands.append(command)
        buffer = buffer[end:]
    if not commands:
        raise ValueError('Expected a JSON drawing command.')
    return commands


def as_panel(command, operations=()):
    """One panel command. A bare object with a program is a vector panel; an op that names a renderer selects it."""
    if not isinstance(command, dict):
        raise ValueError('A drawing command is a JSON object.')
    if 'op' not in command and 'program' in command:
        command = {'op': 'panel', 'kind': 'vector', 'id': 'main', **command}
    op = command.get('op')
    if isinstance(op, str) and op in operations:
        subtype = command.get('kind', op)
        if isinstance(subtype, str) and (subtype == op or subtype not in operations):
            command = dict(command, kind=op, op='panel')
    if command.get('op') != 'panel':
        raise ValueError('Send a new figure as {"op":"panel","id":"main","kind":"vector",...}.')
    ident = command.setdefault('id', 'main')
    if not isinstance(ident, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', ident):
        raise ValueError('The panel id is 1 to 80 letters, digits, - or _.')
    return command
