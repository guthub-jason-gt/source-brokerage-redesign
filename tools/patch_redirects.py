"""Teach build.py to carry the old addresses Wix forwards today (kept for the record)."""
p = 'build.py'
s = open(p).read()
if 'def build_redirects' not in s:
    s = s.replace("HUBS = ['disability-insurance-resources'", '''def build_redirects():
    """old page addresses that the live site forwards today: a small forwarding page for each, plus a rules file for hosts that support real redirects"""
    p = 'redirects/redirects.json'
    if not os.path.exists(p):
        return 0
    rules = []
    for r in json.load(open(p))['forwarded']:
        old = r['old'].strip('/')
        new = r['to'].strip('/')
        if not old or '/' in old or '.' in old or not os.path.exists(os.path.join(SITE, (new or 'index') + '.html')):
            continue
        target = new or './'
        open(os.path.join(SITE, old + '.html'), 'w').write(
            '<!doctype html>\\n<html lang="en">\\n<head>\\n<meta charset="utf-8">\\n<title>Source Brokerage</title>\\n'
            '<meta name="robots" content="noindex, nofollow">\\n<link rel="canonical" href="%s/%s">\\n'
            '<meta http-equiv="refresh" content="0; url=%s">\\n</head>\\n<body>\\n<p><a href="%s">This page has moved.</a></p>\\n</body>\\n</html>\\n'
            % (BASE, new, target, target))
        rules.append('/%s  /%s  301' % (old, new))
    open(os.path.join(SITE, '_redirects'), 'w').write('\\n'.join(rules) + ('\\n' if rules else ''))
    return len(rules)


HUBS = ['disability-insurance-resources\'''', 1)
    s = s.replace("    json.dump(sorted(set(NOTES)), open('content/build-notes.json', 'w'), indent=1)",
                  "    nred = build_redirects()\n    json.dump(sorted(set(NOTES)), open('content/build-notes.json', 'w'), indent=1)\n    print('old addresses carried:', nred)", 1)
    open(p, 'w').write(s)
    print('build.py patched')
else:
    print('already patched')
