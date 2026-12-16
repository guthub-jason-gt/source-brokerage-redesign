"""Build structured JSON specs for the forms of the captured Wix site.

usage: .venv/bin/python tools/forms_build.py

Reads   original/html/<slug>.html   (every page is scanned for forms)
Writes  content/forms/<slug>.json   one per quote-request page
        content/forms/_contact.json the shared site contact form
        content/forms/SUMMARY.txt   counts, diff vs the Long Term Disability form, oddities, verification

Labels / options are taken from the rendered form markup (never hand-typed). The Wix form definition
embedded in each quote page (script#wix-warmup-data) is used only to cross-check, and to pick up what the
rendered markup does not show: the original field key, hidden/deleted fields, rules and the thank-you text.
"""
import difflib, glob, json, os, re
from bs4 import BeautifulSoup, NavigableString, Tag, Comment

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, 'original', 'html')
OUT = os.path.join(ROOT, 'content', 'forms')
LTD = 'long-term-disability-quote-request'
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
          'November', 'December']
# option sets that are mutually exclusive by meaning -> a checkbox group containing one is logically single choice
EXCLUSIVE_HINTS = ({'yes', 'no'}, {'male', 'female'})


def clean(t):
    return re.sub(r'\s+', ' ', t.replace('​', '').replace('\xa0', ' ')).strip()


def tokens(el, out):
    """Ordered stream of ('T', text) / ('I', {...}) / ('B', text, aria-label, type). Same as tools/formtokens.py
    except that HTML comments (React '$' markers) are skipped."""
    for c in el.children:
        if isinstance(c, Comment):
            continue
        if isinstance(c, NavigableString):
            t = clean(str(c))
            if t:
                out.append(('T', t))
        elif isinstance(c, Tag):
            if c.name in ('script', 'style', 'svg', 'noscript'):
                continue
            if c.name in ('input', 'textarea'):
                out.append(('I', {'tag': c.name, 'type': c.get('type') or c.name, 'name': c.get('name'),
                                  'ph': c.get('placeholder'),
                                  'req': c.has_attr('required') or c.get('aria-required') == 'true',
                                  'hidden': c.get('type') == 'hidden' or c.get('aria-hidden') == 'true'}))
                continue
            if c.name == 'select':
                out.append(('I', {'tag': 'select', 'type': 'select', 'name': c.get('name'), 'ph': None,
                                  'req': c.has_attr('required'), 'hidden': False,
                                  'options': [clean(o.get_text()) for o in c.find_all('option')]}))
                continue
            if c.name == 'button':
                out.append(('B', clean(c.get_text(' ')), c.get('aria-label'), c.get('type')))
                continue
            tokens(c, out)
    return out


def snake(label):
    s = re.sub(r"['’]", '', label.lower())
    return re.sub(r'[^a-z0-9]+', '_', s).strip('_')


def is_date_part(toks, j):
    """toks[j] is a 'Day'/'Year' caption directly followed by its text input"""
    return (toks[j][0] == 'T' and toks[j][1] in ('Day', 'Year') and toks[j + 1][0] == 'I'
            and toks[j + 1][1]['type'] == 'text' and toks[j + 1][1]['ph'] in (None, '', toks[j][1]))


