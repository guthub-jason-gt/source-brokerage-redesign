"""List + download every image used on the original site into original/img/, write original/img/index.json"""
import json, glob, os, re, subprocess
from bs4 import BeautifulSoup

seen = {}
for f in sorted(glob.glob('original/json/*.json')):
    slug = os.path.basename(f)[:-5]
    d = json.load(open(f))
    for part in ('header', 'main', 'footer'):
        for b in d[part]:
            if b['t'] == 'img' and b['src']:
                seen.setdefault(b['src'], {'alt': b['alt'], 'w': b['w'], 'h': b['h'], 'pages': []})['pages'].append(slug + ':' + part)
# background images (wix bg media) from raw html
for f in sorted(glob.glob('original/html/*.html')):
    slug = os.path.basename(f)[:-5]
    h = open(f).read()
    for m in set(re.findall(r'https://static\.wixstatic\.com/media/[A-Za-z0-9_~.\-]+', h)):
        if m not in seen:
            seen[m] = {'alt': '', 'w': None, 'h': None, 'pages': []}
        if (slug + ':raw') not in seen[m]['pages'] and not any(p.startswith(slug + ':') for p in seen[m]['pages']):
            seen[m]['pages'].append(slug + ':raw')
os.makedirs('original/img', exist_ok=True)
out = {}
for src, meta in seen.items():
    name = src.rsplit('/', 1)[-1].replace('~', '_')
    path = 'original/img/' + name
    if not os.path.exists(path):
        subprocess.run(['curl', '-sL', '-A', 'Mozilla/5.0', '-o', path, src])
    size = os.path.getsize(path) if os.path.exists(path) else 0
    meta['file'] = name
    meta['bytes'] = size
    out[src] = meta
    print(name, size, meta['alt'], meta['w'], meta['h'], len(meta['pages']), meta['pages'][:3])
json.dump(out, open('original/img/index.json', 'w'), indent=1)
