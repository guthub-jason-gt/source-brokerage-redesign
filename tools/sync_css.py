"""site.css = base (everything before the r3 marker) + src/r3.css"""
c = open('src/site.css').read()
i = c.index('/* ================= r3')
open('src/site.css', 'w').write(c[:i] + open('src/r3.css').read())
print('css synced')
