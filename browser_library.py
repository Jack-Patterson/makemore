"""Exercise library copies through a real SQLite file and two browser sessions."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright, expect

from browser_projects import backup, open_project, save, session
from test_library import fixture


def choose(page, name):
    page.get_by_label('Find a collection').fill(name)
    page.locator('.projectChoice').first.click()
    page.wait_for_selector('.samples')


def view(page, width):
    assert page.evaluate('document.body.scrollWidth') <= width
    assert page.locator('#modal').evaluate('el => el.scrollWidth <= el.clientWidth')
    if os.getenv('EVIDENCE'):
        page.screenshot(path=Path(os.environ['EVIDENCE']) / f'library-{width}.png')


with TemporaryDirectory() as home, sync_playwright() as pw:
    file = Path(home) / 'words.db'
    fixture(file)
    original = file.read_bytes()
    browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    with session(browser, home, 1320) as p:
        p.click('#advanced summary')
        p.fill('[data-rule=vowels]', '25')
        p.click('#advanced summary')
        p.click('#go')
        expect(p.locator('#advanced')).to_have_attribute('open', '')
        p.click('#clearRules')
        p.click('#shelf')
        p.get_by_text('Read SQLite file').click()
        upload = p.get_by_label('SQLite database')
        upload.set_input_files(dict(name='bad.db',mimeType='application/octet-stream',buffer=b'broken'))
        p.wait_for_selector('#content [role=alert]')
        upload.set_input_files(file)
        box = p.locator('#content')
        box.get_by_label('Table', exact=True).select_option('Word "bank"')
        box.get_by_label('word', exact=True).select_option('select')
        box.get_by_label('language', exact=True).select_option('lang')
        p.get_by_text('Preview mapped rows').click()
        p.get_by_label('Copy name').fill('Night sky')
        p.get_by_text('Save to library').click()
        p.wait_for_selector('.projectChoice')
        choose(p, 'night')
        p.get_by_text('Save to library').click()
        expect(box.locator('[role=alert]')).to_contain_text('different library name')
        p.click('#close')
        p.click('#shelf')
        choose(p, 'night')
        for field,value in [('language','A'),('topic','Sky'),('gloss','worried')]:
            box.get_by_label(field, exact=True).select_option(value)
        p.get_by_label('Find word').fill('elara')
        expect(box.locator('strong')).to_have_text('1 of 6 rows')
        p.get_by_label('Find word').fill('')
        expect(box.locator('strong')).to_have_text('2 of 6 rows')
        p.get_by_label('Copy name').fill('Clouds')
        view(p,1320)
        p.get_by_text('Add to project').click()
        p.select_option('[name=language]','A')
        p.click('#go')
        p.wait_for_selector('.word')
        expect(p.locator('#stats')).to_contain_text('Clouds (2)')
        save(p, 'First')
        first = backup(p)
        rows = json.loads(first)['project']['collections'][-1]['rows']
        assert [r['word'] for r in rows] == ['Élara','Zéna']
        assert rows[0]['romanization'] == 'elara' and rows[0]['provenance'] == 'fixture A'
    with session(browser, home, 390) as p:
        p.click('#shelf')
        choose(p, 'NIGHT')
        box = p.locator('#content')
        box.get_by_label('language', exact=True).select_option('B')
        box.get_by_label('topic', exact=True).select_option('Sea')
        view(p,390)
        p.get_by_text('Relabel the copy').click()
        p.get_by_label('New topic').fill('Water')
        p.get_by_label('Copy name').fill('Tide')
        p.get_by_text('Add to project').click()
        p.select_option('[name=topic]', 'Water')
        save(p,'Second')
        second = backup(p)
        row, = json.loads(second)['project']['collections'][-1]['rows']
        assert (row['word'],row['topic'],row['provenance']) == ('Mora','Water','fixture D')
        p.click('#shelf')
        choose(p,'Tide')
        p.get_by_text('Save to library').click()
        expect(box).to_contain_text('Saved Tide')
        p.click('#close')
        open_project(p, 'First')
        assert backup(p) == first
        open_project(p, 'Second')
        assert backup(p) == second
        p.click('#shelf')
        choose(p,'Night')
        expect(box.locator('strong')).to_have_text('6 of 6 rows')
        expect(box.locator('.samples')).to_contain_text('topic · Sea')
    assert original == file.read_bytes()
    browser.close()
    print('Library mapping, filters, relabel, two projects, restart and isolation passed.')
