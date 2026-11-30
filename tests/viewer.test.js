// The viewer's Box model, against the fixtures the Python tests use. Run: node --test tests/
// (python3 -m unittest discover tests runs it too.)
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const M = require('../box_cli/viewer/model.js');

const SIBLINGS = path.resolve(__dirname, '..', '..');
const SAMPLE = path.join(SIBLINGS, 'box-maker/sample/Box maker sample.mem');
const FIXTURES = path.join(SIBLINGS, 'box-fixtures');
const read = async (file) => M.open(await M.zipSource(path.basename(file), fs.readFileSync(file)));
const text = (nodes) => nodes.map((n) => (typeof n === 'string' ? n : text(n.c || []))).join('');

test('app-made packages read as the app unpacks them', async () => {
  const expected = JSON.parse(fs.readFileSync(path.join(FIXTURES, 'expected/mem.json'), 'utf8'));
  for (const [name, want] of Object.entries(expected)) {
    const box = await read(path.join(FIXTURES, 'mem', name));
    assert.strictEqual(box.rootName, want.folder, name);
    assert.deepStrictEqual([...box.items.values()].map((it) => `${it.id} ${box.rootName}/${it.path}`).sort(),
      want.items.map((it) => `${it.id} ${it.path}`).sort(), name);
    assert.deepStrictEqual(box.relations.map((r) => M.uid(r.id)), want.relations, name);
  }
});

test('the sample: items, words, classes, readings, path and its Data table', async () => {
  const box = await read(SAMPLE);
  assert.strictEqual(box.items.size, 16);
  assert.strictEqual(box.relations.length, 17);
  assert.strictEqual(box.memory.license, 'https://creativecommons.org/licenses/by/4.0/');
  const id = (title) => [...box.items.values()].find((it) => it.meta.title === title).id;
  const jupiter = id('Jupiter');
  assert.deepStrictEqual([...box.classesOf(jupiter)].map((c) => box.title(c)).sort(), ['Celestial body', 'Planet']);
  const visit = box.relations.find((r) => M.uid(r.id) === 'B8B2DED6-1580-5B3D-9185-531A41DA3C66');
  assert.deepStrictEqual([box.reading(visit, false), box.reading(visit, true)], ['visited', 'was visited by']);
  assert.strictEqual(box.word(visit).custom, true);
  const chain = box.path(id('Io'), id('Juno arrives at Jupiter'));
  assert.deepStrictEqual(chain.map((s) => [box.reading(s.r, s.backwards), box.title(s.id)]),
    [['orbits', 'Jupiter'], ['was visited by', 'Juno arrives at Jupiter']]);
  assert.deepStrictEqual(box.path(id('Earth'), id('Jupiter'), true).map((s) => box.reading(s.r, s.backwards)), ['is a', 'has the example']);
  const planet = id('Planet');
  assert.ok(box.dataClasses().includes(planet));
  const table = box.table(planet);
  const diameter = table.columns.find((c) => c.label === 'Diameter');
  assert.strictEqual(diameter.unit, 'km');
  assert.strictEqual(table.rows.find((r) => r.id === jupiter).cells[diameter.key], 139820);
  assert.deepStrictEqual(table.rows.map((r) => r.title).sort(), ['Earth', 'Jupiter']);
});

test('a hostile Box stays text: no tag but our own, no link but http, https and mailto', () => {
  const md = M.markdown('# <script>x</script>\n\n[go](javascript:alert(1)) <img src=x onerror=alert(1)> [ok](https://example.org/?a=1&b=2) **b** `c`');
  const tags = [];
  const walk = (n) => { if (typeof n !== 'string') { tags.push(n.t, ...Object.keys(n.a || {})); (n.c || []).forEach(walk); } };
  md.forEach(walk);
  assert.deepStrictEqual([...new Set(tags)].sort(), ['a', 'code', 'h3', 'href', 'p', 'rel', 'strong', 'target']);
  assert.match(text(md), /<script>x<\/script>/);       // shown, as text
  assert.match(text(md), /\[go\]\(javascript:alert\(1\)\)/);
  assert.strictEqual(M.link('javascript:alert(1)'), null);
  assert.strictEqual(M.link(' https://example.org ').a.href, 'https://example.org');
});

test('RTF as box-maker writes it, CSV with quotes, ICS dates', () => {
  const out = M.rtf("{\\rtf1\\uc1{\\fonttbl{\\f0 Georgia;}}\\pard\\b\\fs40 1 \\u183? Title\\b0\\fs24\\par" +
    "\\pard \\u8226?\\tab One {\\b bold} caf\\'e9\\par}");
  assert.deepStrictEqual(out.map((n) => [n.t, text([n])]), [['h3', '1 · Title'], ['ul', 'One bold café']]);
  assert.deepStrictEqual(M.csv('a,"b, c"\n"say ""hi""",2\r\n'), [['a', 'b, c'], ['say "hi"', '2']]);
  assert.deepStrictEqual(M.icsDates('BEGIN:VEVENT\nDTSTART:20160705T035300Z\nDTEND;VALUE=DATE:20160706\n'),
    ['2016-07-05T03:53:00Z', '2016-07-06']);
});

