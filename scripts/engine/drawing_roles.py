"""Resolve shared semantic colors at the drawing boundary."""
import re


def read_roles(value):
    from evidence_frames import frame_tone

    if not isinstance(value, dict) or len(value) > 16:
        raise ValueError('Supply up to 16 roles keyed by name.')
    roles = {}
    for name, entry in value.items():
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,23}', name):
            raise ValueError('Use short identifiers for color roles.')
        tone, label = entry if isinstance(entry, list) and len(entry) == 2 else (entry, '')
        if not isinstance(tone, str) or not isinstance(label, str) or len(label) > 36:
            raise ValueError('A role uses a tone or [tone, short legend label].')
        frame_tone(tone)
        roles[name] = (tone, label)
    return roles


def resolve_tone(value, roles):
    if isinstance(value, str) and value.startswith('@'):
        key = value[1:]
        if key not in roles:
            raise ValueError(f'Unknown color role {value!r}. Define it under roles.')
        return roles[key][0]
    return value


def vector_palette(roles):
    from evidence_frames import frame_tone
    from figures import TONES

    entries = {tone: tone for tone in (*TONES,'black','gray','grey')}
    entries.update({name:tone for name,(tone,_) in roles.items()})
    return {name:dict(zip(('fill','ink'),frame_tone(tone))) for name,tone in entries.items()}