def parse(toks):
    """token stream -> (fields, submit_label, trailing_texts, warnings)"""
    fields, warn, pending, trailing = [], [], [], []
    st = {'star': False, 'last': None}
    group = None          # open checkbox/radio group
    want_opt = False      # next text is an option label
    submit = None
    i, n = 0, len(toks)

    def take_label(what):
        if not pending:
            warn.append('no label for %s' % what)
            lab, extra = '', []
        else:
            lab, extra = pending[0], pending[1:]
        req = st['star']
        del pending[:]
        st['star'] = False
        return lab, extra, req

    def add(f, extra):
        if extra:
            f['help'] = ' '.join(extra)
        fields.append(f)
        st['last'] = f

    while i < n:
        t = toks[i]
        if t[0] == 'T':
            txt = t[1]
            if submit is not None:
                trailing.append(txt)
            elif txt == '*':
                if pending:
                    st['star'] = True
                elif st['last'] is not None:
                    st['last']['required'] = True
                else:
                    warn.append("stray '*'")
            elif want_opt:
                group['options'].append(txt)
                want_opt = False
            else:
                group = None
                pending.append(txt)
        elif t[0] == 'B':
            txt, aria, typ = t[1], t[2] or '', t[3]
            if 'Select a country code' in aria:
                pass                                      # country-code picker of the phone input that follows
            elif aria == 'Month' and pending and pending[-1] == 'Month':
                pending.pop()                              # the dropdown's own caption
                lab, extra, req = take_label('date')
                parts, phs = ['Month'], [txt]              # button text = the dropdown's placeholder (may be empty)
                j = i + 1
                while j + 1 < n and len(parts) < 3 and is_date_part(toks, j):
                    parts.append(toks[j][1])
                    phs.append(toks[j + 1][1]['ph'] or '')
                    req = req or toks[j + 1][1]['req']
                    j += 2
                f = {'kind': 'date', 'label': lab, 'required': req, 'parts': parts}
                if any(phs):
                    f['part_placeholders'] = phs
                add(f, extra)
                i = j
                continue
            elif typ == 'submit' or not any(x[0] != 'T' for x in toks[i + 1:]):
                submit = txt
                if pending:
                    warn.append('texts before submit not attached: %r' % pending)
                    del pending[:]
            else:
                warn.append('unhandled button %r' % (t,))
        else:
            a = t[1]
            if a['hidden']:
                warn.append('hidden input %r' % a)
            elif a['type'] in ('checkbox', 'radio'):
                if a['type'] == 'checkbox' and not a['name'] and not pending:
                    # single stand-alone checkbox: its label follows it
                    lab = toks[i + 1][1] if i + 1 < n and toks[i + 1][0] == 'T' else ''
                    group = None
                    add({'kind': 'consent', 'label': lab, 'required': a['req']}, [])
                    i += 2
                    continue
                if pending:
                    lab, extra, req = take_label('group')
                    group = {'kind': a['type'] + '_group', 'label': lab, 'required': req, 'options': [], '_n': a['name']}
                    add(group, extra)
                elif group is None or group['_n'] != a['name']:
                    warn.append('option input without a group question: %r' % a)
                    group = {'kind': a['type'] + '_group', 'label': '', 'required': False, 'options': [], '_n': a['name']}
                    add(group, [])
                want_opt = True
            else:
                kind = {'text': 'text', 'email': 'email', 'phone': 'tel', 'tel': 'tel', 'textarea': 'textarea',
                        'number': 'text', 'select': 'select'}.get(a['type'])
                if kind is None:
                    warn.append('unknown input type %r' % a)
                    kind = 'text'
                lab, extra, req = take_label(a['type'])
                f = {'kind': kind, 'label': lab, 'required': req or a['req']}
                if a.get('ph'):
                    f['placeholder'] = a['ph']
                if a.get('options'):
                    f['options'] = a['options']
                group = None
                add(f, extra)
        i += 1

    seen = {}
    for f in fields:
        f.pop('_n', None)
        base = snake(f['label'])[:60].strip('_') or f['kind']
        seen[base] = seen.get(base, 0) + 1
        f['name'] = base if seen[base] == 1 else '%s_%d' % (base, seen[base])
        if f['kind'] == 'checkbox_group':
            opts = {o.lower() for o in f['options']}
            yn = 'no' in opts and all(o == 'no' or o.startswith('yes') for o in opts)
            if yn or any(h <= opts for h in EXCLUSIVE_HINTS):
                f['single_choice_likely'] = True
                f['note'] = 'Original uses checkboxes (multi-select) for what is logically a single choice.'
        if f['kind'] == 'date' and f['parts'][:1] == ['Month']:
            f['month_options'] = MONTHS
            f['note'] = 'Month is a dropdown; its options are not in the static HTML, so January..December is assumed.'
    order = ['kind', 'label', 'required', 'name', 'options', 'placeholder', 'parts', 'part_placeholders', 'month_options', 'help',
             'single_choice_likely', 'note']
    fields = [{k: f[k] for k in order if k in f} for f in fields]
    return fields, submit, trailing, warn


