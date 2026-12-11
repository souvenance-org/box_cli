// A catalogue record from a Box, as box-cli's record.py makes it (box-cli-plan.md §6.6): the fields a repository's form
// asks, each with the part of the Box it came from, and the same record as DataCite XML, Dublin Core, IEEE LOM and the
// draft InvenioRDM takes. A port: it gives the same bytes as record.py (box-fixtures/expected/<name>.datacite.xml,
// .oai_dc.xml, .lom.xml; the draft the same after parsing), and tests/viewer.test.js holds it to them. Pure: no DOM,
// no clock. What the Box does not say is an empty field, never a guess. A Box is data: its text is escaped, never run.
(function (root) {
  'use strict';
  const M = typeof module === 'object' && module.exports ? require('./model.js') : root.SouvModel;
  const DATACITE = 'http://datacite.org/schema/kernel-4';
  const DATACITE_XSD = 'https://schema.datacite.org/meta/kernel-4.6/metadata.xsd';
  const OAI_DC = 'http://www.openarchives.org/OAI/2.0/oai_dc/';
  const LOM = 'http://ltsc.ieee.org/xsd/LOM';
  const RESTRICTS = { 'CC-BY-4.0': 'yes', 'CC-BY-SA-4.0': 'yes', 'CC-BY-NC-4.0': 'yes', 'CC-BY-NC-SA-4.0': 'yes', 'CC0-1.0': 'no' };
  const TO_BE_ASSIGNED = ':tba', UNKNOWN = ':unkn';
  const ISO_639_3 = {"aa":"aar","ab":"abk","ae":"ave","af":"afr","ak":"aka","am":"amh","an":"arg","ar":"ara","as":"asm","av":"ava","ay":"aym","az":"aze","ba":"bak","be":"bel","bg":"bul","bi":"bis","bm":"bam","bn":"ben","bo":"bod","br":"bre","bs":"bos","ca":"cat","ce":"che","ch":"cha","co":"cos","cr":"cre","cs":"ces","cu":"chu","cv":"chv","cy":"cym","da":"dan","de":"deu","dv":"div","dz":"dzo","ee":"ewe","el":"ell","en":"eng","eo":"epo","es":"spa","et":"est","eu":"eus","fa":"fas","ff":"ful","fi":"fin","fj":"fij","fo":"fao","fr":"fra","fy":"fry","ga":"gle","gd":"gla","gl":"glg","gn":"grn","gu":"guj","gv":"glv","ha":"hau","he":"heb","hi":"hin","ho":"hmo","hr":"hrv","ht":"hat","hu":"hun","hy":"hye","hz":"her","ia":"ina","id":"ind","ie":"ile","ig":"ibo","ii":"iii","ik":"ipk","io":"ido","is":"isl","it":"ita","iu":"iku","ja":"jpn","jv":"jav","ka":"kat","kg":"kon","ki":"kik","kj":"kua","kk":"kaz","kl":"kal","km":"khm","kn":"kan","ko":"kor","kr":"kau","ks":"kas","ku":"kur","kv":"kom","kw":"cor","ky":"kir","la":"lat","lb":"ltz","lg":"lug","li":"lim","ln":"lin","lo":"lao","lt":"lit","lu":"lub","lv":"lav","mg":"mlg","mh":"mah","mi":"mri","mk":"mkd","ml":"mal","mn":"mon","mr":"mar","ms":"msa","mt":"mlt","my":"mya","na":"nau","nb":"nob","nd":"nde","ne":"nep","ng":"ndo","nl":"nld","nn":"nno","no":"nor","nr":"nbl","nv":"nav","ny":"nya","oc":"oci","oj":"oji","om":"orm","or":"ori","os":"oss","pa":"pan","pi":"pli","pl":"pol","ps":"pus","pt":"por","qu":"que","rm":"roh","rn":"run","ro":"ron","ru":"rus","rw":"kin","sa":"san","sc":"srd","sd":"snd","se":"sme","sg":"sag","sh":"hbs","si":"sin","sk":"slk","sl":"slv","sm":"smo","sn":"sna","so":"som","sq":"sqi","sr":"srp","ss":"ssw","st":"sot","su":"sun","sv":"swe","sw":"swa","ta":"tam","te":"tel","tg":"tgk","th":"tha","ti":"tir","tk":"tuk","tl":"tgl","tn":"tsn","to":"ton","tr":"tur","ts":"tso","tt":"tat","tw":"twi","ty":"tah","ug":"uig","uk":"ukr","ur":"urd","uz":"uzb","ve":"ven","vi":"vie","vo":"vol","wa":"wln","wo":"wol","xh":"xho","yi":"yid","yo":"yor","za":"zha","zh":"zho","zu":"zul"};
  const LICENSES = {"https://creativecommons.org/licenses/by/4.0/":"Creative Commons Attribution 4.0 International","https://creativecommons.org/licenses/by-sa/4.0/":"Creative Commons Attribution-ShareAlike 4.0 International","https://creativecommons.org/licenses/by-nc/4.0/":"Creative Commons Attribution-NonCommercial 4.0 International","https://creativecommons.org/licenses/by-nc-sa/4.0/":"Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International","https://creativecommons.org/publicdomain/zero/1.0/":"CC0 1.0 Universal","https://creativecommons.org/publicdomain/mark/1.0/":"Public Domain Mark 1.0"};
  const SPDX = {"https://creativecommons.org/licenses/by/4.0/":"CC-BY-4.0","https://creativecommons.org/licenses/by-sa/4.0/":"CC-BY-SA-4.0","https://creativecommons.org/licenses/by-nc/4.0/":"CC-BY-NC-4.0","https://creativecommons.org/licenses/by-nc-sa/4.0/":"CC-BY-NC-SA-4.0","https://creativecommons.org/publicdomain/zero/1.0/":"CC0-1.0"};
  const ISCED = ["Early childhood education", "Primary education", "Lower secondary education", "Upper secondary education", "Post-secondary non-tertiary education", "Short-cycle tertiary education", "Bachelor or equivalent level", "Master or equivalent level", "Doctoral or equivalent level"];
  const ISCED_2011 = "https://uis.unesco.org/sites/default/files/documents/international-standard-classification-of-education-isced-2011-en.pdf";
  const KINDS = ["course", "reference", "collection", "research", "talk"];

  const isText = (v) => typeof v === 'string';
  const falsy = (v) => v == null || v === '' || v === false || v === 0 || (Array.isArray(v) && !v.length) ||
    (typeof v === 'object' && !Array.isArray(v) && !Object.keys(v).length);

  /** What a catalogue asks of a Box (Format.md §2), each member as the format reads it (box.catalogue). */
  function catalogue(memory) {
    const found = {};
    for (const key of ['summary', 'audience']) if (isText(memory[key]) && memory[key].trim()) found[key] = memory[key].trim();
    const language = memory.language;
    if (isText(language) && /^[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8})*$/.test(language.trim())) found.language = language.trim();
    const subjects = [];
    for (let subject of Array.isArray(memory.subjects) ? memory.subjects : []) {
      subject = isText(subject) ? { name: subject } : subject;
      if (subject && typeof subject === 'object' && !Array.isArray(subject) && isText(subject.name) && subject.name.trim()) {
        const named = { name: subject.name.trim() };
        if (isText(subject.iri) && /^https?:\/\/[^\s<>"]+$/.test(subject.iri)) named.iri = subject.iri;
        if (!subjects.some((s) => s.name === named.name && s.iri === named.iri)) subjects.push(named);
      }
    }
    if (subjects.length) found.subjects = subjects;
    const written = Array.isArray(memory.level) ? memory.level : [memory.level];
    const levels = [...new Set(written.filter((n) => Number.isInteger(n) && n >= 0 && n < ISCED.length))].sort((a, b) => a - b);
    if (levels.length) found.level = levels;
    if (KINDS.includes(memory.kind)) found.kind = memory.kind;
    const ordered = {};
    for (const key of ['summary', 'language', 'subjects', 'audience', 'level', 'kind']) if (key in found) ordered[key] = found[key];
    return ordered;
  }

  const urn = (value) => 'urn:uuid:' + String(value).toLowerCase();
  function addressOf(text) {
    if (isText(text) && /^https?:\/\/[^\s/?#<>"{}|\\^`][^\s?#<>"{}|\\^`]*$/.test(text)) return text.replace(/\/+$/, '') + '/';
    return null;
  }

  /** The record as [{field, value, from}], in a form's order (record.fields). */
  async function fields(box, doi) {
    const memory = box.memory || {}, said = catalogue(memory);
    const sent = /^(\d{4})-\d{2}-\d{2}/.exec(String(memory.exportedAt || ''));
    const found = [];
    const field = (name, value, from) => found.push({ field: name, value: falsy(value) ? null : value, from });
    field('doi', doi, '--doi: the repository gives it');
    field('title', memory.name || box.rootName, memory.name ? 'memory.json "name"' : "the Box folder's name");
    const maker = isText(memory.madeBy) ? memory.madeBy : null;
    const creator = maker ? { name: maker } : null;
    if (creator) {
      if (String(memory.orcid || '').startsWith('https://orcid.org/')) creator.orcid = memory.orcid;
      if (isText(memory.affiliation) && memory.affiliation) {
        creator.affiliation = memory.affiliation;
        if (String(memory.ror || '').startsWith('https://ror.org/')) creator.ror = memory.ror;
      }
    }
    field('creators', creator ? [creator] : null, 'memory.json "madeBy", "orcid", "affiliation", "ror"');
    field('publisher', maker, 'memory.json "madeBy": who sends a Box out publishes it');
    field('year', sent ? sent[1] : null, 'memory.json "exportedAt"');
    field('date', sent ? sent[0] : null, 'memory.json "exportedAt"');
    field('type', 'Dataset', 'every Box, as its RO-Crate says');
    field('kind', said.kind, 'memory.json "kind"');
    field('description', said.summary, 'memory.json "summary"');
    field('subjects', said.subjects, 'memory.json "subjects"');
    field('language', said.language, 'memory.json "language"');
    field('level', (said.level || []).map((n) => ({ code: n, name: ISCED[n] })), 'memory.json "level", ISCED 2011');
    field('audience', said.audience, 'memory.json "audience"');
    field('version', sent ? sent[0] : null, 'memory.json "exportedAt": the day the Box was sent');
    const license = memory.license;
    if (/^https?:\/\/\S+$/.test(String(license))) {
      const terms = { name: LICENSES[license] || license, url: license };
      if (SPDX[license]) terms.spdx = SPDX[license];
      field('license', terms, 'memory.json "license"');
    } else if (isText(license) && license.trim()) {
      field('license', { name: license.trim() }, 'memory.json "license"');
    } else {
      field('license', { name: 'All rights reserved' }, 'no "license" in memory.json (Format.md §2)');
    }
    const sources = new Set();
    for (const r of box.relations) {
      if (r.to && M.types(r).includes('cites')) sources.add(M.uid(r.to));
      if (M.types(r).includes('is_source_for')) sources.add(M.uid(r.from));
    }
    const references = [];
    for (const id of [...sources].sort()) {
      const item = box.items.get(id);
      if (!item || item.meta.type !== 'link') continue;
      const url = M.linkURL(item.meta, item.meta.originalURL ? '' : await box.text(item.path));
      if (isText(url) && /^https?:\/\/[^\s<>"]+$/.test(url) && !references.some((r) => r.url === url)) references.push({ title: item.meta.title, url });
    }
    field('references', references, 'the link items that are cited or are a source');
    field('identifier', memory.id ? urn(memory.id) : null, 'memory.json "id"');
    field('address', addressOf(memory.address), 'memory.json "address"');
    return found;
  }

  const byField = async (box, doi) => Object.fromEntries((await fields(box, doi)).map((f) => [f.field, f.value]));
  const clean = (text) => String(text).replace(/[^\t\n\r\x20-\uD7FF\uE000-\uFFFD\u{10000}-\u{10FFFF}]/gu, '');
  const x = (text) => clean(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  function element(name, text, attributes) {
    const said = Object.entries(attributes || {}).filter(([, v]) => !falsy(v)).map(([k, v]) => ` ${k}="${x(v)}"`).join('');
    return `<${name}${said}>${x(text)}</${name}>`;
  }
  const done = (lines, close) => lines.concat([close]).join('\n') + '\n';

  async function datacite(box, doi) {
    const r = await byField(box, doi);
    if (!r.year) return null;
    let lines = ['<?xml version="1.0" encoding="UTF-8"?>',
      `<resource xmlns="${DATACITE}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="${DATACITE} ${DATACITE_XSD}">`,
      '  ' + element('identifier', r.doi || TO_BE_ASSIGNED, { identifierType: 'DOI' }), '  <creators>'];
    for (const c of r.creators || [{ name: UNKNOWN }]) {
      lines.push('    <creator>', '      ' + element('creatorName', c.name));
      if (c.orcid) lines.push('      ' + element('nameIdentifier', c.orcid, { nameIdentifierScheme: 'ORCID', schemeURI: 'https://orcid.org' }));
      if (c.affiliation) lines.push('      ' + element('affiliation', c.affiliation, { affiliationIdentifier: c.ror,
        affiliationIdentifierScheme: c.ror ? 'ROR' : null, schemeURI: c.ror ? 'https://ror.org' : null }));
      lines.push('    </creator>');
    }
    lines.push('  </creators>', '  <titles>', '    ' + element('title', r.title), '  </titles>',
      '  ' + element('publisher', r.publisher || UNKNOWN), '  ' + element('publicationYear', r.year),
      '  ' + element('resourceType', r.kind || 'Souvenance Box', { resourceTypeGeneral: r.type }));
    const subjects = (r.subjects || []).map((s) => element('subject', s.name, { valueURI: s.iri }))
      .concat((r.level || []).map((l) => element('subject', l.name, { subjectScheme: 'ISCED 2011', schemeURI: ISCED_2011, classificationCode: String(l.code) })));
    const related = (r.references || []).map((ref) => element('relatedIdentifier', ref.url, { relatedIdentifierType: 'URL', relationType: 'References' }));
    const other = [[r.identifier, 'UUID'], [r.address, 'URL']].filter(([v]) => v).map(([v, k]) => element('alternateIdentifier', v, { alternateIdentifierType: k }));
    const t = r.license;
    const rights = [element('rights', t.name, { rightsURI: t.url, rightsIdentifier: t.spdx, rightsIdentifierScheme: t.spdx ? 'SPDX' : null,
      schemeURI: t.spdx ? 'https://spdx.org/licenses/' : null })];
    const group = (name, members) => members.length ? [`  <${name}>`, ...members.map((m) => '    ' + m), `  </${name}>`] : [];
    lines = lines.concat(group('subjects', subjects), group('dates', [element('date', r.date, { dateType: 'Issued' })]),
      r.language ? ['  ' + element('language', r.language)] : [], group('alternateIdentifiers', other), group('relatedIdentifiers', related),
      ['  ' + element('version', r.version)], group('rightsList', rights),
      group('descriptions', r.description ? [element('description', r.description, { descriptionType: 'Abstract' })] : []));
    return done(lines, '</resource>');
  }

  async function dublinCore(box, doi) {
    const r = await byField(box, doi), t = r.license;
    const said = [['title', r.title], ...(r.creators || []).map((c) => ['creator', c.name]), ...(r.subjects || []).map((s) => ['subject', s.name]),
      ['description', r.description], ['publisher', r.publisher], ['date', r.date], ['type', r.type], ['type', r.kind],
      ['identifier', r.doi ? 'https://doi.org/' + r.doi : null], ['identifier', r.identifier], ['identifier', r.address], ['language', r.language],
      ...(r.references || []).map((ref) => ['relation', ref.url]), ['rights', t.name], ['rights', t.url]];
    const lines = ['<?xml version="1.0" encoding="UTF-8"?>',
      `<oai_dc:dc xmlns:oai_dc="${OAI_DC}" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="${OAI_DC} http://www.openarchives.org/OAI/2.0/oai_dc.xsd">`,
      ...said.filter(([, v]) => !falsy(v)).map(([n, v]) => '  ' + element('dc:' + n, v))];
    return done(lines, '</oai_dc:dc>');
  }

  async function lom(box, doi) {
    const r = await byField(box, doi), own = r.language;
    const string = (text, language) => element('string', text, { language });
    const vocabulary = (name, value) => [`<${name}>`, '  <source>LOMv1.0</source>', '  ' + element('value', value), `</${name}>`];
    const identifier = (catalog, entry) => ['<identifier>', '  ' + element('catalog', catalog), '  ' + element('entry', entry), '</identifier>'];
    const inside = (name, lines) => lines.length ? [`<${name}>`, ...lines.map((l) => '  ' + l), `</${name}>`] : [];
    let general = r.identifier ? identifier('URI', r.identifier) : [];
    if (r.doi) general = general.concat(identifier('DOI', r.doi));
    general = general.concat(inside('title', [string(r.title, own)]), own ? [element('language', own)] : [],
      r.description ? inside('description', [string(r.description, own)]) : []);
    for (const s of r.subjects || []) general = general.concat(inside('keyword', [string(s.name, own)]));
    let life = r.version ? inside('version', [string(r.version, 'x-none')]) : [];
    const escaped = (text) => clean(text).replace(/\\/g, '\\\\').replace(/;/g, '\\;').replace(/,/g, '\\,').replace(/\n/g, '\\n');
    for (const c of r.creators || []) {
      const card = ['BEGIN:VCARD', 'VERSION:3.0', `N:${escaped(c.name)};;;;`, `FN:${escaped(c.name)}`]
        .concat(c.affiliation ? [`ORG:${escaped(c.affiliation)}`] : [], c.orcid ? [`URL:${c.orcid}`] : []);
      const entity = element('entity', card.concat(['END:VCARD']).join('\n'));
      for (const role of ['author', 'publisher']) {
        life = life.concat(inside('contribute', vocabulary('role', role).concat([entity], r.date ? inside('date', [element('dateTime', r.date)]) : [])));
      }
    }
    const t = r.license;
    let rights = t.spdx in RESTRICTS ? vocabulary('copyrightAndOtherRestrictions', RESTRICTS[t.spdx])
      : t.name === 'All rights reserved' && !t.url ? vocabulary('copyrightAndOtherRestrictions', 'yes') : [];
    rights = rights.concat(inside('description', [t.url ? string(t.url, 'x-none') : string(t.name, t.name === 'All rights reserved' ? 'en' : own)]));
    let body = inside('general', general).concat(inside('lifeCycle', life), inside('metaMetadata', [element('metadataSchema', 'LOMv1.0')]),
      r.address ? inside('technical', [element('location', r.address)]) : [], inside('rights', rights));
    for (const ref of r.references || []) {
      body = body.concat(inside('relation', vocabulary('kind', 'references').concat(
        inside('resource', identifier('URI', ref.url).concat(inside('description', [string(ref.title, own)]))))));
    }
    if (r.level) {
      let paths = [];
      for (const l of r.level) {
        paths = paths.concat(inside('taxonPath', inside('source', [string('ISCED 2011', 'x-none')])
          .concat(inside('taxon', [element('id', l.code)].concat(inside('entry', [string(l.name, 'en')]))))));
      }
      body = body.concat(inside('classification', vocabulary('purpose', 'educational level').concat(paths)));
    }
    const lines = ['<?xml version="1.0" encoding="UTF-8"?>',
      `<lom xmlns="${LOM}" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:schemaLocation="${LOM} http://ltsc.ieee.org/xsd/lomv1.0/lom.xsd">`,
      ...body.map((l) => '  ' + l)];
    return done(lines, '</lom>');
  }

  async function inveniordm(box, doi) {
    const cleaned = (v) => isText(v) ? clean(v) : Array.isArray(v) ? v.map(cleaned)
      : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, w]) => [k, cleaned(w)])) : v;
    const r = cleaned(await byField(box, doi));
    if (!r.date) return null;
    const metadata = { resource_type: { id: 'dataset' }, title: r.title, publication_date: r.date };
    const creators = (r.creators || []).map((c) => {
      const person = { type: 'personal', family_name: c.name };
      if (c.orcid) person.identifiers = [{ scheme: 'orcid', identifier: c.orcid.slice('https://orcid.org/'.length) }];
      const made = { person_or_org: person };
      if (c.affiliation) made.affiliations = [{ ...(c.ror ? { id: c.ror.slice('https://ror.org/'.length) } : {}), name: c.affiliation }];
      return made;
    });
    if (creators.length) metadata.creators = creators;
    if (r.publisher) metadata.publisher = r.publisher;
    if (r.description) metadata.description = r.description.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
    const subjects = (r.subjects || []).map((s) => ({ subject: s.name })).concat((r.level || []).map((l) => ({ subject: l.name })));
    if (subjects.length) metadata.subjects = subjects;
    const first = (r.language || '').split('-')[0].toLowerCase();
    const language = ISO_639_3[first] || (Object.values(ISO_639_3).includes(first) ? first : null);
    if (language) metadata.languages = [{ id: language }];
    const other = [[r.identifier, 'urn'], [r.address, 'url']].filter(([v]) => v).map(([v, s]) => ({ identifier: v, scheme: s }));
    if (other.length) metadata.identifiers = other;
    if (r.references) metadata.related_identifiers = r.references.map((ref) => ({ identifier: ref.url, scheme: 'url', relation_type: { id: 'references' } }));
    metadata.version = r.version;
    const t = r.license;
    metadata.rights = [t.spdx ? { id: t.spdx.toLowerCase() } : { title: { en: t.name }, ...(t.url ? { link: t.url } : {}) }];
    return JSON.stringify({ access: { record: 'public', files: 'public' }, files: { enabled: true }, metadata }, null, 2) + '\n';
  }

  const FORMS = { datacite, dc: dublinCore, inveniordm, lom };
  const api = { catalogue, fields, datacite, dublinCore, lom, inveniordm, FORMS, ISCED, LICENSES, SPDX };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.SouvRecord = api;
})(this);
