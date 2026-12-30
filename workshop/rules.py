"""Bounded literal spelling rules. A group is optional, never silently relaxed."""
from .catalog import clean, spelling

LISTS = {'starts': 'Starts with', 'ends': 'Ends with', 'any': 'Contains any',
         'all': 'Contains all', 'favor': 'Preference'}
HARD = ('starts', 'ends', 'any', 'all')
LIMITS = ('repeat', 'consonants', 'vowels')


class Rules:
    def __init__(self, data):
        raw = data.get('rules', {})
        if not isinstance(raw, dict) or set(raw) - LISTS.keys() - set(LIMITS):
            raise ValueError('Unknown spelling rules. Check the recipe.')
        self.limits = {}
        for key in LIMITS:
            limit = raw.get(key, 0)
            if type(limit) is not int or not 0 <= limit <= 24:
                raise ValueError(f'Run limit for {key} must be an integer from 0 to 24.')
            self.limits[key] = limit
        self.groups = {}
        for key, label in LISTS.items():
            try:
                text = clean(raw.get(key, ''))
                options = {}
                for item in text.split(',') if text else ():
                    literal, sep, weight = item.partition(':')
                    if sep and (key != 'favor' or weight.strip() not in tuple('123456789')):
                        raise ValueError('Only preferences take weights. Try sh:3, ar:1.')
                    part = spelling(literal, data.get('fold'))
                    if len(part) > 24 or len(options) >= 6 or part in options:
                        raise ValueError('Use up to six distinct fragments of 1–24 letters.')
                    options[part] = int(weight) if sep else 1
                self.groups[key] = options if key == 'favor' else list(options)
            except ValueError as exc:
                raise ValueError(f'{label} — {exc}') from exc

    def required(self):
        return [s for key in HARD for s in self.groups[key]]

    def prune(self, permitted, blocked, maximum, start, end):
        for key in HARD:
            options = self.groups[key]
            if not options:
                continue
            possible = []
            for part in options:
                ok = (len(part) <= maximum and set(part) <= permitted and
                      not any(b in part for b in blocked))
                if key == 'starts':
                    ok = ok and (part.startswith(start) or start.startswith(part))
                if key == 'ends':
                    ok = ok and (part.endswith(end) or end.endswith(part))
                if ok:
                    possible.append(part)
            if not possible or (key == 'all' and len(possible) != len(options)):
                raise ValueError(f'{LISTS[key]} conflicts with length, alphabet or fixed rules.')
            self.groups[key] = possible

    def place(self, template, fits, rng):
        """Extend a simple layout one group at a time without enumerating products."""
        slots = template.copy()
        groups = self.groups
        tasks = [(k, groups[k]) for k in ('starts', 'ends', 'any') if groups[k]]
        tasks.extend(('all', [s]) for s in sorted(groups['all'], key=len, reverse=True))
        for key, choices in tasks:
            placements = []
            for part in choices:
                last = len(slots) - len(part)
                if last < 0:
                    continue
                offsets = [0] if key == 'starts' else [last] if key == 'ends' else range(last+1)
                for j in offsets:
                    if all(slots[i] in ('', c) and fits(i, c) for i, c in enumerate(part, j)):
                        placements.append((j, part))
            if not placements:
                return None
            j, part = rng.choice(placements)
            slots[j:j+len(part)] = part
        return slots

    def allows(self, word, shape):
        """Check the new suffix after appending one forced or drawn letter."""
        repeat, consonants, vowels = (self.limits[k] for k in LIMITS)
        if repeat and len(word) > repeat and word.endswith(word[-1] * (repeat+1)):
            return False
        for limit, kind in ((consonants, 'C'), (vowels, 'V')):
            if limit and len(word) > limit and all(shape(c) == kind for c in word[-limit-1:]):
                return False
        return True

    def hits(self, word):
        return {s: n for s, n in self.groups['favor'].items() if s in word}
