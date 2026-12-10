/* box-cli viewer: a Box read in the browser, as box_cli/box.py reads it (box-fixtures/Format.md). No DOM here, so Node can
 * test it: text is turned into plain trees ({t: tag, a: attributes, c: children} or a string) that the viewer builds
 * with createElement and text nodes only. A Box is untrusted input: nothing from it ever becomes HTML. */
(function (root) {
  'use strict';

  const INDEX = new Set(['memory.json', 'relations.jsonl', 'relation-labels.json', 'stack.json', 'film.json', 'deck.json']);
  const EXPORT = new Set(['ro-crate-metadata.json', 'ro-crate-preview.html']);
  const SIDECAR = '.meta.json';
  const STUBS = ['.place.json', '.record.json'];
  const LIMITS = { bytes: 2 ** 31, entries: 10000, entry: 512 * 2 ** 20 };   // Format.md §10 rule 1
  const SAFE_LINK = /^(https?:\/\/|mailto:)/i;
  // Format.md §6: how a built-in relation reads from each end.
  const READS = {
    contains_person: ['shows', 'is in'], at_place: ['is at', 'is the place of'], at_event: ['is part of', 'includes'],
    is_source_for: ['is the source for', 'is based on'], related: ['is related to', 'is related to'],
    with_person: ['is with', 'is with'], parent_of: ['is parent of', 'is child of'],
    instance_of: ['is a', 'has the example'], subclass_of: ['is a kind of', 'has the kind'], cites: ['cites', 'is cited by'],
    reacted_with: ['reacted with', 'reacted with'],
  };
  const CLASS_TYPES = ['instance_of', 'subclass_of'];

  const uid = (value) => String(value == null ? '' : value).toUpperCase();
  const types = (r) => { const t = r.types || r.type || []; return typeof t === 'string' ? [t] : Array.from(t); };
  const extension = (path) => (path.includes('.') ? path.split('.').pop().toLowerCase() : '');
  const utf8 = (bytes) => new TextDecoder('utf-8').decode(bytes);

  // ── The package: a zip of stored and deflated entries, its names UTF-8 with or without the flag ──────────────
  async function unzip(buffer) {
    const bytes = new Uint8Array(buffer);
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    let end = -1;
    for (let i = bytes.length - 22; i >= Math.max(0, bytes.length - 65557); i--) {
      if (view.getUint32(i, true) === 0x06054b50) { end = i; break; }
    }
    if (end < 0) throw new Error('This is not a .mem: it has no zip directory.');
    const count = view.getUint16(end + 10, true);
    if (count > LIMITS.entries) throw new Error(`This package has more than ${LIMITS.entries} entries.`);
    const entries = new Map();
    let at = view.getUint32(end + 16, true), total = 0;
    for (let n = 0; n < count; n++) {
      if (view.getUint32(at, true) !== 0x02014b50) throw new Error('The zip directory of this package is broken.');
      const method = view.getUint16(at + 10, true), packed = view.getUint32(at + 20, true), size = view.getUint32(at + 24, true);
      const nameLength = view.getUint16(at + 28, true), extra = view.getUint16(at + 30, true), comment = view.getUint16(at + 32, true);
      const local = view.getUint32(at + 42, true);
      const name = utf8(bytes.subarray(at + 46, at + 46 + nameLength));
      at += 46 + nameLength + extra + comment;
      if (name.endsWith('/')) continue;
      if (size > LIMITS.entry) throw new Error(`${name} is over 512 MiB.`);
      if (size > 2 ** 20 && size > 100 * packed) throw new Error(`${name} expands more than 100 times.`);
      total += size;
      entries.set(name, async () => {
        const start = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
        const data = bytes.subarray(start, start + packed);
        if (method === 0) return data;
        if (method !== 8) throw new Error(`${name} is neither stored nor deflated.`);
        // Counted as it comes, so an entry that lies about its size cannot unpack past the limits checked above.
        const reader = new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
        const chunks = [];
        let got = 0;
        for (let part = await reader.read(); !part.done; part = await reader.read()) {
          got += part.value.length;
          if (got > size) {
            await reader.cancel();
            throw new Error(`${name} unpacks to more than it says.`);
          }
          chunks.push(part.value);
        }
        const out = new Uint8Array(got);
        chunks.reduce((at, chunk) => (out.set(chunk, at), at + chunk.length), 0);
        return out;
      });
    }
    if (total > LIMITS.bytes) throw new Error('This package unpacks to more than 2 GiB.');
    return entries;
  }

  // ── The Box ───────────────────────────────────────────────────────────────────────────────────────────────
  // source: {names: [paths], read(path) → Promise<Uint8Array> or null when not at hand, url(path) → string or Promise}
  async function open(source) {
    // Hidden files (.DS_Store, a Mac's ._name) never were items, and do not count when finding the Box's folder.
    let names = source.names.filter((n) => !n.startsWith('__MACOSX/') && !n.split('/').some((p) => p.startsWith('.')));
    let prefix = '';
    const tops = new Set(names.filter((n) => n.includes('/')).map((n) => n.split('/')[0]));
    if (tops.size === 1 && names.every((n) => n.includes('/'))) {
      prefix = [...tops][0] + '/';
      names = names.map((n) => n.slice(prefix.length));
    }
    names.sort();
    const box = new Box(source, prefix, names);
    await box.load();
    return box;
  }

  /** The day of a vCard's BDAY as 1990-05-04, or null, also for a birthday without a year (as box.py). */
  function cardBirthday(text) {
    const line = text.replace(/\r\n/g, '\n').replace(/\n /g, '').split('\n').find((x) => /^BDAY[:;]/i.test(x) && x.includes(':'));
    const found = line && /^(\d{4})-?(\d{2})-?(\d{2})/.exec(line.slice(line.indexOf(':') + 1).trim());
    if (!found || line.toUpperCase().includes('X-APPLE-OMIT-YEAR=' + found[1])) return null;
    const day = found.slice(1).join('-'), date = new Date(day + 'T00:00:00Z');
    return !isNaN(date) && date.toISOString().startsWith(day) ? day : null;
  }

  class Box {
    constructor(source, prefix, names) {
      this.source = source;
      this.prefix = prefix;
      this.names = names;
      this.rootName = prefix.replace(/\/$/, '') || source.name || 'Box';
      this.findings = [];
    }

    async bytes(name) { return this.source.read(this.prefix + name); }
    async text(name) { const b = await this.bytes(name); return b == null ? null : utf8(b); }
    url(name) { return this.source.url(this.prefix + name); }

    async json(name) {
      try { return JSON.parse(await this.text(name)); } catch (error) { this.findings.push([name, String(error.message || error)]); return null; }
    }

    async load() {
      const names = new Set(this.names);
      const memory = names.has('memory.json') ? await this.json('memory.json') : null;
      this.memory = memory && typeof memory === 'object' && !Array.isArray(memory) ? memory : {};
      this.name = this.memory.name || this.rootName;

      this.items = new Map();   // id → {id, path, meta}
      const sidecars = this.names.filter((n) => n.endsWith(SIDECAR) && names.has(n.slice(0, -SIDECAR.length)));
      const metas = await Promise.all(sidecars.map((n) => this.json(n)));
      sidecars.forEach((name, i) => {
        const meta = metas[i], path = name.slice(0, -SIDECAR.length), base = path.split('/').pop();
        if (INDEX.has(base) || EXPORT.has(base) || path.startsWith('ro-crate-preview_files/')) return;
        if (!meta || typeof meta !== 'object' || !meta.id || !meta.type || !meta.title) return;
        if (!this.items.has(uid(meta.id))) this.items.set(uid(meta.id), { id: uid(meta.id), path, meta });
      });

      // A contact's Born is its card's BDAY, over one in the sidecar.
      await Promise.all([...this.items.values()].filter((it) => it.meta.type === 'person' && /\.vcf$/i.test(it.path)).map(async (it) => {
        const day = cardBirthday((await this.text(it.path)) || '');
        if (day) it.meta.properties = { ...it.meta.properties, Born: day };
      }));

      this.relations = [];
      if (names.has('relations.jsonl')) {
        const seen = new Set();
        for (const line of ((await this.text('relations.jsonl')) || '').split(/\r?\n/)) {
          if (!line.trim()) continue;
          let r;
          try { r = JSON.parse(line); } catch (error) { continue; }
          if (!r || r.id == null || r.from == null || seen.has(uid(r.id))) continue;
          seen.add(uid(r.id));
          this.relations.push(r);
        }
      }

      const rows = names.has('relation-labels.json') ? await this.json('relation-labels.json') : [];
      this.rows = new Map((Array.isArray(rows) ? rows : []).filter((r) => r && typeof r === 'object' && 'id' in r).map((r) => [uid(r.id), r]));
      this.byLabel = new Map([...this.rows.values()].filter((r) => 'value' in r).map((r) => [r.label, r]));

      // A class is what something "is a", either end of "is a kind of", or what a row joins (plan 6.1).
      this.isA = new Map();
      this.kindOf = new Map();
      const add = (map, key, value) => { if (!map.has(key)) map.set(key, []); map.get(key).push(value); };
      for (const r of this.relations) {
        if (r.to && types(r).includes('instance_of')) add(this.isA, uid(r.from), uid(r.to));
        if (r.to && types(r).includes('subclass_of')) add(this.kindOf, uid(r.from), uid(r.to));
      }
      const classes = new Set();
      for (const cs of this.isA.values()) cs.forEach((c) => classes.add(c));
      for (const [k, cs] of this.kindOf) { classes.add(k); cs.forEach((c) => classes.add(c)); }
      for (const r of this.rows.values()) ['domain', 'range'].forEach((k) => r[k] && classes.add(uid(r[k])));
      this.classes = new Set([...classes].filter((c) => this.items.has(c)));
    }

    title(id) { const it = this.items.get(id); return it ? it.meta.title : id; }

    /** Every class the item is one of: what it "is a", and all those are a kind of. */
    classesOf(id) { return this.lineage(this.isA.get(id) || []); }

    /** The classes given and every class they are a kind of. */
    lineage(start) {
      const seen = new Set(), todo = [...start];
      while (todo.length) {
        const c = todo.pop();
        if (!seen.has(c)) { seen.add(c); todo.push(...(this.kindOf.get(c) || [])); }
      }
      return seen;
    }

    rowOf(r) { return this.rows.get(uid(r.relation)) || null; }

    /** How a relation reads from its from end, or backwards from its to end: the word's label or inverse. */
    reading(r, backwards) {
      const row = this.rowOf(r);
      if (row || r.label) {
        const label = (row || r).label, inverse = (row || r).inverse;
        return backwards ? inverse || `← ${label}` : label;
      }
      const kind = [r.type, ...types(r)].find((t) => t in READS) || 'related';
      return READS[kind][backwards ? 1 : 0];
    }

    /** The word a relation is made with, to group by: a row of the Box, or a built-in type. */
    word(r) {
      const row = this.rowOf(r);
      if (row) return { key: uid(row.id), label: row.label, emoji: row.emoji || '', custom: true };
      if (r.label) return { key: 'label:' + r.label, label: r.label, emoji: r.emoji || '', custom: true };
      const kind = [r.type, ...types(r)].find((t) => t in READS) || 'related';
      return { key: kind, label: READS[kind][0], emoji: r.emoji || '', custom: false, builtIn: kind };
    }

    isClassRelation(r) { return types(r).some((t) => CLASS_TYPES.includes(t)); }

    /** Relations between two items of the Box, each once, with its ends and word. */
    sentences() {
      return this.relations
        .map((r) => ({ r, id: uid(r.id), from: uid(r.from), to: uid(r.to), word: this.word(r) }))
        .filter((s) => this.items.has(s.from) && this.items.has(s.to));
    }

    /** When an item happened: an event's start, else the date it was made. */
    async when(id) {
      const it = this.items.get(id);
      if (it.meta.type === 'event' && extension(it.path) === 'ics') {
        const start = icsDates((await this.text(it.path)) || '')[0];
        if (start) return start;
      }
      return it.meta.created || '';
    }

    /** The shortest chain of relations from a to b, either way round (box-cli path). Steps: {r, backwards, id}. */
    path(a, b, withClasses) {
      const steps = new Map();
      const add = (k, v) => { if (!steps.has(k)) steps.set(k, []); steps.get(k).push(v); };
      for (const s of [...this.sentences()].sort((x, y) => (x.id < y.id ? -1 : 1))) {
        if (!withClasses && this.isClassRelation(s.r)) continue;
        add(s.from, { r: s.r, backwards: false, id: s.to });
        add(s.to, { r: s.r, backwards: true, id: s.from });
      }
      const came = new Map([[a, null]]), todo = [a];
      while (todo.length && !came.has(b)) {
        const here = todo.shift();
        for (const step of steps.get(here) || []) if (!came.has(step.id)) { came.set(step.id, { from: here, step }); todo.push(step.id); }
      }
      if (!came.has(b)) return null;
      const chain = [];
      for (let here = b; came.get(here); here = came.get(here).from) chain.unshift(came.get(here).step);
      return chain;
    }

    /** Classes for the Data view: those with property rows or members with properties, those with rows first. */
    dataClasses() {
      const withRows = new Set([...this.rows.values()].filter((r) => 'value' in r && r.domain).map((r) => uid(r.domain)));
      const members = (c) => [...this.items.values()].filter((it) => this.classesOf(it.id).has(c));
      const out = [...this.classes].filter((c) => withRows.has(c) || members(c).some((it) => it.meta.properties && Object.keys(it.meta.properties).length));
      return out.sort((x, y) => (withRows.has(y) - withRows.has(x)) || this.title(x).localeCompare(this.title(y)));
    }

    /** The Data table of a class (Design/Properties.md §4): its members as rows; columns: its property rows and those
     *  of what it is a kind of, then any other property a member has, then one per relation row that starts at it. */
    table(c) {
      const lineage = this.lineage([c]);
      const members = [...this.items.values()].filter((it) => this.classesOf(it.id).has(c));
      const columns = [];
      const known = new Set();
      for (const row of this.rows.values()) {
        if ('value' in row && row.domain && lineage.has(uid(row.domain)) && !row.hidden && !known.has(row.label)) {
          known.add(row.label);
          columns.push({ key: 'p:' + row.label, label: row.label, unit: row.unit || '', kind: row.value, property: row.label,
            required: !!row.required });
        }
      }
      for (const it of members) {
        for (const [name, value] of Object.entries(it.meta.properties || {})) {
          if (!known.has(name)) {
            known.add(name);
            const kind = typeof value === 'number' ? 'number' : typeof value === 'boolean' ? 'yes_no' : 'text';
            columns.push({ key: 'p:' + name, label: name, unit: (this.byLabel.get(name) || {}).unit || '', kind, property: name });
          }
        }
      }
      for (const row of this.rows.values()) {
        if (!('value' in row) && row.domain && lineage.has(uid(row.domain)) && !row.hidden) {
          columns.push({ key: 'w:' + uid(row.id), label: row.label, unit: '', kind: 'relation', word: uid(row.id) });
        }
      }
      const rows = members.map((it) => {
        const cells = {};
        for (const col of columns) {
          if (col.property) cells[col.key] = (it.meta.properties || {})[col.property];
          else cells[col.key] = this.relations.filter((r) => uid(r.from) === it.id && uid(r.relation) === col.word && this.items.has(uid(r.to))).map((r) => uid(r.to));
        }
        return { id: it.id, title: it.meta.title, cells };
      });
      return { columns, rows };
    }
  }

  // ── Sources ───────────────────────────────────────────────────────────────────────────────────────────────
  const MEDIA = {
    jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', gif: 'image/gif', webp: 'image/webp', heic: 'image/heic',
    pdf: 'application/pdf', m4a: 'audio/mp4', md: 'text/markdown', txt: 'text/plain', csv: 'text/csv',
  };

  /** A source over bytes in memory (a dropped .mem): images become blob URLs, made once. */
  function memorySource(name, names, read) {
    const urls = new Map();
    return {
      name, names, read,
      async url(path) {
        if (!urls.has(path)) {
          const bytes = await read(path);
          urls.set(path, URL.createObjectURL(new Blob([bytes], { type: MEDIA[extension(path)] || 'application/octet-stream' })));
        }
        return urls.get(path);
      },
    };
  }

  async function zipSource(name, buffer) {
    const entries = await unzip(buffer);
    return memorySource(name.replace(/\.(mem|zip|bin)$/i, ''), [...entries.keys()], (path) => entries.get(path)());
  }

  /** The Box the export put beside the page (ro-crate-preview_files/box.js): its text files, the rest by URL. */
  function embeddedSource(data) {
    const encoder = new TextEncoder();
    return {
      name: data.name, names: data.names,
      read: async (path) => (path in data.text ? encoder.encode(data.text[path]) : null),
      url: (path) => path.split('/').map(encodeURIComponent).join('/'),
    };
  }

  // ── Readers: text into plain trees ───────────────────────────────────────────────────────────────────────
  function inline(text) {
    const out = [];
    const token = /`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|(?<![\w*])[*_]([^*_\n]+)[*_](?![\w*])/g;
    let last = 0, m;
    while ((m = token.exec(text))) {
      if (m.index > last) out.push(text.slice(last, m.index));
      if (m[1] !== undefined) out.push({ t: 'code', c: [m[1]] });
      else if (m[2] !== undefined) out.push({ t: 'strong', c: inline(m[2]) });
      else if (m[3] !== undefined) out.push(link(m[4], inline(m[3])) || m[0]);
      else out.push({ t: 'em', c: [m[5]] });
      last = token.lastIndex;
    }
    if (last < text.length) out.push(text.slice(last));
    return out;
  }

  /** A link only to http, https or mailto; anything else is no link. */
  function link(url, children) {
    url = String(url || '').trim();
    return SAFE_LINK.test(url) ? { t: 'a', a: { href: url, rel: 'noopener noreferrer', target: '_blank' }, c: children || [url] } : null;
  }

  /** Headings, paragraphs, lists and code blocks; raw HTML stays text. */
  function markdown(text, level = 3) {
    const out = [];
    let paragraph = [], list = null, code = null;
    const flush = () => {
      if (paragraph.length) { out.push({ t: 'p', c: inline(paragraph.join(' ')) }); paragraph = []; }
      if (list) { out.push(list); list = null; }
    };
    for (const line of text.split(/\r?\n/)) {
      let m;
      if (code) {
        if (line.trim().startsWith('```')) { out.push({ t: 'pre', c: [{ t: 'code', c: [code.join('\n')] }] }); code = null; } else code.push(line);
      } else if (line.trim().startsWith('```')) {
        flush(); code = [];
      } else if ((m = /^(#{1,6})\s+(.*)/.exec(line))) {
        flush(); out.push({ t: 'h' + Math.min(6, level + m[1].length - 1), c: inline(m[2]) });
      } else if ((m = /^\s*([-*+]|\d+[.)])\s+(.*)/.exec(line))) {
        const kind = '-*+'.includes(m[1]) ? 'ul' : 'ol';
        if (!list || list.t !== kind) { flush(); list = { t: kind, c: [] }; }
        list.c.push({ t: 'li', c: inline(m[2]) });
      } else if (!line.trim()) {
        flush();
      } else {
        if (list) flush();
        paragraph.push(line.trim());
      }
    }
    if (code) out.push({ t: 'pre', c: [{ t: 'code', c: [code.join('\n')] }] });
    flush();
    return out;
  }

  const SKIPPED = new Set(['fonttbl', 'colortbl', 'stylesheet', 'info', 'pict', 'object', 'header', 'footer', 'themedata', 'datastore']);

  /** The RTF box-maker writes: sizes as headings, bullets, bold, italic. Richer RTF comes out as its text. */
  function rtf(source, level = 3) {
    const paragraphs = [], stack = [];
    let runs = [], state = { b: false, i: false, fs: 24, skip: false, uc: 1 }, size = null, skipFallback = 0;
    const cp1252 = new TextDecoder('windows-1252');
    const text = (chars) => {
      if (skipFallback) { const n = skipFallback; skipFallback = Math.max(0, n - chars.length); chars = chars.slice(n); }
      if (chars && !state.skip) { size = size || state.fs; runs.push([chars, state.b, state.i]); }
    };
    const end = () => {
      if (runs.some(([c]) => c.trim())) paragraphs.push([size || 24, runs]);
      runs = []; size = null;
    };
    const token = /\\([a-zA-Z]+)(-?\d+)? ?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|[\r\n]+|([^\\{}\r\n]+)/y;
    let m;
    while ((m = token.exec(source))) {
      const [, word, number, hexed, symbol, brace, plain] = m;
      if (brace === '{') stack.push({ ...state });
      else if (brace === '}') state = stack.pop() || state;
      else if (word) {
        if (SKIPPED.has(word)) state.skip = true;
        else if (word === 'par') end();
        else if (word === 'b' || word === 'i') state[word] = number !== '0';
        else if (word === 'fs' && number) state.fs = Number(number);
        else if (word === 'uc' && number) state.uc = Number(number);   // fallback characters after each \u: Apple writes \uc0
        else if (word === 'u' && number) { text(String.fromCharCode(((Number(number) % 65536) + 65536) % 65536)); skipFallback = state.uc; }
        else if (word === 'tab' || word === 'line') text(' ');
      } else if (hexed) text(cp1252.decode(new Uint8Array([parseInt(hexed, 16)])));
      else if (symbol === '*') state.skip = true;
      else if (symbol === '\\' || symbol === '{' || symbol === '}') text(symbol);
      else if (symbol === '~') text(' ');
      else if (plain) text(plain);
    }
    end();

    const out = [];
    let list = null;
    for (const [fs, parts] of paragraphs) {
      const nodes = parts.map(([c, b, i]) => (b && fs < 28 ? { t: 'strong', c: [c] } : i ? { t: 'em', c: [c] } : c));
      const plainText = parts.map(([c]) => c).join('').trim();
      const bullet = plainText.startsWith('•');
      // The bullet and the space after it can be runs of their own: trim across them.
      while (typeof nodes[0] === 'string') {
        nodes[0] = nodes[0].replace(bullet ? /^[\s•]+/ : /^\s+/, '');
        if (nodes[0]) break;
        nodes.shift();
      }
      if (bullet) {
        if (!list) { list = { t: 'ul', c: [] }; out.push(list); }
        list.c.push({ t: 'li', c: nodes });
        continue;
      }
      list = null;
      if (fs >= 28) out.push({ t: 'h' + (fs >= 40 ? level : level + 1), c: [plainText] });
      else out.push({ t: 'p', c: nodes });
    }
    return out;
  }

  /** Rows of a CSV or TSV, quotes as RFC 4180 has them. */
  /** A table's separator, as the app chooses it: a tab for .tsv, else whichever of comma, semicolon and tab its first
   *  ten lines have most of, a tie a comma (Excel and Numbers write semicolons where a decimal is a comma). */
  function separator(ext, text) {
    if (ext === 'tsv') return '\t';
    const first = (text || '').split('\n', 10).join('\n');
    const count = (ch) => first.split(ch).length - 1;
    return [',', ';', '\t'].reduce((best, ch) => (count(ch) > count(best) ? ch : best));
  }

  function csv(text, separator = ',') {
    const rows = [];
    let row = [], field = '', quoted = false;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (quoted) {
        if (ch === '"' && text[i + 1] === '"') { field += '"'; i++; } else if (ch === '"') quoted = false; else field += ch;
      } else if (ch === '"' && !field) quoted = true;
      else if (ch === separator) { row.push(field); field = ''; }
      else if (ch === '\n' || ch === '\r') {
        if (ch === '\r' && text[i + 1] === '\n') i++;
        row.push(field); rows.push(row); row = []; field = '';
      } else field += ch;
    }
    if (field || row.length) { row.push(field); rows.push(row); }
    return rows.filter((r) => r.some((c) => c !== ''));
  }

  /** DTSTART and DTEND as ISO 8601; a time without a zone stays without one. */
  function icsDates(text) {
    // Only inside VEVENT: a calendar file's time zones come first and have DTSTART lines of their own.
    const event = /BEGIN:VEVENT([\s\S]*?)END:VEVENT/.exec(text || '');
    if (event) text = event[1];
    const found = {};
    const re = /^(DTSTART|DTEND)[^:\r\n]*:(\d{8})(?:T(\d{6})(Z?))?/gm;
    let m;
    while ((m = re.exec(text))) {
      const [, key, day, time, zone] = m;
      let iso = `${day.slice(0, 4)}-${day.slice(4, 6)}-${day.slice(6)}`;
      if (time) iso += `T${time.slice(0, 2)}:${time.slice(2, 4)}:${time.slice(4)}${zone}`;
      if (!(key in found)) found[key] = iso;
    }
    return [found.DTSTART || null, found.DTEND || null];
  }

  /** The address of a link item: the sidecar's, else the URL its file holds. */
  function linkURL(meta, text) {
    if (meta.originalURL) return meta.originalURL;
    const m = /<string>(https?:\/\/[^<]+)<\/string>/.exec(text || '') || /^\s*(https?:\/\/\S+)\s*$/.exec(text || '');
    return m ? m[1].replace(/&amp;/g, '&') : null;
  }

  const api = { open, unzip, zipSource, embeddedSource, memorySource, markdown, rtf, csv, separator, icsDates, linkURL,
    link, inline, uid, types, extension, READS, STUBS };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.SouvModel = api;
})(this);
