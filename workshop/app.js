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
                                      body:JSON.stringify(data)});
  const answer = await response.json();
  if (!response.ok) throw Error(answer.error || 'Request failed');
  return answer;
}
function invalidate() {
  revision++;
  $('output').hidden = true;
  $('status').textContent = 'Settings changed. Generate to refresh.';
}
document.addEventListener('input', e => {
  if (e.target.form === form) invalidate();
});
function addBook(name, rows, selected) {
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
  books.set(name, {rows, check, weight, meter});
  for (const field of ['language','topic']) {
    const select = controls[field];
    const known = new Set(Array.from(select.options, o => o.value));
    for (const value of new Set(rows.map(r => r[field]))) {
      if (value && !known.has(value)) select.add(new Option(value,value));
    }
  }
}
function settings() {
  const data = {sources:[]};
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
function download(data) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)], {type:'application/json'}));
  a.download = 'makemore.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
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
      if (books.has(name)) throw Error('Choose a unique collection name.');
      if (!upload.isConnected || !$('modal').open) return;
      addBook(name, rows, true);
      $('modal').close();
      invalidate();
      $('status').textContent = 'Added ' + name + '. Existing filters still apply.';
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
function explain(r) {
  const box = modal(r.word);
  node('p', r.pattern + ' · ' + (r.corpus ? 'Exact source word' : 'Absent from selected collections')
       + (r.preferred ? ' · Preferred prefix' : ''), box);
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
  for (const r of batch.words) {
    const card = node('div','',$('grid'),'card');
    button(r.word,card,() => explain(r)).className = 'word';
    const star = button(saved.has(r.word) ? '★' : '☆',card,() => {
      if (saved.has(r.word)) saved.delete(r.word);
      else saved.set(r.word, {recipe:batch.recipe, candidate:r});
      refresh();
    });
    star.setAttribute('aria-label','Bookmark ' + r.word);
    star.setAttribute('aria-pressed',saved.has(r.word));
    node('small',r.pattern + (r.preferred ? ' · preferred' : ''),card);
  }
}
$('saves').onclick = () => {
  const box = modal('Bookmarks');
  if (!saved.size) node('p','Use ☆ on a word to keep it until reload.',box);
  else button('Export bookmarks ↓',box,() => download([...saved.values()]));
  for (const word of saved.keys()) {
    const row = node('div','',box,'row');
    node('b',word,row);
    button('Remove',row,() => {saved.delete(word); refresh(); row.remove();});
  }
};
$('export').onclick = () => download(batch);
$('shuffle').onclick = () => { controls.seed.value = Math.floor(Math.random()*2147483648); invalidate(); };
form.onsubmit = async e => {
  e.preventDefault();
  invalidate();
  const version = revision, data = settings();
  $('go').disabled = true;
  $('status').textContent = data.neural ? 'Training and ranking locally…' : 'Sampling…';
  try {
    const {matches,attempts,results} = await post('/run',data);
    if (revision !== version) return;
    data.sources = data.sources.map(({name,weight}) => ({name,weight,matched:matches[name].length}));
    batch = {recipe:data, words:results};
    $('stats').textContent = results.length + ' words · ' + attempts + ' draws · ' +
      data.sources.map(s => s.name + ' (' + s.matched + ')').join(' + ');
    $('status').textContent = results.length < data.count ? 'Partial set. Try less restrictive rules or lower diversity.' : '';
    refresh();
    $('output').hidden = false;
  } catch (err) {
    if (revision === version) $('status').textContent = err.message;
  } finally { $('go').disabled = false; }
};
$('preset').onchange = () => {
  form.reset();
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
async function init() {
  for (const field of ['language','topic']) controls[field].add(new Option('All',''));
  const demos = await (await fetch('/demo')).json();
  for (const [name, rows] of Object.entries(demos)) addBook(name,rows,true);
  $('preset').onchange();
}
init().catch(err => $('status').textContent = err.message);
