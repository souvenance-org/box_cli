/* The librarian's desk (Souvenance Design/Librarians.md, piece 4): drop a Box (.mem, or the .zip its RO-Crate export
 * makes) and get an intake report, a catalogue record in the scheme the repository takes, and a link that opens the Box
 * for readers. Nothing is sent anywhere: the Box is read in this page. The record is record.js's, the same as
 * `box-cli record`. What the Box does not say can be filled in here; it is never guessed. Text from the Box only ever
 * becomes text nodes and attribute values. */
(function () {
  'use strict';
  const M = window.SouvModel, R = window.SouvRecord;
  const VIEWER = 'https://sunshine-it.eu/souvenance/viewer/';
  const FORMS = [['datacite', 'DataCite XML', 'Zenodo, Dataverse, DSpace and any repository that registers DOIs', 'xml'],
    ['inveniordm', 'InvenioRDM draft (JSON)', 'Zenodo and other InvenioRDM repositories, through their interface', 'json'],
    ['lom', 'IEEE LOM', 'catalogues of learning material and their national profiles', 'xml'],
    ['dc', 'Dublin Core', 'what OAI-PMH harvesters read; most library systems', 'xml']];
  const MEDIA = new Set(['image', 'voice_memo', 'pdf', 'sketch', 'file']);

  function h(tag, attrs, ...children) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (v === true) e.setAttribute(k, '');
      else if (v != null && v !== false) e.setAttribute(k, String(v));
    }
    for (const c of children.flat(Infinity)) if (c != null && c !== false) e.append(c instanceof Node ? c : String(c));
    return e;
  }
  const PLURAL = { person: 'people', class: 'classes', data: 'data', 'web address': 'web addresses', 'picture or file': 'pictures or files', 'voice memo': 'voice memos' };
  const plural = (n, word) => `${n} ${n === 1 ? word : PLURAL[word] || word + 's'}`;
  const link = (url) => (/^https?:\/\//.test(url || '') ? h('a', { href: url, rel: 'noopener noreferrer' }, url) : url);

  let root, box, size = 0, fileName = '';
  // What the librarian adds where the Box says nothing: applied to a copy of memory.json, so the record follows.
  const added = { doi: '', madeBy: '', summary: '', language: '', subjects: '', fileLink: '' };

  function start() {
    root = h('main', { class: 'desk' });
    document.body.append(root);
    arrive();
    addEventListener('dragover', (e) => e.preventDefault());
    addEventListener('drop', (e) => { e.preventDefault(); const f = e.dataTransfer.files[0]; if (f) take(f); });
  }

  function arrive(error) {
    const input = h('input', { type: 'file', accept: '.mem,.zip', onchange: (e) => e.target.files[0] && take(e.target.files[0]) });
    root.replaceChildren(
      h('h1', {}, 'Librarian’s desk'),
      h('p', { class: 'lede' }, 'Drop a Souvenance Box here: a .mem, or the .zip of its RO-Crate. You get a checked intake report, a catalogue record in the scheme your repository takes, and a link that opens the Box for your readers.'),
      h('label', { class: 'drop' }, input, h('span', {}, 'Choose a Box, or drop it anywhere on this page')),
      h('p', { class: 'note' }, 'The Box is read in this page and sent nowhere. The page works offline.'),
      ...samples(),
      // Not a null argument: replaceChildren, unlike h(), writes it as the text "null" (#27).
      ...(error ? [h('p', { class: 'bad', role: 'alert' }, String(error.message || error))] : []));
  }

  // Example Boxes the page offers (a website's copy names them): <link rel="box-sample" href="…/x.mem" title="…">.
  // Fetching one needs the page's connect-src to allow its address.
  function samples() {
    const links = [...document.querySelectorAll('link[rel="box-sample"]')];
    if (!links.length || !/^https?:$/.test(location.protocol)) return [];
    return [h('p', { class: 'note' }, 'No Box at hand? Try one: ', links.map((l, i) => [i ? ' ' : '',
      h('button', { type: 'button', onclick: () => fetchSample(l.href) }, l.getAttribute('title') || l.getAttribute('href'))]))];
  }

  async function fetchSample(url) {
    try {
      const r = await fetch(url);
      if (!r.ok) throw new Error(`${url}: ${r.status} ${r.statusText}`);
      await take(new File([await r.blob()], decodeURIComponent(url.split('/').pop())));
    } catch (error) { arrive(error); }
  }

  async function take(file) {
    try {
      fileName = file.name;
      size = file.size;
      box = await M.open(await M.zipSource(file.name, await file.arrayBuffer()));
      Object.keys(added).forEach((k) => { added[k] = ''; });
      await show();
    } catch (error) { arrive(error); }
  }

  // The Box as the record sees it: its memory.json with what the librarian added where it said nothing.
  function told() {
    const memory = { ...box.memory };
    if (added.madeBy && !memory.madeBy) memory.madeBy = added.madeBy;
    if (added.summary && !memory.summary) memory.summary = added.summary;
    if (added.language && !memory.language) memory.language = added.language;
    if (added.subjects && !memory.subjects) memory.subjects = added.subjects.split(',').map((s) => s.trim()).filter(Boolean);
    return Object.assign(Object.create(Object.getPrototypeOf(box)), box, { memory });
  }
  const doi = () => (added.doi.trim().replace(/^(https?:\/\/(dx\.)?doi\.org\/|doi:)/i, '') || null);

  async function show() {
    const items = [...box.items.values()];
    const count = (type) => items.filter((it) => it.meta.type === type).length;
    const types = [...new Set(items.map((it) => it.meta.type))].sort().map((t) => plural(count(t), t.replace('_', ' ')));
    const m = box.memory;
    const things = items.filter((it) => ['record', 'person', 'place', 'event'].includes(it.meta.type));
    const citing = new Set(box.relations.filter((r) => M.types(r).includes('cites')).map((r) => M.uid(r.from)));
    const checked = things.filter((it) => (it.meta.properties || {}).Checked === true).length;
    const unchecked = things.filter((it) => (it.meta.properties || {}).Checked === false).length;
    const media = items.filter((it) => MEDIA.has(it.meta.type));
    const bare = media.filter((it) => !String(it.meta.note || it.meta.about || '').trim() && !it.meta.originalURL);
    const people = count('person'), cards = items.filter((it) => /\.vcf$/i.test(it.path)).length;
    const born = items.filter((it) => (it.meta.properties || {}).Born).length;
    const links = [];
    for (const it of items.filter((i) => i.meta.type === 'link')) {
      const url = M.linkURL(it.meta, it.meta.originalURL ? '' : await box.text(it.path));
      if (url) links.push(url);
    }
    const line = (ok, text, todo) => h('li', { class: ok ? 'good' : 'todo' }, h('span', { class: 'mark', 'aria-hidden': 'true' }, ok ? '✓' : '!'),
      text, todo ? h('span', { class: 'do' }, ' ', todo) : null);
    const report = h('section', {}, h('h2', {}, 'Report'), h('ul', { class: 'report' },
      line(box.findings.length === 0, `It opens: ${plural(items.length, 'item')} (${types.join(', ') || 'none'}) and ${plural(box.relations.length, 'relation')}, ${(size / 1048576).toFixed(1)} MB.`,
        box.findings.length ? `${plural(box.findings.length, 'file')} did not read: ${box.findings.map((f) => f[0]).join(', ')}. Ask the maker for a new copy.` : null),
      line(!!m.madeBy, ['Made by ', m.madeBy || 'nobody named', m.orcid ? [' · ', link(m.orcid)] : '', m.affiliation ? [' · ', m.affiliation] : '', m.ror ? [' ', link(m.ror)] : '',
        ', sent ', String(m.exportedAt || 'never').slice(0, 10), '.'], m.madeBy ? (m.orcid ? 'Check that the ORCID iD is the maker’s.' : 'No ORCID iD: ask the maker for one.') : 'Ask who made it, and fill in the name below.'),
      line(!!m.license, ['License: ', m.license ? link(m.license) : 'none, so all rights are reserved', '.'], m.license ? null : 'Ask the maker which license to publish it under before you make it public.'),
      line(things.length === 0 || citing.size > 0, `Trust: ${citing.size} of ${plural(things.length, 'thing')} cite a source; ${checked} checked by a person, ${unchecked} not yet.`,
        things.length && !citing.size ? 'Nothing cites a source: say so in the description.' : null),
      line(bare.length === 0, `Rights: ${plural(media.length, 'picture or file')}, ${bare.length} without a note on who made it.`, bare.length ? 'Check the rights of those before publishing.' : null),
      line(people === 0 && born === 0, `People: ${plural(people, 'person')}, ${plural(cards, 'contact card')}, ${plural(born, 'birth date')}.`,
        people || born ? 'A prompt to look, not a verdict: check whether living people agreed to be in it.' : null),
      line(true, `Links: ${plural(links.length, 'web address')}.`, links.length ? h('details', {}, h('summary', {}, 'Show them to test'), h('ul', {}, links.map((u) => h('li', {}, link(u))))) : null)));

    root.replaceChildren(h('header', { class: 'top' }, h('h1', {}, box.name), h('p', { class: 'note' }, fileName, ' · ',
      h('button', { type: 'button', onclick: () => arrive() }, 'Another Box'))), report, await recordSection(), readerSection());
  }

  async function recordSection() {
    const section = h('section', {}, h('h2', {}, 'Record'));
    const choice = h('select', { 'aria-label': 'Scheme' }, FORMS.map(([k, name]) => h('option', { value: k }, name)));
    const fit = h('p', { class: 'note' });
    const out = h('pre', { class: 'record', tabindex: '0' });
    const table = h('table', { class: 'fields' });
    const empty = h('div', { class: 'add' });
    let made = '';
    const fill = (key, label, hint) => h('label', {}, h('span', {}, label), h('input', { type: 'text', value: added[key], placeholder: hint,
      oninput: (e) => { added[key] = e.target.value; render(); } }));
    async function render() {
      const form = FORMS.find((f) => f[0] === choice.value);
      fit.textContent = 'For ' + form[2] + '.';
      const b = told();
      made = await R.FORMS[form[0]](b, doi());
      out.textContent = made == null ? 'This Box was never sent, so it has no date: ask the maker to send it again (Export › Backup).' : made;
      const rows = await R.fields(b, doi());
      table.replaceChildren(h('tr', {}, h('th', {}, 'Field'), h('th', {}, 'Value'), h('th', {}, 'From the Box')),
        ...rows.map((f) => h('tr', { class: f.value == null ? 'empty' : '' }, h('td', {}, f.field), h('td', {}, show(f.value)), h('td', {}, f.value == null ? 'not said: ' + f.from : f.from))));
    }
    const show = (v) => (v == null ? '—' : Array.isArray(v) ? v.map(show).join('; ')
      : typeof v === 'object' ? [v.code != null ? v.code + ' ' : '', v.name || v.title || '', v.orcid ? ' ' + v.orcid : '', v.affiliation ? ', ' + v.affiliation : '', v.iri ? ' ' + v.iri : '', v.url ? ' ' + v.url : '', v.spdx ? ' (' + v.spdx + ')' : ''].join('') : String(v));
    const m = box.memory;
    empty.append(...[h('p', {}, 'Where the Box says nothing, you can add it here. It goes into the record, not into the Box.'),
      fill('doi', 'DOI', 'the one your repository reserved, 10.…'),
      m.madeBy ? null : fill('madeBy', 'Maker', 'their name as it should be cited'),
      R.catalogue(m).summary ? null : fill('summary', 'Description', 'what the Box is about'),
      R.catalogue(m).language ? null : fill('language', 'Language', 'a code: en, nl, de…'),
      R.catalogue(m).subjects ? null : fill('subjects', 'Subjects', 'separated by commas')].filter(Boolean));
    choice.addEventListener('change', render);
    const copy = h('button', { type: 'button', onclick: async () => { try { await navigator.clipboard.writeText(made || ''); copy.textContent = 'Copied'; } catch (e) { copy.textContent = 'Select the text to copy'; } } }, 'Copy');
    const save = h('button', { type: 'button', onclick: () => {
      if (!made) return;
      const form = FORMS.find((f) => f[0] === choice.value);
      const a = h('a', { href: URL.createObjectURL(new Blob([made], { type: form[3] === 'xml' ? 'application/xml' : 'application/json' })),
        download: `${box.name}.${choice.value === 'dc' ? 'oai_dc' : choice.value}.${form[3]}` });
      document.body.append(a); a.click(); a.remove();
    } }, 'Download');
    section.append(h('div', { class: 'row' }, choice, copy, save), fit, empty, out, h('details', {}, h('summary', {}, 'Every field and where it came from'), table));
    await render();
    return section;
  }

  function readerSection() {
    const result = h('div', {});
    const render = () => {
      const file = added.fileLink.trim(), id = doi(), m = told().memory;
      const year = String(m.exportedAt || '').slice(0, 4), maker = m.madeBy || 'The maker';
      result.replaceChildren(
        /^https:\/\//.test(file) ? h('p', {}, 'Paste into the record’s description: ', link(VIEWER + '?box=' + encodeURIComponent(file))) :
          h('p', { class: 'note' }, 'Paste the address of the uploaded .mem above. On Zenodo it is the file’s API link, https://zenodo.org/api/records/<id>/files/<name>.mem/content: its page link does not let another site read it.'),
        id ? h('div', {}, h('h3', {}, 'Citation'),
          h('p', {}, `${maker} (${year}). ${box.name} (Version ${String(m.exportedAt || '').slice(0, 10)}) [Data set]. ${m.madeBy || ''}${m.madeBy ? '. ' : ''}`, link('https://doi.org/' + id)),
          h('p', {}, `${maker}. ${year}. “${box.name}.” Souvenance Box. `, link('https://doi.org/' + id), '.'))
          : h('p', { class: 'note' }, 'Fill in the DOI above to get a citation.'));
    };
    const section = h('section', {}, h('h2', {}, 'For your readers'),
      h('label', {}, h('span', {}, 'Address of the uploaded .mem'), h('input', { type: 'url', placeholder: 'https://…', oninput: (e) => { added.fileLink = e.target.value; render(); } })),
      result);
    render();
    return section;
  }

  start();
})();
