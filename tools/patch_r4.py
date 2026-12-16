"""Fourth-pass edits to build.py (kept for the record)."""
p = 'build.py'
s = open(p).read()


def rep(old, new):
    global s
    assert old in s, old[:60]
    s = s.replace(old, new, 1)


# quote forms: a short field that would sit alone on its row takes the full row
rep("""    last = None
    for i, f in enumerate(spec['fields']):""", """    last = None
    solo = set()
    if 'quote' in cls:
        F = spec['fields']

        def is_wide(f):
            return f['kind'] not in ('text', 'email', 'tel', 'date') or len(fx(slug, f['label'])) > 58

        col, prev_g = 0, None
        for i, f in enumerate(F):
            g = form_group(fx(slug, f['label']))
            if prev_g and g != prev_g:
                col = 0
            prev_g = g
            if is_wide(f):
                col = 0
                continue
            if col == 1:
                col = 0
                continue
            nxt = F[i + 1] if i + 1 < len(F) else None
            if nxt is None or is_wide(nxt) or form_group(fx(slug, nxt['label'])) != g:
                solo.add(i)
            else:
                col = 1
    for i, f in enumerate(spec['fields']):""")
rep("        long = ' wide' if len(raw) > 58 else ''", "        long = ' wide' if (len(raw) > 58 or i in solo) else ''")
rep("""            o.append('<fieldset class="field date%s"><legend>""", """            o.append('<fieldset class="field date%s%s"><legend>""")
rep("""                     % (sep, lab, star, esc(parts[0]), name, r, opts,""", """                     % (sep, ' wide' if i in solo else '', lab, star, esc(parts[0]), name, r, opts,""")

# glossary: the whole alphabet, with letters that have no terms shown quietly
rep("""  <nav class="az" aria-label="Glossary letters">%s</nav>
</div>''' % ''.join('<a href="#letter-%s">%s</a>' % (l.lower(), l) for l in letters)""",
    """  <nav class="az" aria-label="Glossary letters">%s</nav>
</div>''' % ''.join(('<a href="#letter-%s">%s</a>' % (l.lower(), l)) if l in letters else '<span aria-hidden="true">%s</span>' % l for l in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ')""")

# home About: the second paragraph sits in the right column under the foot of the mark
rep("""    <div>
      <h2 class="eyebrow" data-reveal>%s</h2>
      <p class="big" data-reveal style="--d:1">%s</p>
      <p class="big-2" data-reveal style="--d:2">%s</p>
    </div>
  </div>
</section>""", """    <div>
      <h2 class="eyebrow" data-reveal>%s</h2>
      <p class="big" data-reveal style="--d:1">%s</p>
    </div>
    <p class="big-2" data-reveal style="--d:2">%s</p>
  </div>
</section>""")
s = s.replace("V = '50'", "V = '60'")
open(p, 'w').write(s)
print('patched r4')
