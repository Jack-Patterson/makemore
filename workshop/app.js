'use strict';
const $ = id => document.getElementById(id);
const form = $('settings'), controls = form.elements;
const books = new Map(), saved = new Map();
let batch, revision = 0;

function node(tag, text, parent, cls = '') {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  parent.append(el);
  return el;
}
function button(text, parent, action) {
  const el = node('button', text, parent);
  el.type = 'button';
  el.onclick = action;
  return el;
}
function modal(title) {
  const box = $('content');
  box.replaceChildren();
  if (title) node('h2', title, box);
  $('modal').showModal();
  $('modal').scrollTop = 0;
  return box;
}
$('close').onclick = () => $('modal').close();

async function post(path, data) {
  const response = await fetch(path, {method:'POST', headers:{'Content-Type':'application/json'},
                                      body:typeof data === 'string' ? data : JSON.stringify(data)});
  const answer = await response.json();
  if (!response.ok) throw Error(answer.error || 'Request failed');
  return answer;
}
function invalidate(edit = true) {
  if (edit) changed();
  revision++;
  $('output').hidden = true;
  $('status').textContent = 'Settings changed. Generate to refresh.';
}
form.addEventListener('invalid', e => {
  const group = e.target.closest('details');
  if (group) group.open = true;
}, true);
document.addEventListener('input', e => {
  if (e.target.form === form) invalidate();
});
function addBook(name, rows, selected, id = crypto.randomUUID().replaceAll('-', '')) {
  const line = node('div', '', $('sources'), 'source');
  const label = node('label', '', line, 'check');
  const check = node('input', '', label);
  check.type = 'checkbox';
  check.checked = selected;
  node('span', name + ' · ' + rows.length, label);
  const weight = node('input', '', line);
  Object.assign(weight, {type:'range', min:1, max:10, value:5});
  weight.setAttribute('aria-label', name + ' weight');
  const meter = node('output', '5', line);
  weight.oninput = () => meter.value = weight.value;
  books.set(name, {id, rows, check, weight, meter});
  for (const field of ['language','topic']) {
    const select = controls[field];
    const known = new Set(Array.from(select.options, o => o.value));
    for (const value of new Set(rows.map(r => r[field]))) {
      if (value && !known.has(value)) select.add(new Option(value,value));
    }
  }
}
function samplingControls() {
  $('sampling').hidden = controls.neural.value !== 'sample';
  for (const input of $('sampling').querySelectorAll('input')) {
    if ($('sampling').hidden && !input.validity.valid) input.value = input.defaultValue;
  }
}
controls.neural.onchange = samplingControls;
const ruleInputs = [...$('advanced').querySelectorAll('[data-rule]')];
function applyRules(rules = {}) {
  for (const el of ruleInputs) el.value = rules[el.dataset.rule] ?? el.defaultValue;
  $('advanced').open = Object.keys(rules).length > 0;
}
$('clearRules').onclick = () => { applyRules(); invalidate(); };
function settings() {
  const data = {sources:[]};
  const rules = {};
  for (const el of ruleInputs) {
    if (el.value !== el.defaultValue) {
      rules[el.dataset.rule] = el.type === 'number' ? el.valueAsNumber : el.value;
    }
  }
  if (Object.keys(rules).length) data.rules = rules;
  for (const el of controls) {
    if (!el.name) continue;
    data[el.name] = el.type === 'checkbox' ? el.checked :
                    el.type === 'number' ? el.valueAsNumber : el.value;
  }
  for (const [name, book] of books) {
    if (book.check.checked) data.sources.push({name, weight:+book.weight.value, rows:book.rows});
  }
  return data;
}
function download(data, backup = false, filename = 'makemore-project.json') {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([backup ? data : JSON.stringify(data,null,2)], {type:'application/json'}));
  a.download = backup ? filename : 'makemore.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