# ---------- embedded Wix form definition (quote pages) ----------
def embedded_form(soup):
    sc = soup.find('script', id='wix-warmup-data')
    if not sc or 'submitSettings' not in (sc.string or ''):
        return None
    found = []

    def walk(o):
        if isinstance(o, dict):
            if 'submitSettings' in o and 'formFields' in o:
                found.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(json.loads(sc.string))
    return found


def find_key(o, key):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key:
                yield v
            for x in find_key(v, key):
                yield x
    elif isinstance(o, list):
        for v in o:
            for x in find_key(v, key):
                yield x


def rich_text(o):
    return clean(' '.join(t for t in find_key(o, 'text') if isinstance(t, str)))


def as_text(v):
    return clean(v) if isinstance(v, str) else rich_text(v)


def emb_summary(form):
    """-> one dict per INPUT field of the embedded definition"""
    res = []
    for ff in form.get('formFields', []):
        io = ff.get('inputOptions')
        if not io:
            continue
        labels = list(find_key(io, 'label'))
        opts = []
        for ol in find_key(io, 'options'):
            if isinstance(ol, list):
                opts = [o.get('label') if o.get('label') is not None else o.get('value') for o in ol if isinstance(o, dict)]
        comp = next(iter(find_key(io, 'componentType')), None)
        desc = [as_text(d) for d in find_key(io, 'description')]
        res.append({'target': io.get('target'), 'label_raw': labels[0] if labels else '',
                    'label': as_text(labels[0]) if labels else '', 'required': bool(io.get('required')),
                    'hidden': bool(ff.get('hidden')), 'component': comp, 'options': opts,
                    'description': ' '.join(d for d in desc if d)})
    return res


def cross_check(fields, emb):
    """Attach wix_target to fields; return mismatches between rendered markup and embedded definition."""
    mism = []
    vis = [e for e in emb if not e['hidden']]
    used = set()
    for f in fields:
        m = None
        for k, e in enumerate(vis):
            if k not in used and e['label'] == f['label']:
                m = k
                break
        if m is None:
            mism.append('rendered field %r has no match in embedded definition' % f['label'])
            continue
        used.add(m)
        e = vis[m]
        f['wix_target'] = e['target']
        if isinstance(e['label_raw'], str) and e['label_raw'] != f['label']:
            f['label_raw'] = e['label_raw']      # definition's label differs only by whitespace
        if e['required'] != f['required']:
            mism.append('required differs for %r: rendered %s, definition %s' % (f['label'], f['required'], e['required']))
        if f['kind'].endswith('_group'):
            eo = [clean(o) for o in e['options']]
            if eo != f['options']:
                mism.append('options differ for %r: rendered %r, definition %r' % (f['label'], f['options'], eo))
        if e['description'] and 'help' not in f:
            f['help'] = e['description']
    for k, e in enumerate(vis):
        if k not in used:
            mism.append('definition field %r (%s) is not rendered' % (e['label'], e['target']))
    return mism


def count_stream(toks):
    """Independent count straight from the raw stream: (#fields, #options) - used for verification."""
    nf = no = 0
    prev = None
    i = 0
    while i < len(toks):
        t = toks[i]
        if t[0] == 'B' and t[2] == 'Month':
            nf += 1
            prev = None
            while i + 2 < len(toks) and toks[i + 1][0] == 'T' and toks[i + 1][1] in ('Day', 'Year') and toks[i + 2][0] == 'I':
                i += 2
        elif t[0] == 'I':
            a = t[1]
            if a['type'] in ('checkbox', 'radio') and a['name']:
                no += 1
                if a['name'] != prev:
                    nf += 1
                prev = a['name']
            else:
                nf += 1
                prev = None
        i += 1
    return nf, no