test('refuses what the app refuses to unpack', async () => {
  // One entry of 2 MiB of zeros, deflated: it expands far more than 100 times.
  const zlib = require('node:zlib');
  const data = Buffer.alloc(2 << 20), packed = zlib.deflateRawSync(data), name = Buffer.from('Box/zeros.txt');
  const local = Buffer.alloc(30), central = Buffer.alloc(46), end = Buffer.alloc(22);
  local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(8, 8); local.writeUInt32LE(packed.length, 18);
  local.writeUInt32LE(data.length, 22); local.writeUInt16LE(name.length, 26);
  central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE(8, 10); central.writeUInt32LE(packed.length, 20);
  central.writeUInt32LE(data.length, 24); central.writeUInt16LE(name.length, 28);
  const directory = 30 + name.length + packed.length;
  end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(1, 8); end.writeUInt16LE(1, 10);
  end.writeUInt32LE(46 + name.length, 12); end.writeUInt32LE(directory, 16);
  const zip = Buffer.concat([local, name, packed, central, name, end]);
  await assert.rejects(M.unzip(zip), /expands more than 100 times/);
  await assert.rejects(M.unzip(Buffer.from('not a zip at all, not even close to one')), /not a \.mem/);
});

test('a hidden file beside the Box folder does not hide the Box', async () => {
  // zip -r from the folder above can take its .DS_Store along; box-cli reads such a package as its one folder too.
  const entries = await M.unzip(fs.readFileSync(SAMPLE));
  const names = ['.DS_Store', ...entries.keys()];
  const box = await M.open(M.memorySource('stray', names, (p) => (p === '.DS_Store' ? new Uint8Array(1) : entries.get(p)())));
  assert.strictEqual(box.prefix, 'Box maker sample/');
  assert.strictEqual(box.memory.name, 'Box maker sample');
});

test('an entry that unpacks to more than it says is refused', async () => {
  // A crafted package: one deflated entry of 3 MiB of zeros whose headers claim 1000 bytes.
  const zlib = require('node:zlib');
  const name = Buffer.from('Box/memory.json'), packed = zlib.deflateRawSync(Buffer.alloc(3 << 20)), claimed = 1000;
  const local = Buffer.alloc(30);
  local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(20, 4); local.writeUInt16LE(8, 8);
  local.writeUInt32LE(packed.length, 18); local.writeUInt32LE(claimed, 22); local.writeUInt16LE(name.length, 26);
  const central = Buffer.alloc(46);
  central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE(20, 4); central.writeUInt16LE(20, 6); central.writeUInt16LE(8, 10);
  central.writeUInt32LE(packed.length, 20); central.writeUInt32LE(claimed, 24); central.writeUInt16LE(name.length, 28);
  const end = Buffer.alloc(22);
  const directory = 30 + name.length + packed.length;
  end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(1, 8); end.writeUInt16LE(1, 10);
  end.writeUInt32LE(46 + name.length, 12); end.writeUInt32LE(directory, 16);
  const zip = Buffer.concat([local, name, packed, central, name, end]);
  const entries = await M.unzip(zip);
  await assert.rejects(entries.get('Box/memory.json')(), /more than it says/);
});

test('RTF and a calendar as Apple writes them', () => {
  const flat = (n) => (typeof n === 'string' ? n : (n.c || []).map(flat).join(''));
  const rtf = "{\\rtf1\\ansi\\ansicpg1252\\cocoartf2822\n\\f0\\fs24 \\cf0 \\uc0\\u8220 Hello\\u8221  from Caf\\'e9 \\u55357 \\u56832 \\par}";
  assert.strictEqual(M.rtf(rtf).map(flat).join(''), '“Hello” from Café \u{1F600}');
  const ics = ['BEGIN:VCALENDAR', 'BEGIN:VTIMEZONE', 'BEGIN:DAYLIGHT', 'DTSTART:19810329T020000', 'END:DAYLIGHT', 'END:VTIMEZONE',
    'BEGIN:VEVENT', 'DTSTART;TZID=Europe/Amsterdam:20260712T140000', 'DTEND;TZID=Europe/Amsterdam:20260712T170000', 'END:VEVENT'].join('\r\n');
  assert.deepStrictEqual(M.icsDates(ics), ['2026-07-12T14:00:00', '2026-07-12T17:00:00']);
});

test('a table with semicolons', () => {
  assert.strictEqual(M.separator('csv', 'Naam;Leeftijd\r\nOma;90\r\n'), ';');
  assert.deepStrictEqual([M.separator('csv', 'a,b;c'), M.separator('csv', 'alone'), M.separator('tsv', 'a;b')], [',', ',', '\t']);
  assert.deepStrictEqual(M.csv('Naam;Leeftijd\nOma;90\n', ';')[0], ['Naam', 'Leeftijd']);
  assert.strictEqual(M.separator('csv', 'Plantings, 2021 to 2024\n\nSoort;SLG;MBN\nBeuk;1;2\n'), ';');
});