function attachCollection(name, rows) {
  if (books.has(name)) throw Error('Choose a unique collection name.');
  if (books.size >= 16) throw Error('Session limit is 16 collections.');
  const size = new Blob([JSON.stringify([...books.values()].map(b => b.rows)),JSON.stringify(rows)]).size;
  if (size > 3600000) throw Error('Collections exceed 3.6 MB. Start another project.');
  addBook(name, rows, true);
  $('modal').close();
  invalidate();
  $('status').textContent = 'Added ' + name + '. Existing filters still apply.';
}
$('add').onclick = () => {
  modal().append($('importer').content.cloneNode(true));
  const upload = $('upload');
  upload.onsubmit = async e => {
    e.preventDefault();
    const file = upload.querySelector('[type=file]').files[0];
    const data = Object.fromEntries(new FormData(upload));
    const submit = upload.querySelector('button');
    submit.disabled = true;
    try {
      if (file.size > 512000) throw Error('File exceeds 512 KB.');
      if (books.size >= 16) throw Error('Session limit is 16 collections.');
      data.text = new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      data.format = file.name.split('.').pop().toLowerCase();
      const {name, rows} = await post('/parse', data);
      if (upload.isConnected && $('modal').open) attachCollection(name, rows);
    } catch (err) {
      upload.querySelector('[role=alert]').textContent = err.message;
    } finally { submit.disabled = false; }
  };
};
$('inspect').onclick = async () => {
  const data = settings(), box = modal('Matching rows');
  const info = node('p', 'Checking filters…', box);
  try {
    const {matches} = await post('/run', {...data,inspect:true});
    if (!info.isConnected) return;
    info.textContent = 'Original spellings before accent folding. Zero-match collections contribute nothing.';
    for (const {name,rows} of data.sources) {
      const ids = matches[name];
      node('h3', name + ' · ' + ids.length + ' / ' + rows.length, box);
      let offset = 0;
      const list = node('div','',box);
      const next = button('Show more',box,show);
      function show() {
        for (const id of ids.slice(offset,offset+50)) {
          const r = rows[id], item = node('div','',list,'row');
          node('b',r.word,item);
          node('span',[r.romanization,r.language,r.topic,r.gloss,r.provenance].filter(Boolean).join(' · '),item);
        }
        offset += 50;
        next.hidden = offset >= ids.length;
      }
      show();
    }
  } catch (err) { info.textContent = err.message; }
};
function points(r) {
  return Object.values(r.hits).reduce((total, n) => total + n, 0) + ' pts';
}
function explain(r) {
  const box = modal(r.word);
  button('Author a word', box, () => authorWord(r.word)).className = 'primary';
  node('p', r.pattern + ' · ' + (r.corpus ? 'Exact source word' : 'Absent from selected collections')
       + (r.preferred ? ' · Preferred prefix' : ''), box);
  if (r.hits) {
    node('h3', 'Spelling preferences · ' + points(r), box);
    for (const [part, n] of Object.entries(r.hits)) node('p', part + ' +' + n, box);
    if (!Object.keys(r.hits).length) node('p', 'No preferred fragments matched.', box);
  }
  if (r.score !== null) node('p','MLP mean log probability including end token ' + r.score.toFixed(3),box);
  node('h3','Shared letter pairs',box);
  for (const [name,pairs] of Object.entries(r.overlaps)) {
    node('b',name,box);
    node('p',pairs.join(' · ') || 'None',box);
  }
  node('p','Overlap is spelling evidence only. A shared pair can also come from a fixed rule.',box);
}
function refresh() {
  $('saves').textContent = 'Bookmarks (' + saved.size + ')';
  $('grid').replaceChildren();
  if (!batch) return;
  for (const r of batch.words) {
    const card = node('div','',$('grid'),'card');
    button(r.word,card,() => explain(r)).className = 'word';
    const star = button(saved.has(r.word) ? '★' : '☆',card,() => {
      if (!saved.has(r.word) && saved.size >= 500) return alert('Maximum 500 bookmarks.');
      changed();
      if (saved.has(r.word)) saved.delete(r.word);
      else saved.set(r.word, {recipe:batch.recipe, candidate:r});
      refresh();
    });
    star.setAttribute('aria-label','Bookmark ' + r.word);
    star.setAttribute('aria-pressed',saved.has(r.word));
    node('small',r.pattern + (r.preferred ? ' · preferred' : '') + (r.hits ? ' · ' + points(r) : ''),card);
  }
}
$('saves').onclick = () => {
  const box = modal('Bookmarks');
  if (!saved.size) node('p','Use ☆ on a word, then save the project to keep it.',box);
  else button('Export bookmarks ↓',box,() => download([...saved.values()]));
  for (const word of saved.keys()) {
    const row = node('div','',box,'row');
    node('b',word,row);
    button('Author', row, () => authorWord(word));
    button('Use recipe',row,() => use(saved.get(word).recipe));
    button('Remove',row,() => {changed(); saved.delete(word); refresh(); row.remove();});
  }
};
$('export').onclick = () => download(batch);
$('shuffle').onclick = () => { controls.seed.value = Math.floor(Math.random()*2147483648); invalidate(); };
form.onsubmit = async e => {
  e.preventDefault();
  invalidate(false);
  const version = revision, data = settings();
  $('go').disabled = true;
  $('status').textContent = data.neural === 'sample' ? 'Training and sampling locally…' :
    data.neural ? 'Training and ranking locally…' : 'Sampling…';
  try {
    const {matches,attempts,results,training} = await post('/run',data);
    if (revision !== version) return;
    data.sources = data.sources.map(({name,weight}) => ({name,weight,matched:matches[name].length}));
    batch = {recipe:data, words:results};
    $('stats').textContent = results.length + ' words · ' + attempts + ' draws · ' +
      data.sources.map(s => s.name + ' (' + s.matched + ')').join(' + ');
    if (data.neural === 'sample') {
      batch.trainingDraws = training;
      $('stats').textContent += ' · MLP training draws with replacement · ' +
        data.sources.map(s => s.name + ' (' + (Object.hasOwn(training, s.name) ? training[s.name] : 0) + ')').join(' + ');
    }
    $('status').textContent = results.length < data.count ? 'Partial set. Try less restrictive rules or lower diversity.' : '';
    refresh();
    $('output').hidden = false;
  } catch (err) {
    if (revision === version) $('status').textContent = err.message;
  } finally { $('go').disabled = false; }
};
$('preset').onchange = () => {
  invalidate();
  form.reset();
  applyRules();
  samplingControls();
  const mode = $('preset').selectedIndex;
  for (const [name, b] of books) {
    b.check.checked = [['Coast','Dunes','Vale'],['French given names'],['Coast','Dunes']][mode].includes(name);
    b.weight.value = b.meter.value = mode === 2 && name === 'Coast' ? 9 : 5;
  }
  if (mode) controls.meaning.value = '';
  if (mode === 1) controls.prefix.value = 'Val';
  if (mode === 2) controls.pattern.value = 'CVCVCV';
  $('more').open = mode === 2;
  form.requestSubmit();
};