def sig(fields):
    return json.dumps([{k: f.get(k) for k in ('kind', 'label', 'required', 'options', 'placeholder', 'parts')} for f in fields],
                      sort_keys=True)


def fdesc(f):
    s = '[%s%s] %s' % (f['kind'], ', required' if f['required'] else '', f['label'])
    if 'options' in f:
        s += '  {' + ' | '.join(f['options']) + '}'
    return s


def main():
    os.makedirs(OUT, exist_ok=True)
    quote, small, others = {}, {}, []
    pages = sorted(glob.glob(os.path.join(HTML, '*.html')))
    for path in pages:
        slug = os.path.basename(path)[:-5]
        soup = BeautifulSoup(open(path, encoding='utf-8').read(), 'lxml')
        main_el = soup.find('main')
        embs = embedded_form(soup)
        for form in soup.find_all('form'):
            toks = tokens(form, [])
            fields, submit, trailing, warn = parse(toks)
            rec = {'slug': slug, 'form': form, 'toks': toks, 'fields': fields, 'submit': submit, 'trailing': trailing,
                   'warn': warn, 'in_main': bool(main_el and main_el in form.parents), 'soup': soup}
            fid = form.get('id') or ''
            emb = [e for e in (embs or []) if fid == 'form-' + str(e.get('id'))]
            if emb:
                rec['emb'] = emb[0]
                if slug in quote:
                    others.append(rec)
                else:
                    quote[slug] = rec
            elif len(fields) <= 6:
                small.setdefault(slug, []).append(rec)
            else:
                others.append(rec)

    L, written, verify = [], [], []

    # a checkbox group that is a radio group (same question) on a sibling quote form is logically single choice
    radio_labels = set(f['label'].lower() for r in quote.values() for f in r['fields'] if f['kind'] == 'radio_group')
    for r in quote.values():
        for f in r['fields']:
            if f['kind'] == 'checkbox_group' and f['label'].lower() in radio_labels and not f.get('single_choice_likely'):
                f['single_choice_likely'] = True
                f['note'] = ('Original uses checkboxes (multi-select) for what is logically a single choice '
                             '(the same question is a radio group on another quote form).')

    # ---- quote forms ----
    specs = {}
    for slug, r in quote.items():
        emb = r['emb']
        embf = emb_summary(emb)
        r['mism'] = cross_check(r['fields'], embf)
        main_el = r['soup'].find('main')
        form_texts = [t[1] for t in r['toks'] if t[0] == 'T']
        main_texts = [t[1] for t in tokens(main_el, []) if t[0] == 'T'] if main_el else []
        r['form'].extract()
        outside = [t[1] for t in tokens(main_el, []) if t[0] == 'T'] if main_el else []
        assert len(outside) + len(form_texts) == len(main_texts)
        headings = [clean(h.get_text(' ')) for h in main_el.find_all(['h1', 'h2', 'h3', 'h4'])] if main_el else []
        ss = emb.get('submitSettings', {})
        spec = {
            'slug': slug,
            'title': clean(emb.get('name') or r['form'].get('aria-label') or ''),
            'title_raw': emb.get('name'),
            'form_aria_label': r['form'].get('aria-label'),
            'page_title_tag': r['soup'].title.get_text() if r['soup'].title else '',
            'page_headings': headings,
            'intro_text': outside,
            'submit_label': r['submit'],
            'success_message': rich_text(ss.get('thankYouMessageOptions', {})),
            'success_action': ss.get('submitSuccessAction'),
            'success_message_seconds': ss.get('thankYouMessageOptions', {}).get('durationInSeconds'),
            'hidden_fields': [{'label': e['label'], 'wix_target': e['target']} for e in embf if e['hidden']],
            'conditional_rules': len(emb.get('rules') or []) + len(emb.get('formRules') or []),
            'deleted_fields_in_definition': [as_text(l) for d in emb.get('deletedFormFields', [])
                                             for l in list(find_key(d, 'label'))[:1]],
            'fields': r['fields'],
        }
        specs[slug] = spec
        p = os.path.join(OUT, slug + '.json')
        json.dump(spec, open(p, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        written.append(p)

    # ---- contact form ----
    groups = {}
    for slug, rs in small.items():
        for r in rs:
            groups.setdefault(sig(r['fields']) + '|' + str(r['submit']) + '|' + json.dumps(r['trailing']), []).append(r)
    contact, crecs = None, []
    if groups:
        crecs = max(groups.values(), key=len)
        ref = next((x for x in crecs if x['slug'] == 'contact-10'), crecs[0])
        streams = set(json.dumps(x['toks']) for x in crecs)
        contact = {
            'slug': '_contact',
            'submit_label': ref['submit'],
            'success_message': ' '.join(ref['trailing']),
            'pages_with_form': sorted(x['slug'] for x in crecs),
            'identical_on_all_pages': len(streams) == 1 and len(groups) == 1,
            'form_element_ids': sorted(set(x['form'].get('id') or '' for x in crecs)),
            'inside_main_on_all_pages': all(x['in_main'] for x in crecs),
            'fields': ref['fields'],
        }
        p = os.path.join(OUT, '_contact.json')
        json.dump(contact, open(p, 'w', encoding='utf-8'), indent=2, ensure_ascii=False)
        written.append(p)

    # ---- verification: re-read each JSON, compare with the raw token stream of every page carrying it ----
    for p in written:
        d = json.load(open(p, encoding='utf-8'))
        srcs = crecs if d['slug'] == '_contact' else [quote[d['slug']]]
        nfj = len(d['fields'])
        noj = sum(len(f.get('options', [])) for f in d['fields'] if f['kind'].endswith('_group'))
        names = [f['name'] for f in d['fields']]
        for s in srcs:
            nf, no = count_stream(s['toks'])
            texts = [t[1] for t in s['toks'] if t[0] == 'T']
            miss = [f['label'] for f in d['fields'] if f['label'] not in texts]
            miss += [o for f in d['fields'] if f['kind'].endswith('_group') for o in f['options'] if o not in texts]
            acc = set(f['label'] for f in d['fields']) | set(o for f in d['fields'] for o in f.get('options', [])) | \
                set(x for f in d['fields'] for x in f.get('parts', [])) | set(['*']) | \
                set(f.get('help', '') for f in d['fields'])
            if d['slug'] == '_contact':
                acc.add(d['success_message'])
            unacc = [t for t in texts if t not in acc]
            nstar = texts.count('*')
            nreq = sum(1 for f in d['fields'] if f['required'])
            star_ok = (nstar == nreq) or d['slug'] == '_contact'      # contact form marks required on the input only
            ok = (nf == nfj and no == noj and not miss and not unacc and not s['warn'] and star_ok
                  and len(set(names)) == len(names) and d['submit_label'])
            verify.append('%-45s page %-42s json fields=%d options=%d required=%d | stream fields=%d options=%d stars=%d | %s' % (
                os.path.basename(p), s['slug'], nfj, noj, nreq, nf, no, nstar,
                'OK' if ok else 'MISMATCH missing=%r unaccounted=%r warn=%r' % (miss, unacc, s['warn'])))

    # ---- summary ----
    L.append('FORMS SUMMARY  (generated by tools/forms_build.py from original/html - do not edit by hand)')
    L.append('=' * 100)
    withform = set(quote) | set(small) | set(o['slug'] for o in others)
    L.append('Pages scanned: %d.  With a quote form: %d.  With the small contact form: %d.  With no <form> at all: %d.' % (
        len(pages), len(quote), len(small), len(pages) - len(withform)))
    L.append('')
    L.append('1. FIELD COUNTS')
    order = [LTD] + [s for s in quote if s != LTD]
    for slug in order:
        s = specs[slug]
        f = s['fields']
        kinds = {}
        for x in f:
            kinds[x['kind']] = kinds.get(x['kind'], 0) + 1
        L.append('  %-44s %-38s %2d fields (%2d required)  %s' % (slug + '.json', '"%s"' % s['title'], len(f),
                 sum(1 for x in f if x['required']), ', '.join('%s %d' % kv for kv in sorted(kinds.items()))))
    if contact:
        L.append('  %-44s %-38s %2d fields (%2d required)' % ('_contact.json', '"site contact form"', len(contact['fields']),
                 sum(1 for x in contact['fields'] if x['required'])))
    L.append('')
    L.append('2. CONTACT FORM')
    if contact:
        L.append('  Fields: ' + '; '.join(fdesc(f) for f in contact['fields']))
        L.append('  Submit label: %r.  Success text present in HTML: %r' % (contact['submit_label'], contact['success_message']))
        L.append('  Identical on every page that carries it (same token stream): %s' % contact['identical_on_all_pages'])
        L.append('  <form> element id(s): %s ; inside <main> on all pages: %s' % (
            ', '.join(contact['form_element_ids']), contact['inside_main_on_all_pages']))
        L.append('  Pages (%d): %s' % (len(contact['pages_with_form']), ', '.join(contact['pages_with_form'])))
        for rs in groups.values():
            if rs is not crecs:
                L.append('  VARIANT small form on: %s -> %s' % (', '.join(x['slug'] for x in rs), '; '.join(fdesc(f) for f in rs[0]['fields'])))
    for o in others:
        L.append('  UNCLASSIFIED extra form on %s (%d fields)' % (o['slug'], len(o['fields'])))
    L.append('')
    L.append('3. DIFF OF EACH QUOTE FORM AGAINST THE LONG TERM DISABILITY FORM')
    base = specs[LTD]['fields']
    bl = {}
    for f in base:
        bl.setdefault(f['label'].lower(), f)
    L.append('  Long Term Disability form, in order:')
    for k, f in enumerate(base, 1):
        L.append('    %2d. %s' % (k, fdesc(f)))
    for slug in order[1:]:
        s = specs[slug]
        L.append('')
        L.append('  --- %s  "%s"  (%d fields vs %d)' % (slug, s['title'], len(s['fields']), len(base)))
        here = []
        exact = set(f['label'].lower() for f in s['fields'])
        free = [b for b in base if b['label'].lower() not in exact]
        renamed = {}
        for f in s['fields']:                      # pair near-identical labels (reworded questions)
            if f['label'].lower() in bl:
                continue
            best = max(free, key=lambda b: difflib.SequenceMatcher(None, b['label'].lower(), f['label'].lower()).ratio()) if free else None
            if best is not None and difflib.SequenceMatcher(None, best['label'].lower(), f['label'].lower()).ratio() >= 0.72:
                renamed[id(f)] = best
                free.remove(best)
        gone = set()
        for f in s['fields']:
            b = renamed.get(id(f)) or bl.get(f['label'].lower())
            if b is None or (id(f) not in renamed and f['label'].lower() in here):
                L.append('    + ADDED    %s' % fdesc(f))
                continue
            ch = []
            if id(f) in renamed:
                gone.add(b['label'].lower())
                ch.append('REWORDED from %r' % b['label'])
            else:
                here.append(f['label'].lower())
                if b['label'] != f['label']:
                    ch.append('label capitalisation %r -> %r' % (b['label'], f['label']))
            if b['kind'] != f['kind']:
                ch.append('kind %s -> %s' % (b['kind'], f['kind']))
            if b['required'] != f['required']:
                ch.append('required %s -> %s' % (b['required'], f['required']))
            if b.get('options') != f.get('options'):
                ch.append('options {%s} -> {%s}' % (' | '.join(b.get('options', [])), ' | '.join(f.get('options', []))))
            if ch:
                L.append('    ~ CHANGED  %s: %s' % (f['label'], '; '.join(ch)))
        for f in base:
            if f['label'].lower() not in here and f['label'].lower() not in gone:
                L.append('    - REMOVED  %s' % fdesc(f))
        if here != [f['label'].lower() for f in base if f['label'].lower() in here]:
            L.append('    ! ORDER of the shared fields differs from the LTD form. Order here:')
            for k, f in enumerate(s['fields'], 1):
                L.append('        %2d. %s' % (k, f['label']))
    L.append('')
    L.append('4. PER-PAGE EXTRAS (from raw HTML / embedded Wix form definition)')
    for slug in order:
        s = specs[slug]
        L.append('  %s' % slug)
        L.append('    form name %r | <form aria-label> %r | <title> %r' % (s['title_raw'], s['form_aria_label'], s['page_title_tag']))
        L.append('    headings inside <main>: %r ; text in <main> outside the form: %r' % (s['page_headings'], s['intro_text']))
        L.append('    submit %r ; success (%s, shown %ss): %r' % (s['submit_label'], s['success_action'], s['success_message_seconds'], s['success_message']))
        L.append('    hidden fields: %r ; conditional rules: %d ; help texts: %r' % (s['hidden_fields'], s['conditional_rules'],
                 [(f['label'], f['help']) for f in s['fields'] if 'help' in f]))
        L.append('    deleted fields still listed in the definition (NOT rendered, not in the JSON spec): %r' % s['deleted_fields_in_definition'])
    L.append('')
    L.append('5. ODDITIES (auto-detected)')
    for slug in order:
        s = specs[slug]
        odd = []
        for f in s['fields']:
            if f.get('single_choice_likely'):
                odd.append('checkboxes used for a single-choice question: %r {%s}' % (f['label'], ' | '.join(f['options'])))
            if 'label_raw' in f:
                odd.append('label has stray whitespace in the definition: %r' % f['label_raw'])
            if f['kind'].endswith('_group') and len(set(o.lower() for o in f['options'])) != len(f['options']):
                odd.append('duplicate options in %r' % f['label'])
        labs = [f['label'].lower() for f in s['fields']]
        for l in sorted(set(x for x in labs if labs.count(x) > 1)):
            odd.append('duplicated field label: %r x%d' % (l, labs.count(l)))
        if s['title_raw'] != s['title']:
            odd.append('form name has stray whitespace: %r' % s['title_raw'])
        pt = s['page_title_tag'].split('|')[0].strip()
        if pt.lower() != s['title'].lower():
            odd.append('page <title> %r differs from form name %r' % (pt, s['title']))
        if not s['page_headings'] and not s['intro_text']:
            odd.append('no visible heading or intro text above the form (product name exists only as aria-label / <title>)')
        odd.extend(quote[slug]['mism'] + quote[slug]['warn'])
        L.append('  %s' % slug)
        for o in odd:
            L.append('    - %s' % o)
    L.append('  all quote forms')
    L.append('    - Date of birth "Month" dropdown options are not in the static HTML; January..December assumed (month_options).')
    L.append('    - The phone input has a country-code picker button in front of it (not modelled as a field).')
    L.append('')
    L.append('6. VERIFICATION (each JSON re-read and compared with the page token stream)')
    L.extend('  ' + v for v in verify)
    L.append('  RESULT: %s' % ('all OK' if verify and all(v.endswith('| OK') for v in verify) else 'MISMATCHES FOUND'))
    p = os.path.join(OUT, 'SUMMARY.txt')
    open(p, 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    written.append(p)
    print('\n'.join(L))
    print('\nwritten:')
    for w in written:
        print('  ' + os.path.relpath(w, ROOT))


if __name__ == '__main__':
    main()
