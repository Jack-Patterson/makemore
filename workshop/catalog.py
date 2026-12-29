"""Small, ephemeral corpora. No filesystem paths accepted."""
import csv
import io
import json
import re
import unicodedata as ud

FIELDS = ('word', 'language', 'topic', 'gloss', 'provenance', 'romanization')


def clean(value, limit=120):
    if not isinstance(value, str) or len(value) > limit or any(
            ud.category(c).startswith('C') for c in value):
        raise ValueError(f'Use plain text up to {limit} characters.')
    normalized = ud.normalize('NFC', value.strip())
    if len(normalized) > limit:
        raise ValueError(f'Use up to {limit} characters after NFC normalization.')
    return normalized


def source_word(value):
    word = clean(value, 40)
    if not word or len(word) > 40 or not word[0].isalpha() or any(
            not c.isalpha() and not ud.category(c).startswith('M') for c in word):
        raise ValueError('Use letters with optional following marks.')
    return word


def transform(value, fold):
    word = ud.normalize('NFC', value.lower())
    if fold:
        word = ''.join(c for c in ud.normalize('NFD', word) if not ud.combining(c))
    return word


def check_active(word, fold):
    if fold and not word.isascii():
        raise ValueError('Accent folding requires ASCII output. Supply a romanization.')
    if not word.isalpha() or len(word) > 40:
        raise ValueError('Generation needs 1–40 letters without separate marks. Try romanization or accent folding.')
    return word


def spelling(value, fold):
    return check_active(transform(source_word(value), fold), fold)


def validate(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 5000:
        raise ValueError('Use 1–5,000 rows per collection.')
    result = []
    for i, row in enumerate(rows, 1):
        try:
            if not isinstance(row, dict):
                raise ValueError('Expected an object.')
            item = {key: clean(row.get(key, '')) for key in FIELDS}
            source_word(item['word'])
            if item['romanization']:
                source_word(item['romanization'])
            result.append(item)
        except ValueError as exc:
            raise ValueError(f'Row {i} • {exc}') from exc
    return result


def parse(data):
    body = data['text'].lstrip('\ufeff')
    if len(body.encode()) > 512000:
        raise ValueError('File exceeds 512 KB.')
    kind = data['format']
    if kind == 'txt':
        rows = [dict(word=w) for w in body.splitlines() if w.strip()]
    elif kind == 'csv':
        reader = csv.DictReader(io.StringIO(body), strict=True)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)):
            raise ValueError('Duplicate CSV headers.')
        rows = list(reader)
    elif kind == 'json':
        rows = json.loads(body)
    else:
        raise ValueError('Choose TXT, CSV or JSON.')
    if not isinstance(rows, list) or len(rows) > 5000:
        raise ValueError('Expected an array of up to 5,000 records.')
    for row in rows:
        if not isinstance(row, dict) or None in row:
            raise ValueError('Check column counts and record format.')
        for key in (*FIELDS, 'meaning', 'source'):
            if key in row and not isinstance(row[key], str):
                raise ValueError(f'{key} must be text.')
        row['gloss'] = row.get('gloss') or row.get('meaning', '')
        row['provenance'] = row.get('provenance') or row.get('source', '')
        for field in FIELDS[1:]:
            row[field] = row.get(field) or data.get(field, '')
    return validate(rows)


def demos():
    groups = [
        ('Coast', 'English-style', 'werren morrowen brinel harrowen fretlin trember shiverin wavern', 'marlow fenwick alderin ellory'),
        ('Dunes', 'Arabic-inspired', 'qalira hazinun ramiqa zaylun khafira sahwan nadiraq jazira', 'zahara nasimah amiran safirun'),
        ('Vale', 'Imaginary', 'vestri orvani mirune thalara sivena celori lunari avira', 'elion vaelor tavia lenora'),
    ]
    books = {}
    for name, lang, mood, names in groups:
        books[name] = [dict(word=w, language=lang, topic=t, gloss=g,
                            provenance='Synthetic exercise • labels assigned for this demo')
                       for t, g, words in [('Emotion', 'worried uneasy', mood),
                                           ('Names', 'person', names)]
                       for w in words.split()]
    books['French given names'] = [
        dict(word=w, language='French', topic='Names', gloss='person',
             provenance='Hand-entered common names • illustrative selection')
        for w in 'Élodie Émile Lucien Camille Margot Amélie Léon Valérie Victor Rémi Antoine Louise Noémie Étienne Aurélie Claire Juliette Mathieu Sylvie Laurent'.split()]
    return {name: validate(rows) for name, rows in books.items()}


def select(data):
    sources = data['sources']
    if not isinstance(sources, list) or not 1 <= len(sources) <= 16:
        raise ValueError('Select 1–16 sources.')
    fold = data.get('fold', False)
    filters = {k: clean(data.get(k, '')).casefold() for k in ('language', 'topic', 'meaning')}
    groups, known, matches = {}, set(), {}
    total = 0
    for source in sources:
        name = clean(source['name'], 60)
        weight = source['weight']
        if not name or name in matches or type(weight) is not int or not 1 <= weight <= 10:
            raise ValueError('Each source needs a unique name and weight from 1 to 10.')
        rows = validate(source['rows'])
        total += len(rows)
        if total > 5000:
            raise ValueError('Select at most 5,000 rows in total.')
        words = []
        matches[name] = []
        for i, row in enumerate(rows):
            form = row['romanization'] if data.get('romanize') else ''
            word = transform(form or row['word'], fold)
            known.add(word)
            if any(filters[k] and filters[k] != row[k].casefold() for k in ('language', 'topic')):
                continue
            if filters['meaning'] and not any(
                    re.search(r'(?<!\w)' + re.escape(filters['meaning']) + r'(?!\w)', row[k].casefold())
                    for k in ('topic', 'gloss')):
                continue
            if not data.get('inspect'):
                check_active(word, fold)
            words.append(word)
            matches[name].append(i)
        if words:
            groups[name] = (weight, words)
    return groups, known, matches