let active = null, dirty = false, demos;
const recipes = new Map();
function state() {
  $('projectState').textContent = (active ? active.name + ' · v' + active.revision : 'Untitled') +
    (dirty ? ' · Unsaved changes' : active ? ' · Saved' : ' · Not saved');
}
function changed() {
  dirty = true;
  state();
}
function discard() {
  return !dirty || confirm('Discard unsaved changes in the current tab?');
}
window.addEventListener('beforeunload', e => {
  if (dirty) { e.preventDefault(); e.returnValue = true; }
});
function recipe() {
  const data = settings();
  data.sources = data.sources.map(({name,weight}) => ({name,weight}));
  return data;
}
function snapshot() {
  if (!form.reportValidity()) throw Error('Check the recipe fields.');
  return {
    version:3, current:recipe(),
    collections:Array.from(books, ([name,b]) => ({name,id:b.id,rows:b.rows,weight:+b.weight.value})),
    recipes:Array.from(recipes, ([name,recipe]) => ({name,recipe})),
    bookmarks:[...saved.values()]
  };
}
function applyRecipe(data) {
  applyRules(data.rules);
  $('preset').selectedIndex = -1;
  for (const el of controls) {
    if (!el.name) continue;
    if (el.type === 'checkbox') el.checked = data[el.name];
    else el.value = data[el.name];
  }
  for (const [name,b] of books) {
    const match = data.sources.find(s => s.name === name);
    b.check.checked = !!match;
    if (match) b.weight.value = b.meter.value = match.weight;
  }
  samplingControls();
  $('more').open = true;
}
function use(data) {
  $('modal').close();
  applyRecipe(data);
  invalidate();
}
function loadProject(meta, data) {
  revision++;
  batch = null;
  books.clear();
  saved.clear();
  recipes.clear();
  $('sources').replaceChildren();
  $('output').hidden = true;
  for (const field of ['language','topic']) controls[field].replaceChildren(new Option('All',''));
  active = meta;
  if (data) {
    // Upgrade only the validated in-memory copy, after checksum verification.
    if (data.version === 1) {
      for (const r of [data.current, ...data.recipes.map(x => x.recipe), ...data.bookmarks.map(x => x.recipe)]) {
        Object.assign(r, {temperature:1, topK:0});
      }
    }
    for (const b of data.collections) {
      addBook(b.name,b.rows,false,b.id);
      const book = books.get(b.name);
      book.weight.value = book.meter.value = b.weight;
    }
    for (const r of data.recipes) recipes.set(r.name,r.recipe);
    for (const item of data.bookmarks) saved.set(item.candidate.word,item);
    applyRecipe(data.current);
    $('status').textContent = 'Generate to sample the loaded settings.';
  } else {
    for (const [name, rows] of Object.entries(demos)) addBook(name,rows,true);
    $('preset').selectedIndex = 0;
    $('preset').onchange();
  }
  refresh();
  dirty = !!data && !meta;
  state();
}

