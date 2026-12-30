"""Exercise candidate authorship, versioning, portable copies and exact exclusion."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from browser_projects import backup, open_project, save, session


def view(page, width):
    assert page.evaluate('document.body.scrollWidth') <= width
    assert page.locator('#modal').evaluate('el => el.scrollWidth <= el.clientWidth')
    if os.getenv('EVIDENCE'):
        page.screenshot(path=Path(os.environ['EVIDENCE']) / f'lexicon-{width}.png')


def edit(page, word):
    box = page.locator('#content')
    for key, value in [('Word', word), ('Language', 'Velian'), ('Topic', 'Weather'),
                       ('Intended meaning', 'worried before a storm')]:
        box.get_by_label(key, exact=True).fill(value)


with TemporaryDirectory() as home, sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    with session(browser, home, 1320) as p:
        expect(p.locator('[name=meaning]')).to_have_value('worried')
        candidate = p.locator('.word').first
        word = candidate.inner_text()
        authored = word + 'a'
        p.get_by_label('Bookmark ' + word, exact=True).click()
        save(p, 'Origin')
        first = backup(p)
        candidate.click()
        p.route('**/library', lambda route: route.fulfill(status=503, json={'error':'Read failed'}), times=1)
        p.get_by_text('Author a word').click()
        box = p.locator('#content')
        expect(box.locator('[role=alert]')).to_have_text('Read failed')
        expect(box.get_by_text('Save new collection')).to_have_count(0)
        p.click('#close')
        candidate.click()

        # Inspect the DOM before releasing each request to the local server.
        states = []
        writes = []
        p.on('request', lambda r: writes.append(r) if r.url.endswith('/library') and
             r.post_data_json.get('action') == 'author' else None)

        def inspect_pending(route):
            states.append(box.evaluate("""el => {
                const save = el.querySelector('button');
                if (save) save.click();  // Attempt a second submission.
                return [el.inert, el.querySelectorAll('input, select').length, save?.disabled];
            }"""))
            route.continue_()

        p.route('**/library', inspect_pending, times=1)
        p.get_by_text('Author a word').click()
        expect(p.get_by_label('Word', exact=True)).to_have_value(word)
        assert states == [[True, 0, None]]
        edit(p, authored)
        p.get_by_label('Romanization (optional)').fill(authored)
        p.get_by_label('New collection name').fill('Storm')
        view(p, 1320)
        submit = p.get_by_text('Save new collection')
        p.route('**/library', inspect_pending, times=1)
        with p.expect_response('**/library') as created:
            submit.click()
        assert states[-1] == [True, 8, True]
        payload = created.value.request.post_data_json
        assert payload['base'] is None and payload['entry']['word'] == authored
        storm = created.value.json()
        expect(box).to_contain_text('Saved Storm')
        assert len(writes) == 1
        p.get_by_text('Author a word').click()
        edit(p, authored.upper())
        p.get_by_label('Start with').select_option(label='Storm · 1')
        p.get_by_label('New collection name').fill('Storm II')
        with p.expect_response('**/library') as duplicate:
            submit.click()
        payload = duplicate.value.request.post_data_json
        assert duplicate.value.status == 400 and payload['base'] == storm['id']
        assert payload['entry']['word'] == authored.upper() and payload['name'] == 'Storm II'
        expect(box.locator('[role=alert]')).to_contain_text('already exists')
        edit(p, 'Méral')
        p.get_by_text('Save new collection').click()
        expect(box).to_contain_text('Saved Storm II')
        with p.expect_download() as pending:
            p.get_by_text('Back up library').click()
        raw = pending.value.path().read_bytes()
        one, two = json.loads(raw)['library']['collections']
        entry, = one['rows']
        assert entry == dict(word=authored, romanization=authored, language='Velian', topic='Weather',
                             gloss='worried before a storm', provenance='Authored from candidate ' + word)
        assert two['rows'][0] == entry and two['rows'][1]['word'] == 'Méral'
        p.click('#close')
        assert backup(p) == first
        print(word, '→', authored, entry)
    with session(browser, home, 390) as p:
        p.click('#shelf')
        p.get_by_text('Restore library').click()
        p.get_by_label('Optional name prefix').fill('New')

        def restore(data):
            p.get_by_label('Library backup').set_input_files(
                dict(name='library.json', mimeType='application/json', buffer=data))
            p.get_by_text('Restore as new collections').click()

        restore(raw.replace(b'Velian', b'Other'))
        expect(p.locator('#content [role=alert]')).to_contain_text('checksum')
        restore(raw)
        expect(p.locator('#content')).to_contain_text('Restored 2')
        p.get_by_text('New Storm II · 2', exact=True).click()
        p.get_by_label('Find word').fill(authored)
        expect(p.locator('.samples')).to_contain_text(entry['provenance'])
        view(p, 390)
        p.get_by_text('Add to project').click()
        p.select_option('[name=language]', 'Velian')
        p.click('#go')
        expect(p.locator('#stats')).to_contain_text('New Storm II (1)')
        p.wait_for_selector('.word')
        assert authored not in p.locator('.word').all_text_contents()
        p.fill('[name=prefix]', authored)
        for key in ('min', 'max'):
            p.fill('[name=' + key + ']', str(len(authored)))
        p.click('#go')
        expect(p.locator('#status')).to_contain_text('No result')
        expect(p.locator('.word:visible')).to_have_count(0)
        p.uncheck('[name=novel]')
        p.click('#go')
        expect(p.locator('.word:visible')).to_have_text(authored)
        expect(p.locator('#stats')).to_contain_text('New Storm II (1)')
        p.locator('.word').click()
        expect(p.locator('#content')).to_contain_text('Exact source word')
        p.click('#close')
        save(p, 'Later')
        second = backup(p)
        assert json.loads(second)['project']['collections'][-1]['rows'] == [entry]
        open_project(p, 'Origin')
        p.click('#saves')
        p.get_by_text('Author', exact=True).click()
        expect(p.get_by_label('Word', exact=True)).to_have_value(word)
        expect(p.get_by_label('Start with').locator('option')).to_have_count(5)
        assert p.locator('#modal').evaluate('el => el.scrollWidth <= el.clientWidth')
        p.click('#close')
        assert backup(p) == first
        open_project(p, 'Later')
        assert backup(p) == second
    browser.close()
    print('Authorship, library backup, restart, exact exclusion and project isolation passed.')
