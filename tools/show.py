import json, sys
for slug in sys.argv[1:]:
    d = json.load(open('original/json/%s.json' % slug))
    print('=' * 20, slug, '|', d['head']['title'], '|', d['head']['desc'][:200])
    for b in d['main']:
        t = b['t']
        if t in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p'):
            print('%s: %s' % (t, b['html'][:260]))
        elif t in ('ul', 'ol'):
            for i in b['items']:
                print('  %s- %s' % (t, i[:160]))
        elif t == 'img':
            print('IMG', b['src'][-50:], '|', b['alt'], b['w'], b['h'])
        elif t == 'button':
            print('BUTTON [%s] -> %s' % (b['text'], b['href']))
        elif t == 'form':
            print('FORM:')
            for f in b['fields']:
                if f['tag'] in ('label', 'legend') and f['text']:
                    print('   label:', f['text'][:90])
                elif f['tag'] in ('input', 'textarea', 'select'):
                    print('   %s type=%s name=%s ph=%s req=%s val=%s %s' % (f['tag'], f['type'], f['name'], f['placeholder'], f['required'], f.get('value'), f.get('options') or ''))
                elif f['tag'] == 'button':
                    print('   button:', f['text'])
        else:
            print(t.upper(), {k: v for k, v in b.items() if k != 't'})