// Keep project changes serialized and prevent edits during a save or switch.
async function perform(action) {
  const main = document.querySelector('main');
  main.inert = true;
  $('saves').disabled = true;
  $('close').disabled = true;
  $('modal').oncancel = e => e.preventDefault();
  try {
    await action();
  } catch (error) {
    const box = modal('Project error');
    node('p',error.message,box).role = 'alert';
  } finally {
    main.inert = false;
    $('saves').disabled = false;
    $('close').disabled = false;
    $('modal').oncancel = null;
  }
}
function saveAs() {
  const box = modal('Save as a new project');
  node('p','All collections, including unselected rows, will be stored on this computer. No autosave.',box);
  const input = node('input','',node('label','Project name',box));
  input.maxLength = 60;
  button('Save project',box,() => {
    const name = input.value;
    $('modal').close();
    perform(() => save({name}));
  });
  input.focus();
}
async function save(target) {
  active = await post('/project',{action:'save',...target,data:snapshot()});
  dirty = false;
  state();
}
$('save').onclick = () => active ? perform(() => save(active)) : saveAs();
$('copy').onclick = saveAs;
$('new').onclick = () => { if (discard()) loadProject(null,null); };
$('open').onclick = () => perform(async () => {
  const list = await post('/project',{action:'list'});
  const box = modal('Open a local project');
  if (!list.length) node('p','No saved projects yet. Use Save to create one.',box);
  for (const item of list) {
    button(item.name + ' · v' + item.revision,box,() => {
      if (!discard()) return;
      $('modal').close();
      perform(async () => {
        const {data,...meta} = await post('/project',{action:'open',id:item.id});
        loadProject(meta,data);
      });
    }).className = 'projectChoice';
  }
});
$('backup').onclick = () => {
  if (confirm('Download all collections including raw imported rows, settings and bookmarks as plain JSON?')) {
    perform(async () => download(await post('/backup',snapshot()),true));
  }
};
$('restore').onclick = () => {
  const box = modal('Restore a backup');
  node('p','Open a version 1, 2 or 3 project JSON as an unsaved copy. Save under a new name to keep it.',box);
  const file = node('input','',node('label','Project backup',box));
  file.type = 'file';
  file.accept = '.json';
  file.onchange = () => {
    const source = file.files[0];
    if (!source) return;
    $('modal').close();
    perform(async () => {
      if (source.size > 4000000) throw Error('Backup exceeds 4 MB.');
      const raw = new TextDecoder('utf-8',{fatal:true}).decode(await source.arrayBuffer());
      const data = await post('/restore',raw);
      if (discard()) loadProject(null,data);
    });
  };
};
$('recipes').onclick = () => {
  const box = modal('Project recipes');
  node('p','Keep selections, weights, filters and rules. Save the project to persist changes.',box);
  const input = node('input','',node('label','Recipe name',box));
  input.maxLength = 60;
  const message = node('p','',box);
  message.role = 'alert';
  button('Add current recipe',box,async () => {
    const name = input.value.normalize('NFC').trim();
    if (!name || recipes.has(name) || /\p{C}/u.test(input.value) || [...name].length > 60) {
      message.textContent = 'Choose a unique plain text name up to 60 characters.';
    } else if (recipes.size >= 100) message.textContent = 'Maximum 100 recipes.';
    else if (!form.checkValidity()) message.textContent = 'Check the recipe fields.';
    else {
      const current = recipe();
      if (current.rules) {
        try { await post('/rules', current); }
        catch (err) { message.textContent = err.message; return; }
        if (!input.isConnected || !$('modal').open) return;
      }
      recipes.set(name,current);
      changed();
      $('recipes').onclick();
    }
  });
  for (const [name,data] of recipes) {
    const row = node('div','',box,'row');
    button(name,row,() => use(data)).className = 'projectChoice';
    button('Remove',row,() => { recipes.delete(name); changed(); row.remove(); });
  }
};
async function init() {
  demos = await (await fetch('/demo')).json();
  loadProject(null,null);
  $('library').disabled = false;
}
init().catch(err => $('status').textContent = err.message);
