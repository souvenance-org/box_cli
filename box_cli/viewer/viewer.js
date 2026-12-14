/* box-cli viewer: Records, Connect (graph and List) and Data for any Box, as Souvenance shows them (Design/Home.md,
 * Design/Properties.md §4). Every view has filter, group, show and sort. Works from file:// and http(s)://: the Box
 * comes from ro-crate-preview_files/box.js beside an exported Box, from a dropped or chosen .mem, or, on a
 * website, from ?box=<url of a .mem>. Text from the Box only ever becomes text nodes and attribute values. */
(function () {
  'use strict';
  const M = window.SouvModel;
  const KINDS = ['note', 'link', 'image', 'voice_memo', 'person', 'event', 'place', 'data', 'pdf', 'sketch', 'sheet', 'record', 'file'];
  const KIND_NAMES = { voice_memo: 'voice memo' };
  const IMAGES = new Set(['jpg', 'jpeg', 'png', 'gif', 'webp', 'heic']);
  const PALETTE = ['#3b7dd8', '#e4572e', '#2e9e5b', '#7b5cd6', '#c98a1b', '#1f9e89', '#b04fb0', '#d0346b'];

  // ── DOM: elements from text, never from HTML ──────────────────────────────────────────────────────────
  function h(tag, attrs, ...children) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (k.startsWith('aria-') && typeof v === 'boolean') e.setAttribute(k, String(v));    // ARIA wants "true"/"false"
      else if (v === true) e.setAttribute(k, '');
      else if (v != null && v !== false) e.setAttribute(k, String(v));
    }
    for (const c of children.flat(Infinity)) if (c != null && c !== false) e.append(c instanceof Node ? c : String(c));
    return e;
  }
  function s(tag, attrs) {
    const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v != null) e.setAttribute(k, String(v));
    return e;
  }
  const build = (n) => (typeof n === 'string' ? document.createTextNode(n) : h(n.t, n.a, (n.c || []).map(build)));
  const kindOf = (type) => (KINDS.includes(type) ? type : 'file');
  const tint = (e, type) => { e.style.setProperty('--k', `var(--${kindOf(type)})`); return e; };
  const plural = (n, word) => `${n} ${n === 1 ? word : word.endsWith('y') ? word.slice(0, -1) + 'ies' : word + 's'}`;
  const fold = (text) => String(text == null ? '' : text).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

  let root, box, when = new Map(), standalone = false;
  const state = {
    view: 'records', item: null,
    records: { filter: '', kind: '', cls: '', group: 'kind', sort: 'name', show: { picture: true, content: true, properties: true, relations: true, fields: false } },
    connect: { form: 'list', filter: '', word: '', kind: '', group: 'word', sort: 'name', focus: null, to: '',
      show: { classes: true, notes: true, properties: true, unrelated: false, names: false }, size: 'relations', colour: 'kind' },
    data: { cls: '', filter: '', group: '', sortKey: 'title', sortDir: 1, hidden: new Set() },
  };

  // ── Arriving ─────────────────────────────────────────────────────────────────────────────────────────────
  function start() {
    root = h('div', { class: 'sv' });
    document.body.append(root);
    document.documentElement.classList.add('sv-on');
    if (window.SOUV_BOX) return load(M.embeddedSource(window.SOUV_BOX));
    standalone = true;
    const url = new URLSearchParams(location.search).get('box');
    if (url && /^https?:$/.test(location.protocol)) {
      arrive(null, `Opening ${url}…`);
      return fetch(url)
        .then((r) => { if (!r.ok) throw new Error(`${url}: ${r.status} ${r.statusText}`); return r.arrayBuffer(); })
        .then((bytes) => M.zipSource(url.split('/').pop(), bytes)).then(load).catch((e) => arrive(e));
    }
    arrive();
  }

  // Example Boxes the page offers (a website's copy names them): <link rel="box-sample" href="…/x.mem" title="…">.
  // Only over http(s), where ?box= can fetch them.
  function samples() {
    if (!/^https?:$/.test(location.protocol)) return [];
    return [...document.querySelectorAll('link[rel="box-sample"]')]
      .map((l) => ({ href: l.getAttribute('href'), title: l.getAttribute('title') || l.getAttribute('href') }));
  }

  function arrive(error, message) {
    const mem = h('input', { type: 'file', accept: '.mem,.zip,.bin', hidden: true, onchange: () => mem.files[0] && openFile(mem.files[0]) });
    const zone = h('div', { class: 'sv-drop' },
      h('h1', {}, 'Open a Box'),
      h('p', {}, 'Drop a .mem here, or choose one. Nothing leaves this computer: the Box is read in this page.'),
      h('button', { class: 'sv-pick', onclick: () => mem.click() }, 'Choose a .mem…'),
      mem,
      samples().length ? h('p', {}, 'Or try one: ', samples().map((s) =>
        h('a', { class: 'sv-pick sv-quiet', href: '?box=' + encodeURIComponent(s.href) }, s.title))) : null,
      message ? h('p', {}, message) : null,
      error ? h('p', { class: 'sv-error', role: 'alert' }, String(error.message || error)) : null);
    root.replaceChildren(zone);
    document.title = 'Open a Box · Souvenance';
  }

  function openFile(file) {
    file.arrayBuffer().then((bytes) => M.zipSource(file.name, bytes)).then(load).catch((e) => arrive(e));
  }

  // The whole window takes a dropped .mem, also once a Box is open.
  addEventListener('dragover', (e) => { if (standalone) { e.preventDefault(); root && root.querySelector('.sv-drop')?.classList.add('sv-over'); } });
  addEventListener('drop', (e) => {
    if (!standalone) return;
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (file) openFile(file);
  });

  async function load(source) {
    try {
      box = await M.open(source);
    } catch (e) {
      return standalone ? arrive(e) : root.replaceChildren(h('p', { class: 'sv-error' }, String(e.message || e)));
    }
    when = new Map(await Promise.all([...box.items.keys()].map(async (id) => [id, await box.when(id)])));
    state.item = null;
    state.data.cls = box.dataClasses()[0] || '';
    document.title = `${box.name} · Souvenance`;
    if (!location.hash) state.view = 'records';
    route();
  }

  // ── Where we are: #records/<id>, #connect, #data/<class>, and #<id> alone: a thing's web name ───────────────────────────────────────────────────
  function go(view, id) {
    const hash = '#' + view + (id ? '/' + id : '');
    if (location.hash === hash) route(); else location.hash = hash;
  }
  addEventListener('hashchange', () => box && route());
  function route() {
    let [view, id] = location.hash.slice(1).split('/');
    if (box.items.has(view.toUpperCase())) [view, id] = ['records', view.toUpperCase()];
    state.view = ['records', 'connect', 'data'].includes(view) ? view : 'records';
    if (state.view === 'records' && id && box.items.has(id)) state.item = id;
    if (state.view === 'data' && id && box.items.has(id)) state.data.cls = id;
    if (state.view === 'connect' && (id === 'list' || id === 'graph')) state.connect.form = id;
    render();
  }

  function render() {
    const words = [...box.rows.values()].filter((r) => !('value' in r)).length;
    const facts = [plural(box.items.size, 'item'), plural(box.relations.length, 'relation'), plural(words, 'word'),
      plural(box.rows.size - words, 'property')];
    if (box.memory.madeBy) facts.push(`by ${box.memory.madeBy}`);
    if (box.memory.exportedAt) facts.push(String(box.memory.exportedAt).slice(0, 10));
    const license = box.memory.license ? M.link(box.memory.license, ['license']) : null;
    const top = h('header', { class: 'sv-top' },
      h('h1', {}, box.name),
      h('span', { class: 'sv-facts' }, facts.join(' · '),
        box.memory.license ? [' · ', license ? build(license) : String(box.memory.license)] : null),
      standalone ? h('button', { class: 'sv-chip', style: null, onclick: () => { box = null; arrive(); } }, 'Open another Box') : null);
    const tab = (view, label, count) => h('button', { role: 'tab', 'aria-selected': state.view === view, onclick: () => go(view, view === 'records' ? state.item : view === 'data' ? state.data.cls : state.connect.form) },
      label, count != null ? h('span', { class: 'sv-count' }, count) : null);
    const tabs = h('nav', { class: 'sv-tabs', role: 'tablist' },
      tab('records', 'Records', box.items.size), tab('connect', 'Connect', box.relations.length), tab('data', 'Data', box.dataClasses().length));
    const view = { records, connect, data }[state.view]();
    root.replaceChildren(top, tabs, ...view);
  }

  // ── Options: filter, group, show, sort ─────────────────────────────────────────────────────────────────────
  function search(value, set, label) {
    const input = h('input', { type: 'search', placeholder: label || 'Filter', 'aria-label': label || 'Filter', value });
    input.addEventListener('input', () => { set(input.value); rerender(input); });
    return input;
  }
  function choose(label, value, options, set) {
    const select = h('select', { 'aria-label': label, onchange: () => { set(select.value); render(); } },
      options.map(([v, text]) => h('option', { value: v, selected: v === value }, text)));
    return h('label', {}, label, select);
  }
  function shows(show, labels) {
    return h('span', { class: 'sv-shows', role: 'group', 'aria-label': 'Show' }, h('span', {}, 'Show'),
      Object.entries(labels).map(([key, text]) => h('button', { class: 'sv-chip', 'aria-pressed': !!show[key], onclick: () => { show[key] = !show[key]; render(); } }, text)));
  }
  function segment(label, value, options, set) {
    return h('span', { class: 'sv-seg', role: 'group', 'aria-label': label },
      options.map(([v, text]) => h('button', { 'aria-pressed': v === value, onclick: () => { set(v); render(); } }, text)));
  }
  // Typing filters at once and keeps the caret where it was.
  function rerender(input) {
    const at = input.selectionStart, label = input.getAttribute('aria-label');
    render();
    const again = root.querySelector(`input[aria-label="${CSS.escape(label)}"]`);
    if (again) { again.focus(); again.setSelectionRange(at, at); }
  }
  const sep = () => h('span', { class: 'sv-sep' });
  const kindOptions = () => [['', 'All kinds'], ...[...new Set([...box.items.values()].map((it) => it.meta.type))].sort().map((k) => [k, KIND_NAMES[k] || k])];
  const classOptions = () => [['', 'All classes'], ...[...box.classes].sort((a, b) => box.title(a).localeCompare(box.title(b))).map((c) => [c, box.title(c)])];
  const matches = (it, filter) => !filter || fold([it.meta.title, it.meta.note, ...(it.meta.tags || []),
    ...Object.entries(it.meta.properties || {}).flat()].join(' ')).includes(fold(filter));
  const byName = (a, b) => a.meta.title.localeCompare(b.meta.title, undefined, { numeric: true, sensitivity: 'base' });
  const sorter = (how) => (a, b) => (how === 'date' ? String(when.get(a.id)).localeCompare(String(when.get(b.id))) || byName(a, b)
    : how === 'kind' ? a.meta.type.localeCompare(b.meta.type) || byName(a, b) : byName(a, b));
  const itemButton = (id) => box.items.has(id)
    ? tint(h('button', { class: 'sv-item', onclick: () => go('records', id) }, box.title(id)), box.items.get(id).meta.type)
    : h('span', {}, id);
  const kindLabel = (type) => tint(h('span', { class: 'sv-kind' }, h('span', { class: 'sv-dot' }), KIND_NAMES[type] || type), type);
  const unitOf = (name) => (box.byLabel.get(name) || {}).unit || '';
  const shown = (value, name) => {
    const text = typeof value === 'boolean' ? (value ? 'Yes' : 'No') : typeof value === 'number' ? value.toLocaleString()
      : Array.isArray(value) ? value.join(', ') : String(value);
    return unitOf(name) ? `${text} ${unitOf(name)}` : text;
  };

  // ── Records: one by one ────────────────────────────────────────────────────────────────────────────────
  function records() {
    const o = state.records;
    const list = [...box.items.values()]
      .filter((it) => (!o.kind || it.meta.type === o.kind) && (!o.cls || box.classesOf(it.id).has(o.cls)) && matches(it, o.filter))
      .sort(sorter(o.sort));
    if (!state.item || !box.items.has(state.item)) state.item = (list[0] || [...box.items.values()][0] || {}).id || null;
    const bar = h('div', { class: 'sv-bar' },
      search(o.filter, (v) => { o.filter = v; }, 'Filter records'),
      choose('Kind', o.kind, kindOptions(), (v) => { o.kind = v; }),
      box.classes.size ? choose('Class', o.cls, classOptions(), (v) => { o.cls = v; }) : null, sep(),
      choose('Group', o.group, [['none', 'None'], ['kind', 'Kind'], ['class', 'Class']], (v) => { o.group = v; }),
      choose('Sort', o.sort, [['name', 'Name'], ['date', 'Date'], ['kind', 'Kind']], (v) => { o.sort = v; }), sep(),
      shows(o.show, { picture: 'Picture', content: 'Content', properties: 'Properties', relations: 'Relations', fields: 'Fields' }),
      h('span', { class: 'sv-shown' }, `${list.length} of ${box.items.size}`));

    const groups = new Map();
    for (const it of list) {
      const classes = [...(box.isA.get(it.id) || [])].filter((c) => box.items.has(c)).map((c) => box.title(c)).sort();
      const key = o.group === 'kind' ? KIND_NAMES[it.meta.type] || it.meta.type : o.group === 'class' ? classes[0] || 'No class' : '';
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(it);
    }
    const order = [...groups.keys()].sort((a, b) => (a === 'No class') - (b === 'No class') || a.localeCompare(b));
    const aside = h('nav', { class: 'sv-list', 'aria-label': 'Records' },
      order.map((k) => [k ? h('h3', {}, k) : null, groups.get(k).map((it) => tint(h('button', {
        'aria-current': it.id === state.item, onclick: () => go('records', it.id),
      }, h('span', { class: 'sv-dot' }), it.meta.title), it.meta.type))]),
      list.length ? null : h('p', { class: 'sv-empty', style: null }, 'No record matches.'));
    const at = list.findIndex((it) => it.id === state.item);
    return [bar, h('div', { class: 'sv-records' }, aside, state.item ? card(box.items.get(state.item), list, at) : h('div'))];
  }

  function card(it, list, at) {
    const o = state.records.show, meta = it.meta;
    const step = (by) => { const next = list[(at + by + list.length) % list.length]; if (next) go('records', next.id); };
    const nav = h('div', { class: 'sv-nav' },
      h('button', { onclick: () => step(-1), 'aria-label': 'Previous record', disabled: !list.length }, '‹'),
      at >= 0 ? `${at + 1} of ${list.length}` : 'not in the list',
      h('button', { onclick: () => step(1), 'aria-label': 'Next record', disabled: !list.length }, '›'),
      h('span', { class: 'sv-meta' }, '← → to leaf'));
    const stars = Number.isInteger(meta.stars) && meta.stars > 0 && meta.stars <= 5 ? h('span', { class: 'sv-stars', 'aria-label': `${meta.stars} stars` }, '★'.repeat(meta.stars)) : null;
    const classes = [...(box.isA.get(it.id) || [])].filter((c) => box.items.has(c));
    const parts = [nav, kindLabel(meta.type), h('h2', {}, meta.title, stars)];
    if (classes.length) parts.push(h('div', { class: 'sv-classes' }, h('span', { class: 'sv-meta' }, 'is a'),
      classes.map((c) => h('button', { onclick: () => (box.dataClasses().includes(c) ? go('data', c) : go('records', c)) }, box.title(c)))));
    if (meta.note) parts.push(h('p', { class: 'sv-note' }, meta.note));
    const picture = box.items.get(M.uid((meta.picture || {}).item));
    if (o.picture && picture && picture.meta.type === 'image' && picture.id !== it.id) {
      const img = h('img', { alt: picture.meta.title, loading: 'lazy' });
      Promise.resolve(box.url(picture.path)).then((src) => { img.src = src; });
      parts.push(h('p', { class: 'sv-picture' }, img));
    }
    if (o.content) {
      const holder = h('div', { class: 'sv-body' });
      content(it).then((node) => node && holder.replaceChildren(node)).catch(() => {});
      parts.push(holder);
    }
    const props = Object.entries(meta.properties || {});
    if (o.properties && props.length) {
      parts.push(h('h3', { class: 'sv-section' }, 'Properties'),
        h('table', { class: 'sv-props' }, props.map(([name, value]) => h('tr', {}, h('th', { scope: 'row' }, name), h('td', {}, shown(value, name))))));
    }
    if (o.relations) {
      const lines = [];
      for (const r of box.relations) {
        const ends = [M.uid(r.from), M.uid(r.to)];
        for (const backwards of [false, true]) {
          if (ends[backwards ? 1 : 0] !== it.id) continue;
          const other = ends[backwards ? 0 : 1];
          lines.push(h('li', {}, h('span', { class: 'sv-word' }, box.reading(r, backwards)), ' ', other ? itemButton(other) : null,
            r.note ? h('div', { class: 'sv-meta' }, r.note) : null,
            r.properties ? h('div', { class: 'sv-meta' }, Object.entries(r.properties).map(([n, v]) => `${n}: ${shown(v, n)}`).join(' · ')) : null));
        }
      }
      if (lines.length) parts.push(h('h3', { class: 'sv-section' }, plural(lines.length, 'relation')), h('ul', { class: 'sv-sentences' }, lines));
    }
    if (o.fields) {
      const rest = Object.fromEntries(Object.entries(meta).filter(([k]) => !['id', 'type', 'title', 'note', 'properties'].includes(k)));
      parts.push(h('h3', { class: 'sv-section' }, 'Fields'), h('pre', { class: 'sv-fields' }, JSON.stringify(rest, null, 2)));
    }
    if (!M.STUBS.some((stub) => it.path.endsWith(stub))) {
      const a = h('a', { class: 'sv-meta', target: '_blank', rel: 'noopener' }, it.path);
      Promise.resolve(box.url(it.path)).then((href) => { a.href = href; });
      parts.push(h('p', {}, a));
    }
    return h('article', { class: 'sv-card', 'aria-label': meta.title }, parts);
  }

  /** The item's own content, by what its file is (as box-cli's static preview shows it). */
  async function content(it) {
    const ext = M.extension(it.path), type = it.meta.type;
    if ((type === 'image' || type === 'sketch') && IMAGES.has(ext)) {
      return h('img', { src: await box.url(it.path), alt: it.meta.title, loading: 'lazy' });
    }
    const text = await box.text(it.path);
    if (type === 'link') {
      const url = M.linkURL(it.meta, text);
      const a = url && M.link(url, [url]);
      return a ? h('p', {}, build(a)) : null;
    }
    if (text == null) return null;
    if (type === 'event' && ext === 'ics') {
      const [start, end] = M.icsDates(text);
      return start ? h('p', { class: 'sv-meta' }, [start, end].filter(Boolean).join(' – ')) : null;
    }
    const nodes = ext === 'md' || ext === 'markdown' ? M.markdown(text)
      : ext === 'rtf' ? (() => { try { return M.rtf(text); } catch (e) { return [{ t: 'p', c: [text] }]; } })()
        : ext === 'txt' ? text.split(/\n\s*\n/).filter((p) => p.trim()).map((p) => ({ t: 'p', c: [p.trim()] }))
          : null;
    if (nodes) {
      // The file's own title line would say the heading twice.
      if (nodes[0] && /^h\d$/.test(nodes[0].t) && (nodes[0].c || []).join('') === it.meta.title) nodes.shift();
      return h('div', {}, nodes.map(build));
    }
    if (ext === 'csv' || ext === 'tsv') {
      const rows = M.csv(text, M.separator(ext, text));
      if (!rows.length) return null;
      return h('table', { class: 'sv-plain' }, h('thead', {}, h('tr', {}, rows[0].map((c) => h('th', {}, c)))),
        h('tbody', {}, rows.slice(1, 501).map((r) => h('tr', {}, r.map((c) => h('td', {}, c))))));
    }
    return null;
  }

  addEventListener('keydown', (e) => {
    if (!box || state.view !== 'records' || /^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName) || e.metaKey || e.ctrlKey || e.altKey) return;
    const button = e.key === 'ArrowRight' ? 'Next record' : e.key === 'ArrowLeft' ? 'Previous record' : null;
    if (button) { e.preventDefault(); root.querySelector(`button[aria-label="${button}"]`)?.click(); }
  });

  // ── Connect: the List and the graph ───────────────────────────────────────────────────────────────────────
  function connected() {
    const o = state.connect;
    return box.sentences().filter((x) => (o.show.classes || !box.isClassRelation(x.r))
      && (!o.word || x.word.key === o.word)
      && (!o.kind || box.items.get(x.from).meta.type === o.kind || box.items.get(x.to).meta.type === o.kind)
      && (!o.filter || fold([box.title(x.from), box.title(x.to), x.word.label, box.reading(x.r, true), x.r.note].join(' ')).includes(fold(o.filter))));
  }

  function connect() {
    const o = state.connect;
    const all = box.sentences();
    const words = new Map(all.map((x) => [x.word.key, x.word]));
    const wordOptions = [['', 'All words'], ...[...words.values()].sort((a, b) => (b.custom - a.custom) || a.label.localeCompare(b.label)).map((w) => [w.key, `${w.emoji ? w.emoji + ' ' : ''}${w.label}`])];
    const list = connected();
    const bar = h('div', { class: 'sv-bar' },
      segment('View', o.form, [['list', 'List'], ['graph', 'Graph']], (v) => { o.form = v; history.replaceState(null, '', '#connect/' + v); }), sep(),
      search(o.filter, (v) => { o.filter = v; }, 'Filter relations'),
      choose('Word', o.word, wordOptions, (v) => { o.word = v; }),
      choose('Kind', o.kind, kindOptions(), (v) => { o.kind = v; }), sep(),
      o.form === 'list'
        ? [choose('Group', o.group, [['word', 'Relation'], ['subject', 'Subject'], ['object', 'Object']], (v) => { o.group = v; }),
          choose('Sort', o.sort, [['name', 'Name'], ['date', 'Date'], ['kind', 'Kind']], (v) => { o.sort = v; }), sep(),
          shows(o.show, { classes: 'Is a', notes: 'Notes', properties: 'Values', unrelated: 'Not related yet' })]
        : [choose('Size', o.size, [['relations', 'By relations'], ['same', 'All the same'], ...numberProperties().map((p) => ['p:' + p, `By ${p}`])], (v) => { o.size = v; }),
          choose('Colour', o.colour, [['kind', 'By kind'], ...colourProperties().map((p) => ['p:' + p, `By ${p}`])], (v) => { o.colour = v; }), sep(),
          shows(o.show, { classes: 'Is a', names: 'Names', unrelated: 'Not related yet' })],
      h('span', { class: 'sv-shown' }, `${list.length} of ${all.length}`));
    return [bar, o.form === 'list' ? triples(list) : graph(list)];
  }

  function triples(list) {
    const o = state.connect;
    const date = (x) => String(x.r.created || '');
    const rows = list.map((x) => (o.group === 'object'
      ? { x, sub: x.to, verb: box.reading(x.r, true), obj: x.from }
      : { x, sub: x.from, verb: box.reading(x.r, false), obj: x.to }));
    const sort = o.sort === 'date' ? (a, b) => date(a.x).localeCompare(date(b.x))
      : o.sort === 'kind' ? (a, b) => box.items.get(a.sub).meta.type.localeCompare(box.items.get(b.sub).meta.type)
        : () => 0;
    const name = (a, b) => box.title(a.sub).localeCompare(box.title(b.sub), undefined, { numeric: true }) || box.title(a.obj).localeCompare(box.title(b.obj), undefined, { numeric: true });
    const groups = new Map();
    for (const row of rows) {
      const key = o.group === 'word' ? row.x.word.key : '';
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(row);
    }
    const words = [...groups.keys()].map((k) => (k ? rows.find((r) => r.x.word.key === k).x.word : null));
    words.sort((a, b) => (a && b ? (b.custom - a.custom) || a.label.localeCompare(b.label) : 0));
    const body = [];
    for (const word of words) {
      const group = groups.get(word ? word.key : '').sort((a, b) => sort(a, b) || name(a, b));
      if (word) {
        const row = box.rows.get(word.key);
        const def = row ? [row.inverse ? `reads back as “${row.inverse}”` : null,
          row.domain || row.range ? `${row.domain ? box.title(M.uid(row.domain)) : 'anything'} → ${row.range ? box.title(M.uid(row.range)) : 'anything'}` : null].filter(Boolean).join(' · ') : '';
        body.push(h('tr', {}, h('td', { colspan: 3, class: 'sv-group' }, word.emoji ? word.emoji + ' ' : '', word.label,
          h('span', { class: 'sv-n' }, group.length), def ? h('span', { class: 'sv-def' }, def) : null)));
      }
      let previous = null;
      for (const row of group) {
        const extra = [o.show.notes && row.x.r.note ? row.x.r.note : null,
          o.show.properties && row.x.r.properties ? Object.entries(row.x.r.properties).map(([n, v]) => `${n}: ${shown(v, n)}`).join(' · ') : null].filter(Boolean);
        body.push(h('tr', { class: row.sub === previous ? 'sv-cont' : null },
          h('td', { class: 'sv-sub' }, itemButton(row.sub)),
          h('td', { class: 'sv-verb' }, row.verb, extra.map((t) => h('div', { class: 'sv-meta' }, t))),
          h('td', {}, itemButton(row.obj))));
        previous = row.sub;
      }
    }
    if (o.show.unrelated) {
      const related = new Set(box.sentences().flatMap((x) => [x.from, x.to]));
      const loose = [...box.items.values()].filter((it) => !related.has(it.id) && (!o.kind || it.meta.type === o.kind)).sort(byName);
      if (loose.length) {
        body.push(h('tr', {}, h('td', { colspan: 3, class: 'sv-group' }, 'Not related yet', h('span', { class: 'sv-n' }, loose.length))));
        loose.forEach((it) => body.push(h('tr', {}, h('td', { class: 'sv-sub' }, itemButton(it.id)), h('td', { class: 'sv-verb' }, '—'), h('td'))));
      }
    }
    return h('div', { class: 'sv-connect' }, body.length ? h('table', { class: 'sv-triples' }, h('tbody', {}, body)) : h('p', { class: 'sv-empty' }, 'No relation matches.'));
  }

  const numberProperties = () => [...box.byLabel.values()].filter((r) => r.value === 'number' || r.value === 'integer').map((r) => r.label);
  const colourProperties = () => [...box.byLabel.values()].filter((r) => r.value === 'yes_no' || r.value === 'text').map((r) => r.label);

  // A spring layout, made once per set of things and links, the same every time for the same Box.
  const layouts = new Map();
  function layout(ids, links) {
    const key = ids.join(',') + '|' + links.map((l) => l.join('>')).join(',');
    if (layouts.has(key)) return layouts.get(key);
    const n = ids.length, index = new Map(ids.map((id, i) => [id, i]));
    const x = ids.map((_, i) => 300 * Math.cos((2 * Math.PI * i) / n)), y = ids.map((_, i) => 300 * Math.sin((2 * Math.PI * i) / n));
    const edges = links.map(([a, b]) => [index.get(a), index.get(b)]);
    const rounds = n > 400 ? 80 : 300;
    for (let round = 0; round < rounds; round++) {
      const heat = 1 - round / rounds, fx = new Float64Array(n), fy = new Float64Array(n);
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const dx = x[i] - x[j], dy = y[i] - y[j], d2 = Math.max(dx * dx + dy * dy, 25), f = 9000 / d2;
          fx[i] += dx * f / Math.sqrt(d2); fy[i] += dy * f / Math.sqrt(d2); fx[j] -= dx * f / Math.sqrt(d2); fy[j] -= dy * f / Math.sqrt(d2);
        }
      }
      for (const [a, b] of edges) {
        const dx = x[b] - x[a], dy = y[b] - y[a], d = Math.max(Math.hypot(dx, dy), 1), f = (d - 90) * 0.06;
        fx[a] += dx / d * f; fy[a] += dy / d * f; fx[b] -= dx / d * f; fy[b] -= dy / d * f;
      }
      for (let i = 0; i < n; i++) {
        fx[i] -= x[i] * 0.012; fy[i] -= y[i] * 0.012;
        const step = Math.hypot(fx[i], fy[i]), cap = 30 * heat + 1;
        x[i] += step > cap ? fx[i] / step * cap : fx[i]; y[i] += step > cap ? fy[i] / step * cap : fy[i];
      }
    }
    const at = new Map(ids.map((id, i) => [id, [x[i], y[i]]]));
    layouts.set(key, at);
    return at;
  }

  function graph(list) {
    const o = state.connect;
    const ids = new Set(list.flatMap((x) => [x.from, x.to]));
    if (o.show.unrelated) {
      const related = new Set(box.sentences().flatMap((x) => [x.from, x.to]));
      box.items.forEach((it) => { if (!related.has(it.id) && (!o.kind || it.meta.type === o.kind)) ids.add(it.id); });
    }
    const nodes = [...ids].sort();
    if (!nodes.length) return h('div', { class: 'sv-connect' }, h('p', { class: 'sv-empty' }, 'No relation matches.'));
    const at = layout(nodes, list.map((x) => [x.from, x.to]));
    const degree = new Map(nodes.map((id) => [id, 0]));
    list.forEach((x) => { degree.set(x.from, degree.get(x.from) + 1); degree.set(x.to, degree.get(x.to) + 1); });

    // Size and colour, as Connect's View Options have them.
    let radius = (id) => 5 + 2.2 * Math.sqrt(degree.get(id));
    if (o.size === 'same') radius = () => 7;
    else if (o.size.startsWith('p:')) {
      const name = o.size.slice(2), values = nodes.map((id) => (box.items.get(id).meta.properties || {})[name]).filter((v) => typeof v === 'number');
      const lo = Math.min(...values), hi = Math.max(...values);
      radius = (id) => { const v = (box.items.get(id).meta.properties || {})[name]; return typeof v === 'number' && hi > lo ? 6 + 10 * (v - lo) / (hi - lo) : 6; };
    }
    let colour = (id) => `var(--${kindOf(box.items.get(id).meta.type)})`, legend = [...new Set(nodes.map((id) => box.items.get(id).meta.type))].sort().map((k) => [`var(--${kindOf(k)})`, KIND_NAMES[k] || k]);
    if (o.colour.startsWith('p:')) {
      const name = o.colour.slice(2), value = (id) => (box.items.get(id).meta.properties || {})[name];
      const counts = new Map();
      nodes.forEach((id) => { const v = value(id); if (typeof v === 'string') counts.set(v, (counts.get(v) || 0) + 1); });
      const common = [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, PALETTE.length).map(([v]) => v);
      colour = (id) => { const v = value(id); return v === true ? 'var(--good)' : v === false ? '#e8912d' : common.includes(v) ? PALETTE[common.indexOf(v)] : 'var(--muted)'; };
      legend = [['var(--good)', 'Yes'], ['#e8912d', 'No']].filter(() => nodes.some((id) => typeof value(id) === 'boolean'))
        .concat(common.map((v, i) => [PALETTE[i], v]), [['var(--muted)', counts.size > common.length ? 'Other' : 'None']]);
    }

    const xs = nodes.map((id) => at.get(id)[0]), ys = nodes.map((id) => at.get(id)[1]);
    let view = [Math.min(...xs) - 60, Math.min(...ys) - 40, Math.max(...xs) - Math.min(...xs) + 120, Math.max(...ys) - Math.min(...ys) + 80];
    const svgRoot = s('svg', { viewBox: view.join(' '), role: 'img', 'aria-label': `${nodes.length} things and ${list.length} relations` });
    const focus = o.focus && ids.has(o.focus) ? o.focus : null;
    const near = new Set(focus ? [focus, ...list.filter((x) => x.from === focus || x.to === focus).flatMap((x) => [x.from, x.to])] : []);
    const chain = focus && o.to && ids.has(o.to) ? box.path(focus, o.to, o.show.classes) : null;
    const onChain = new Set(chain ? [focus, ...chain.map((c) => c.id)] : []);
    const chainLinks = new Set(chain ? chain.map((c) => M.uid(c.r.id)) : []);
    const lit = (id) => !focus || (chain ? onChain.has(id) : near.has(id));
    for (const x of list) {
      const [x1, y1] = at.get(x.from), [x2, y2] = at.get(x.to);
      const line = s('line', { x1, y1, x2, y2, class: 'sv-edge' + (x.word.custom ? ' sv-custom' : '') });
      if (focus && !(chain ? chainLinks.has(x.id) : x.from === focus || x.to === focus)) line.classList.add('sv-faded');
      if (chainLinks.has(x.id)) { line.style.stroke = 'var(--accent)'; line.style.strokeWidth = '3'; }
      line.append(s('title'));
      line.lastChild.textContent = `${box.title(x.from)} ${box.reading(x.r, false)} ${box.title(x.to)}`;
      svgRoot.append(line);
    }
    for (const id of nodes) {
      const [cx, cy] = at.get(id), r = radius(id);
      const g = s('g', { class: 'sv-node' + (id === focus ? ' sv-focus' : '') + (lit(id) ? '' : ' sv-faded'), tabindex: 0, role: 'button', 'aria-label': box.title(id) });
      const circle = s('circle', { cx, cy, r });
      circle.style.fill = colour(id);
      g.append(circle);
      if (o.show.names || id === focus || (focus && lit(id))) {
        const label = s('text', { x: cx + r + 4, y: cy + 4 });
        label.textContent = box.title(id);
        g.append(label);
      }
      g.addEventListener('click', (e) => { e.stopPropagation(); o.focus = o.focus === id ? null : id; o.to = ''; render(); });
      g.addEventListener('dblclick', () => go('records', id));
      g.addEventListener('keydown', (e) => { if (e.key === 'Enter') go('records', id); if (e.key === ' ') { e.preventDefault(); o.focus = id; render(); } });
      svgRoot.append(g);
    }
    // Drag to move about, wheel or pinch to zoom.
    let drag = null;
    svgRoot.addEventListener('pointerdown', (e) => { drag = { x: e.clientX, y: e.clientY, view: [...view], moved: false }; svgRoot.setPointerCapture(e.pointerId); });
    svgRoot.addEventListener('pointermove', (e) => {
      if (!drag) return;
      const scale = view[2] / svgRoot.clientWidth;
      if (Math.abs(e.clientX - drag.x) + Math.abs(e.clientY - drag.y) > 3) drag.moved = true;
      view = [drag.view[0] - (e.clientX - drag.x) * scale, drag.view[1] - (e.clientY - drag.y) * scale, view[2], view[3]];
      svgRoot.setAttribute('viewBox', view.join(' '));
    });
    svgRoot.addEventListener('pointerup', (e) => {
      const target = !drag || drag.moved ? null : document.elementFromPoint(e.clientX, e.clientY);
      drag = null;
      if (target === svgRoot && o.focus) { o.focus = null; o.to = ''; render(); }
    });
    svgRoot.addEventListener('wheel', (e) => {
      e.preventDefault();
      const k = Math.exp(e.deltaY * 0.0015), box2 = svgRoot.getBoundingClientRect();
      const px = view[0] + (e.clientX - box2.left) / box2.width * view[2], py = view[1] + (e.clientY - box2.top) / box2.height * view[3];
      view = [px - (px - view[0]) * k, py - (py - view[1]) * k, view[2] * k, view[3] * k];
      svgRoot.setAttribute('viewBox', view.join(' '));
    }, { passive: false });

    const side = h('aside', { class: 'sv-side' });
    if (focus) {
      const it = box.items.get(focus);
      side.append(kindLabel(it.meta.type), h('h3', {}, it.meta.title),
        h('button', { class: 'sv-chip', onclick: () => go('records', focus) }, 'Open the record'),
        h('h4', { class: 'sv-section' }, 'Path to'),
        h('select', { 'aria-label': 'Path to', onchange: (e) => { o.to = e.target.value; render(); } },
          h('option', { value: '' }, 'Choose a thing…'),
          nodes.filter((id) => id !== focus).sort((a, b) => box.title(a).localeCompare(box.title(b))).map((id) => h('option', { value: id, selected: id === o.to }, box.title(id)))));
      if (o.to) {
        side.append(chain
          ? h('ol', { class: 'sv-sentences' }, chain.map((c, i) => h('li', {}, i === 0 ? [itemButton(focus), ' '] : null,
            h('span', { class: 'sv-word' }, box.reading(c.r, c.backwards)), ' ', itemButton(c.id))))
          : h('p', { class: 'sv-empty' }, o.show.classes ? 'No path.' : 'No path, not counting “is a”.'));
      }
      const mine = list.filter((x) => x.from === focus || x.to === focus);
      side.append(h('h4', { class: 'sv-section' }, plural(mine.length, 'relation')),
        h('ul', { class: 'sv-sentences' }, mine.map((x) => {
          const backwards = x.to === focus;
          return h('li', {}, h('span', { class: 'sv-word' }, box.reading(x.r, backwards)), ' ', itemButton(backwards ? x.from : x.to));
        })));
    } else {
      side.append(h('p', { class: 'sv-meta' }, 'Click a thing to see what it is related to, and the path from it to another. Double-click opens its record. Drag to move about; scroll to zoom.'));
    }
    side.append(h('div', { class: 'sv-legend' }, legend.map(([c, label]) => {
      const dot = h('span', { class: 'sv-dot' });
      dot.style.background = c;
      return h('span', {}, dot, label);
    })));
    return h('div', { class: 'sv-graph' }, svgRoot, side);
  }

  // ── Data: a class's members, its properties as columns ───────────────────────────────────────────────────
  function data() {
    const o = state.data, classes = box.dataClasses();
    if (!classes.length) {
      return [h('div', { class: 'sv-data' }, h('p', { class: 'sv-empty' }, 'This Box has no class with properties. In Souvenance, give a class a property in Relations & Properties, and its members become the rows of a table here.'))];
    }
    if (!classes.includes(o.cls)) o.cls = classes[0];
    const table = box.table(o.cls);
    const columns = table.columns.filter((c) => !o.hidden.has(c.key));
    const value = (row, key) => (key === 'title' ? row.title : row.cells[key]);
    const empty = (v) => v == null || v === '' || (Array.isArray(v) && !v.length);
    const comparable = (v) => (Array.isArray(v) ? v.map((id) => box.title(id)).join(', ') : v);
    let rows = table.rows.filter((row) => !o.filter || fold([row.title, ...Object.values(row.cells).map(comparable)].join(' ')).includes(fold(o.filter)));
    rows.sort((a, b) => {
      const x = comparable(value(a, o.sortKey)), y = comparable(value(b, o.sortKey));
      if (empty(x) || empty(y)) return empty(x) - empty(y);     // empty cells stay last either way
      const order = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true });
      return order * o.sortDir || a.title.localeCompare(b.title);
    });
    const groupable = table.columns.filter((c) => c.kind === 'text' || c.kind === 'yes_no' || c.kind === 'relation');
    const bar = h('div', { class: 'sv-bar' },
      choose('Class', o.cls, classes.map((c) => [c, box.title(c)]), (v) => { o.cls = v; o.group = ''; o.sortKey = 'title'; location.hash = '#data/' + v; }),
      search(o.filter, (v) => { o.filter = v; }, 'Filter rows'), sep(),
      choose('Group', o.group, [['', 'None'], ...groupable.map((c) => [c.key, c.label])], (v) => { o.group = v; }),
      choose('Sort', o.sortKey, [['title', 'Name'], ...table.columns.map((c) => [c.key, c.label])], (v) => { o.sortKey = v; }),
      segment('Order', o.sortDir, [[1, '↑'], [-1, '↓']], (v) => { o.sortDir = v; }), sep(),
      h('span', { class: 'sv-shows', role: 'group', 'aria-label': 'Show columns' }, h('span', {}, 'Show'),
        table.columns.map((c) => h('button', { class: 'sv-chip', 'aria-pressed': !o.hidden.has(c.key), onclick: () => { o.hidden.has(c.key) ? o.hidden.delete(c.key) : o.hidden.add(c.key); render(); } }, c.label))),
      h('span', { class: 'sv-shown' }, `${rows.length} of ${table.rows.length}`));

    const max = new Map(columns.filter((c) => c.kind === 'number' || c.kind === 'integer').map((c) => [c.key, Math.max(0, ...table.rows.map((r) => r.cells[c.key]).filter((v) => typeof v === 'number'))]));
    const header = (key, label, unit) => h('th', {
      scope: 'col', tabindex: 0, 'aria-sort': o.sortKey === key ? (o.sortDir > 0 ? 'ascending' : 'descending') : null,
      onclick: () => { if (o.sortKey === key) o.sortDir = -o.sortDir; else { o.sortKey = key; o.sortDir = 1; } render(); },
      onkeydown: (e) => { if (e.key === 'Enter') e.target.click(); },
    }, label, unit ? h('span', { class: 'sv-unit' }, ` (${unit})`) : null);
    const cell = (row, c) => {
      const v = row.cells[c.key];
      if (empty(v)) return h('td', { class: c.required ? 'sv-missing' : null }, c.required ? 'missing' : '');
      if (c.kind === 'relation') return h('td', {}, v.map((id, i) => [i ? ', ' : null, itemButton(id)]));
      if (typeof v === 'number') {
        const td = h('td', { class: 'sv-num' }, v.toLocaleString());
        if (max.get(c.key) > 0 && v > 0) { const fill = h('span', { class: 'sv-bar-fill' }); fill.style.width = `${(100 * v) / max.get(c.key)}%`; td.append(fill); }
        return td;
      }
      return h('td', {}, typeof v === 'boolean' ? (v ? 'Yes' : 'No') : Array.isArray(v) ? v.join(', ') : String(v));
    };
    const body = [];
    const groupColumn = table.columns.find((c) => c.key === o.group);
    const groupOf = (row) => { const v = comparable(row.cells[o.group]); return empty(v) ? '—' : typeof v === 'boolean' ? (v ? 'Yes' : 'No') : String(v); };
    const keys = groupColumn ? [...new Set(rows.map(groupOf))].sort((a, b) => (a === '—') - (b === '—') || a.localeCompare(b)) : [''];
    for (const key of keys) {
      const group = groupColumn ? rows.filter((r) => groupOf(r) === key) : rows;
      if (groupColumn) body.push(h('tr', { class: 'sv-group' }, h('td', { colspan: columns.length + 1 }, `${groupColumn.label}: ${key}`, h('span', { class: 'sv-n' }, ` ${group.length}`))));
      group.forEach((row) => body.push(h('tr', {}, h('td', {}, itemButton(row.id)), columns.map((c) => cell(row, c)))));
    }
    return [bar, h('div', { class: 'sv-data' },
      h('table', { class: 'sv-table' }, h('thead', {}, h('tr', {}, header('title', box.title(o.cls)), columns.map((c) => header(c.key, c.label, c.unit)))),
        h('tbody', {}, body)),
      rows.length ? null : h('p', { class: 'sv-empty' }, 'No row matches.'))];
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
