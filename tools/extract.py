import sys, json, re, os, glob
from collections import Counter
from bs4 import BeautifulSoup, NavigableString, Tag

BASE = 'https://www.sourcebrokerage.com'


def clean(t):
    return re.sub(r'[ \t\r\n]+', ' ', t.replace('​', '').replace('\xa0', ' ')).strip()


def nospace(s):
    return s.replace(' ', '')


def inline(el):
    """inline html preserving a/strong/em/br/u"""
    out = []
    for c in el.children:
        if isinstance(c, NavigableString):
            out.append(str(c).replace('​', '').replace('&', '&amp;').replace('<', '&lt;'))
        elif isinstance(c, Tag):
            inner = inline(c)
            n = c.name
            st = nospace(c.get('style', ''))
            if n == 'br':
                out.append('<br>')
            elif n == 'a' and c.get('href'):
                out.append('<a href="%s">%s</a>' % (c['href'], inner))
            elif n in ('strong', 'b'):
                out.append('<strong>%s</strong>' % inner)
            elif n in ('em', 'i'):
                out.append('<em>%s</em>' % inner)
            elif 'font-weight:bold' in st or 'font-weight:700' in st:
                out.append('<strong>%s</strong>' % inner)
            elif 'text-decoration:underline' in st:
                out.append('<u>%s</u>' % inner)
            else:
                out.append(inner)
    return ''.join(out)


def imgsrc(img):
    src = img.get('src') or ''
    m = re.match(r'(https://static\.wixstatic\.com/media/[^/]+)', src)
    return m.group(1) if m else src


def walk(el, blocks):
    for c in el.children:
        if not isinstance(c, Tag):
            continue
        n = c.name
        if n in ('script', 'style', 'noscript', 'svg'):
            continue
        if n in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p'):
            html = re.sub(r'\s+', ' ', inline(c)).strip()
            txt = clean(c.get_text(' '))
            if txt:
                blocks.append({'t': n, 'html': html, 'text': txt, 'cls': ' '.join(c.get('class', []))})
            continue
        if n in ('ul', 'ol'):
            items = [re.sub(r'\s+', ' ', inline(li)).strip() for li in c.find_all('li', recursive=False)]
            items = [i for i in items if clean(BeautifulSoup(i, 'lxml').get_text())]
            if items:
                blocks.append({'t': n, 'items': items})
            continue
        if n == 'img':
            blocks.append({'t': 'img', 'src': imgsrc(c), 'alt': c.get('alt', ''), 'w': c.get('width'), 'h': c.get('height')})
            continue
        if n == 'form':
            fields = []
            for f in c.find_all(['input', 'textarea', 'select', 'label', 'button', 'legend']):
                d = {'tag': f.name, 'type': f.get('type'), 'name': f.get('name'), 'placeholder': f.get('placeholder'),
                     'required': f.has_attr('required') or f.get('aria-required') == 'true',
                     'text': clean(f.get_text(' ')), 'for': f.get('for'), 'id': f.get('id'), 'value': f.get('value')}
                if f.name == 'select':
                    d['options'] = [clean(o.get_text()) for o in f.find_all('option')]
                fields.append(d)
            blocks.append({'t': 'form', 'fields': fields, 'text': clean(c.get_text(' | '))})
            continue
        if n == 'a' and c.get('href') and not c.find(['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'img']):
            txt = clean(c.get_text(' '))
            if txt:
                blocks.append({'t': 'button', 'href': c['href'], 'text': txt, 'target': c.get('target')})
            continue
        if n == 'a' and c.get('href'):
            blocks.append({'t': 'linkopen', 'href': c['href']})
            walk(c, blocks)
            blocks.append({'t': 'linkclose'})
            continue
        if n == 'button':
            txt = clean(c.get_text(' '))
            if txt:
                blocks.append({'t': 'btn', 'text': txt})
            continue
        if n == 'iframe':
            blocks.append({'t': 'iframe', 'src': c.get('src') or c.get('data-src'), 'title': c.get('title')})
            continue
        if n == 'video':
            blocks.append({'t': 'video', 'src': c.get('src'), 'poster': c.get('poster')})
            continue
        if n == 'section':
            blocks.append({'t': 'section', 'id': c.get('id')})
        walk(c, blocks)


def meta(s, **kw):
    m = s.find('meta', attrs=kw)
    return m.get('content', '') if m else ''


def page(path):
    s = BeautifulSoup(open(path).read(), 'lxml')
    head = {'title': s.title.get_text() if s.title else '', 'desc': meta(s, name='description'),
            'ogimg': meta(s, property='og:image')}
    out = {'head': head}
    for part in ('header', 'main', 'footer'):
        el = s.find(part)
        b = []
        if el:
            walk(el, b)
        out[part] = b
    return out


for f in sorted(glob.glob('original/html/*.html')):
    slug = os.path.basename(f)[:-5]
    d = page(f)
    json.dump(d, open('original/json/%s.json' % slug, 'w'), indent=1, ensure_ascii=False)
    c = Counter(b['t'] for b in d['main'])
    print(slug, dict(c))
