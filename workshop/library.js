'use strict';

// The shelf stores independent copies. Only attachCollection changes a project.
const authorWord = (() => {
  const box = $('content');
  const fields = ['word','language','topic','gloss','provenance','romanization'];
  const filters = ['language','topic','gloss'];
  function input(parent, label) {
    const el = node('input', '', node('label', label, parent));
    el.maxLength = 240;
    return el;
  }
  const searchKey = text => text.normalize('NFC').trim().toLowerCase();

  function menu(parent, label, values, empty) {
    const select = node('select', '', node('label', label, parent));
    select.setAttribute('aria-label', label);
    if (empty) select.add(new Option(empty, ''));
    for (const value of values) select.add(new Option(value, value));
    return select;
  }

  async function work(action) {
    box.querySelector('[role=alert]')?.remove();
    const note = node('p', 'Reading locally…', box);
    note.role = 'status';
    box.inert = $('close').disabled = true;
    $('modal').oncancel = e => e.preventDefault();
    try {
      const result = await action();
      note.remove();
      return result;
    } catch (err) {
      note.role = 'alert';
      note.textContent = err.message;
      note.scrollIntoView({block:'nearest'});
    } finally {
      box.inert = $('close').disabled = false;
      $('modal').oncancel = null;
    }
  }

  async function author(word = '') {
    modal('Author a word');
    // Render editable controls only after the base choices are ready.
    const entries = await work(() => post('/library', {action:'list'}));
    if (!entries) return;
    node('p', (word ? 'Inspired by “' + word + '”. ' : '') +
      'Your spelling and meaning are original choices. No rule checks, scores or translations carry over.', box);
    const group = node('div', '', box, 'two');
    const labels = ['Word', 'Language', 'Topic', 'Intended meaning', 'Provenance / notes (optional)', 'Romanization (optional)'];
    const inputs = fields.map((key, i) => input(group, labels[i]));
    inputs[0].value = word;
    inputs[4].value = word ? 'Authored from candidate ' + word : 'User-authored';
    const base = menu(box, 'Start with', [], 'Empty collection');
    for (const item of entries) base.add(new Option(item.name + ' · ' + item.size, item.id));
    const title = input(box, 'New collection name');
    node('p', 'Save a permanent library copy with this entry added. Existing collections and projects stay unchanged.', box);
    const save = button('Save new collection', box, async () => {
      if (save.disabled) return;
      save.disabled = true;
      const entry = Object.fromEntries(fields.map((key, i) => [key, inputs[i].value]));
      const stored = await work(() => post('/library', {
        action:'author', name:title.value, base:base.value || null, entry
      }));
      if (stored) browse('Saved ' + stored.name + '. Open it below to add a copy to a project.');
      else save.disabled = false;
    });
    save.className = 'primary';
  }

  function backupLibrary(id = null) {
    return work(async () => {
      const data = await post('/library', {action:'backup', id});
      download(data, true, 'makemore-library.json');
    });
  }

  function restoreLibrary() {
    modal('Restore library copies');
    node('p', 'Choose a trusted library JSON backup up to 3.9 MB. A checksum detects accidental edits only. A name conflict cancels the entire restore.', box);
    const file = input(box, 'Library backup');
    file.type = 'file';
    file.accept = '.json';
    const prefix = input(box, 'Optional name prefix');
    node('p', 'A prefix adds a space before each original name. Keep the result within 60 characters.', box);
    button('Restore as new collections', box, async () => {
      const result = await work(async () => {
        const source = file.files[0];
        if (!source || source.size > 3900000) throw Error('Choose a library backup up to 3.9 MB.');
        const text = new TextDecoder('utf-8', {fatal:true}).decode(await source.arrayBuffer());
        // Preserve duplicate fields for strict server-side JSON validation.
        return post('/library', '{"action":"restore","prefix":' + JSON.stringify(prefix.value) +
          ',"archive":' + text + '}');
      });
      if (result) browse('Restored ' + result.count + ' collections.');
    }).className = 'primary';
  }

  function browse(message = '') {
    modal('Word library');
    if (message) node('p', message, box).role = 'status';
    node('p', 'Keep named copies on this computer. Pick a source to preview all rows or copy a subset. Saved projects stay independent.', box);
    const tools = node('div', '', box, 'two');
    button('Author a word', tools, () => author()).className = 'primary';
    button('Read SQLite file', tools, database);
    button('Back up library', tools, () => backupLibrary());
    button('Restore library', tools, restoreLibrary);
    const search = input(box, 'Find a collection');
    search.type = 'search';
    const list = node('div', '', box);
    work(async () => {
      const entries = await post('/library', {action:'list'});
      search.oninput = () => {
        list.replaceChildren();
        const matches = name => searchKey(name).includes(searchKey(search.value));
        node('h3', 'Saved on this computer', list);
        const visible = entries.filter(e => matches(e.name));
        if (!visible.length) node('p', entries.length ? 'No matches.' : 'Select a project collection below to save your first copy.', list);
        for (const {id,name,size} of visible) {
          button(name + ' · ' + size, list, () => work(async () => {
            const item = await post('/library', {action:'open', id});
            preview(item.name, item.rows, id);
          })).className = 'projectChoice';
        }
        node('h3', 'In this project', list);
        for (const [name,b] of books) {
          if (matches(name)) button(name + ' · ' + b.rows.length, list,
            () => preview(name, b.rows)).className = 'projectChoice';
        }
      };
      search.oninput();
    });
  }

  function database() {
    modal('Read SQLite file');
    node('p', 'Choose a trusted standalone database up to 2 MB. The local reader receives the whole file in memory. Only mapped text is copied. No WAL, views, triggers, virtual tables or custom indexes.', box);
    const file = input(box, 'SQLite database');
    file.type = 'file';
    const panel = node('div', '', box);
    file.onchange = () => work(async () => {
      panel.replaceChildren();
      const source = file.files[0];
      if (!source) return;
      if (source.size > 2000000) throw Error('SQLite file exceeds 2 MB.');
      const reader = new FileReader();
      const data = await new Promise((resolve, reject) => {
        reader.onload = () => resolve(reader.result.split(',')[1]);
        reader.onerror = () => reject(Error('File could not be read.'));
        reader.readAsDataURL(source);
      });
      const tables = await post('/library', {action:'schema', file:data});
      const table = menu(panel, 'Table', Object.keys(tables));
      const mapping = node('div', '', panel, 'two');
      let columns;
      table.onchange = () => {
        mapping.replaceChildren();
        columns = new Map();
        for (const key of fields) {
          const options = tables[table.value];
          const select = menu(mapping, key, options, key === 'word' ? 'Choose column' : 'Skip');
          if (options.includes(key)) select.value = key;
          columns.set(key, select);
        }
      };
      table.onchange();
      button('Preview mapped rows', panel, () => work(async () => {
        const map = {};
        for (const [key, select] of columns) if (select.value) map[key] = select.value;
        const rows = await post('/library', {action:'extract', file:data, table:table.value, mapping:map});
        preview(table.value, rows);
      })).className = 'primary';
    });
  }

  function preview(name, rows, id) {
    modal('Copy from ' + name);
    if (id) button('Back up full collection', box, () => backupLibrary(id));
    const query = input(box, 'Find word or romanization');
    query.type = 'search';
    const group = node('div', '', box, 'three');
    const selectors = filters.map(key => {
      const values = [...new Set(rows.map(r => r[key]).filter(Boolean))].sort();
      return menu(group, key, values, 'All');
    });
    const count = node('strong', '', box);
    count.role = 'status';
    const list = node('div', '', box, 'samples');
    const more = button('Show more', box, show);
    const edits = node('details', '', box);
    node('summary', 'Relabel the copy', edits);
    node('p', 'Nonempty fields replace labels on every matching row. Originals, provenance and romanizations stay intact.', edits);
    const changes = filters.map(key => input(edits, 'New ' + key));
    const title = input(box, 'Copy name');
    title.value = name;
    node('p', 'Both actions copy all matching rows. Library saves are permanent on this computer. Project changes need a separate Save.', box);
    const actions = node('div', '', box, 'two');
    const add = button('Add to project', actions, () => commit('copy'));
    add.className = 'primary';
    const store = button('Save to library', actions, () => commit('store'));
    let selected, offset;

    function show() {
      for (const row of selected.slice(offset, offset+25)) {
        const line = node('div', '', list);
        node('b', row.word, line);
        node('span', '  ' + fields.slice(1).filter(k => row[k]).map(k => k + ' · ' + row[k]).join(' / '), line);
      }
      offset += 25;
      more.hidden = offset >= selected.length;
    }

    function update() {
      const text = searchKey(query.value);
      selected = rows.filter(r => filters.every((k,i) => !selectors[i].value || selectors[i].value === r[k]) &&
        (!text || [r.word,r.romanization].some(s => searchKey(s).includes(text))));
      count.textContent = selected.length + ' of ' + rows.length + ' rows';
      add.disabled = store.disabled = !selected.length;
      list.replaceChildren();
      offset = 0;
      show();
    }

    async function commit(action) {
      const stored = await work(async () => {
        const labels = {};
        changes.forEach((el,i) => { if (el.value.trim()) labels[filters[i]] = el.value; });
        const payload = JSON.stringify({action, name:title.value, rows:selected.map(r => ({...r,...labels}))});
        if (new Blob([payload]).size > 4000000) throw Error('Copy exceeds 4 MB. Select fewer rows.');
        const item = await post('/library', payload);
        if (action === 'copy') attachCollection(item.name, item.rows);
        else return item;
      });
      if (stored) browse('Saved ' + stored.name + ' to the library.');
    }
    for (const field of [query,...selectors]) field.oninput = update;
    update();
  }

  $('shelf').onclick = () => browse();
  return author;
})();
