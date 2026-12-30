import random
import re
import unicodedata
from collections import Counter, defaultdict

from .catalog import clean, select, spelling
from .neural import controls
from .rules import Rules

ATTEMPTS = 1800
MLP_ATTEMPTS = 512


def shape(c):
    return 'V' if unicodedata.normalize('NFD', c)[0] in 'aeiouy' else 'C'


def pairs(word):
    return {word[i:i+2] for i in range(len(word)-1)}


def ngram_sampler(groups):
    # Normalize each collection by row count so duplicating the file has no advantage.
    table = defaultdict(Counter)
    for weight, words in groups.values():
        for word in words:
            history = '^^'
            for c in word:
                for key in ('', history[-1], history):
                    table[key][c] += weight / len(words)
                history = history[-1] + c

    def draw(word, allowed, rng):
        history = ('^^' + word)[-2:]
        keys = [history, history[-1], '']
        if rng.random() < .24:
            keys.pop(0)
        for key in keys:
            options = table.get(key, {})
            chars = [c for c in options if allowed(c)]
            if chars:
                return rng.choices(chars, weights=[options[c] for c in chars])[0]
        return ''

    return draw


def run(data):
    groups, known, matches = select(data)
    if data.get('inspect'):
        return dict(matches=matches)
    if not groups:
        raise ValueError('No matching rows. Clear a filter or add a source.')

    def number(key, default, low, high):
        value = data.get(key, default)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f'{key} must be a whole number from {low} to {high}.')
        return value

    def letters(key):
        value = clean(data.get(key, ''), 40)
        return spelling(value, data.get('fold')) if value else ''

    # Older direct callers used a boolean for reranking.
    if type(data.get('neural')) is bool:
        data = dict(data, neural='yes' if data['neural'] else '')
    mode, temperature, top = controls(data)
    seed = number('seed', 42, 0, 2147483647)
    rng = random.Random(seed)
    count = number('count', 12, 1, 48)
    minimum = number('min', 4, 1, 24)
    maximum = number('max', 9, minimum, 24)
    spread = number('diversity', 0, 0, 100)
    bias = number('bias', 65, 0, 100)
    start, end, inside, prefer, allow, ban = map(
        letters, ('prefix', 'suffix', 'infix', 'prefer', 'allow', 'ban'))
    blocked = [spelling(s, data.get('fold')) for s in
               re.split('[, ]+', clean(data.get('blocked', ''))) if s]
    pattern = clean(data.get('pattern', ''), 24).upper()
    if pattern and (set(pattern) - set('CV?') or not minimum <= len(pattern) <= maximum):
        raise ValueError('Use C, V or ? within the specified length range.')
    if pattern:
        minimum = maximum = len(pattern)

    rules = Rules(data)
    fragments = rules.required()
    runs = any(rules.limits.values())
    alphabet = set(start + end + inside + prefer + ''.join(fragments))
    for _, words in groups.values():
        alphabet.update(''.join(words))
    if len(alphabet) > 128:
        raise ValueError('Use at most 128 distinct letters across selected sources and rules.')
    permitted = (set(allow) if allow else alphabet) - set(ban)
    if set(start + end + inside) - permitted:
        raise ValueError('Required letters conflict with the alphabet rules.')

    rules.prune(permitted, blocked, maximum, start, end)

    def fits(i, c):
        return c in permitted and (not pattern or pattern[i] in ('?', shape(c)))

    # Solve overlaps before sampling, including an infix inside a required prefix.
    templates = []
    for n in range(minimum, maximum+1):
        for j in range(n-len(inside)+1 if inside else 1):
            slots = [''] * n
            for offset, fragment in ((0, start), (n-len(end), end), (j, inside)):
                if offset < 0 or offset+len(fragment) > n or any(
                        slots[i] not in ('', c) or not fits(i, c)
                        for i, c in enumerate(fragment, offset)):
                    break
                slots[offset:offset+len(fragment)] = fragment
            else:
                templates.append(slots)
    if not templates:
        raise ValueError('Required fragments, lengths and pattern cannot fit together.')

    evidence = {name: {pair for w in words for pair in pairs(w)}
                for name, (_, words) in groups.items()}
    training = {}
    if mode == 'sample':
        from .neural import sampler
        draw, training = sampler(groups, seed, temperature, top)
    else:
        draw = ngram_sampler(groups)

    forbidden = defaultdict(set)
    for fragment in blocked:
        forbidden[fragment[:-1]].add(fragment[-1])
    widths = sorted({len(k) for k in forbidden})
    pool = {}
    limit = MLP_ATTEMPTS if mode == 'sample' else ATTEMPTS
    for attempt in range(1, limit+1):
        slots = rng.choice(templates)
        if fragments:
            slots = rules.place(slots, fits, rng)
            if slots is None:
                continue
        boost = prefer if len(prefer) <= len(slots) and rng.randrange(100) < bias else ''
        word = ''
        for i, forced in enumerate(slots):
            if not forced and i < len(boost) and fits(i, boost[i]):
                forced = boost[i]
            if forced:
                word += forced
            else:
                avoid = set()
                for size in widths:
                    if size <= i:
                        avoid.update(forbidden.get(word[i-size:], ()))
                letter = draw(word, lambda c: c not in avoid and fits(i, c), rng)
                if not letter:
                    break
                word += letter
            if runs and not rules.allows(word, shape):
                break
            if any(word.endswith(b) for b in blocked):
                break
        else:
            # Joining NFC fragments can compose letters and change hard rules.
            if not unicodedata.is_normalized('NFC', word):
                continue
            if data.get('novel', True) and word in known:
                continue
            pool[word] = pairs(word)
            if len(pool) >= count*4:
                break
    if not pool:
        raise ValueError(f'No result in {limit:,} attempts. Relax rules or broaden the source selection.')
    ranking = {}
    if mode == 'yes':
        from .neural import scores
        ranking = dict(zip(pool, scores(groups, list(pool), seed)))
    results = []
    chosen = []

    def order(word):
        return -sum(rules.hits(word).values()), -ranking.get(word, 0)

    for word in sorted(pool, key=order):
        grams = pool[word]
        if any(100 * len(grams ^ prev) < spread * max(1, len(grams | prev)) for prev in chosen):
            continue
        chosen.append(grams)
        results.append(dict(word=word, pattern=''.join(map(shape, word)),
                            corpus=word in known, preferred=bool(prefer and word.startswith(prefer)),
                            score=ranking.get(word),
                            overlaps={name: sorted(grams & found) for name, found in evidence.items()}))
        if rules.groups['favor']:
            results[-1]['hits'] = rules.hits(word)
        if len(results) == count:
            break
    return dict(results=results, attempts=attempt, matches=matches, training=training)
