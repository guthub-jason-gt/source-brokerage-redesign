(function () {
  var d = document, root = d.documentElement;
  var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
  var $ = function (s, c) { return (c || d).querySelector(s); };
  var $$ = function (s, c) { return [].slice.call((c || d).querySelectorAll(s)); };

  // header state, reading progress, photo drift
  var bar = $('.progress i'), photo = $('.photo-band'), pimg = photo && $('img', photo), ticking = false;
  function onScroll() {
    if (ticking) return; ticking = true;
    requestAnimationFrame(function () {
      var y = window.scrollY || 0, vh = window.innerHeight;
      root.classList.toggle('scrolled', y > 24);
      if (bar) { var max = root.scrollHeight - vh; bar.style.setProperty('--p', max > 0 ? Math.min(1, y / max) : 0); }
      if (pimg && !reduce) {
        var r = photo.getBoundingClientRect();
        if (r.bottom > 0 && r.top < vh) pimg.style.setProperty('--py', ((r.top + r.height / 2 - vh / 2) / vh * -9).toFixed(2) + '%');
      }
      ticking = false;
    });
  }
  window.addEventListener('scroll', onScroll, { passive: true }); onScroll();

  // mobile menu
  var mb = $('.menu-btn');
  if (mb) {
    var setNav = function (open) { root.classList.toggle('nav-open', open); mb.setAttribute('aria-expanded', open ? 'true' : 'false'); };
    mb.addEventListener('click', function () { setNav(!root.classList.contains('nav-open')); });
    $$('.site-nav a').forEach(function (a) { a.addEventListener('click', function () { setNav(false); }); });
    d.addEventListener('keydown', function (e) { if (e.key === 'Escape') setNav(false); });
  }

  // reveal on scroll (once)
  var items = $$('[data-reveal]');
  if (reduce || !('IntersectionObserver' in window)) {
    items.forEach(function (el) { el.classList.add('in'); });
  } else {
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('in'); io.unobserve(e.target); } });
    }, { rootMargin: '0px 0px -6% 0px', threshold: 0.05 });
    items.forEach(function (el) { io.observe(el); });
    setTimeout(function () { items.forEach(function (el) { if (el.getBoundingClientRect().top < window.innerHeight) el.classList.add('in'); }); }, 900);
  }

  // photographs arrive in black and white and warm to colour once
  var pics = $$('.pic, .model-pic');
  if (pics.length) {
    if (reduce || !('IntersectionObserver' in window)) pics.forEach(function (el) { el.classList.add('lit'); });
    else {
      var po = new IntersectionObserver(function (es) {
        es.forEach(function (e) { if (e.isIntersecting) { setTimeout(function () { e.target.classList.add('lit'); }, 350); po.unobserve(e.target); } });
      }, { threshold: 0.45 });
      pics.forEach(function (el) { po.observe(el); });
    }
  }

  // table of contents: current section, in both directions
  var toc = $('.toc'), tlinks = $$('.toc a');
  if (tlinks.length) {
    var heads = tlinks.map(function (a) { return d.getElementById(a.getAttribute('href').slice(1)); });
    var now = $('.toc-now'), cur = -1, mq = window.matchMedia('(max-width: 960px)');
    var syncOpen = function () { if (mq.matches) toc.removeAttribute('open'); else toc.setAttribute('open', ''); };
    syncOpen(); (mq.addEventListener ? mq.addEventListener('change', syncOpen) : mq.addListener(syncOpen));
    var spy = function () {
      var line = window.innerHeight * 0.3, idx = -1;
      for (var i = 0; i < heads.length; i++) { if (heads[i] && heads[i].getBoundingClientRect().top <= line) idx = i; else break; }
      if (idx !== cur) {
        if (cur > -1) tlinks[cur].classList.remove('on');
        cur = idx;
        if (cur > -1) tlinks[cur].classList.add('on');
        if (now) now.textContent = cur > -1 ? tlinks[cur].textContent : '';
      }
    };
    window.addEventListener('scroll', function () { requestAnimationFrame(spy); }, { passive: true }); spy();
    tlinks.forEach(function (a) { a.addEventListener('click', function () { if (mq.matches) toc.removeAttribute('open'); }); });
  }

  // glossary: letter highlight + type-to-filter
  var az = $$('.az a'), q = $('.gloss-q');
  if (az.length) {
    var letters = az.map(function (a) { return d.getElementById(a.getAttribute('href').slice(1)); });
    var lcur = -1;
    var lspy = function () {
      var line = 200, idx = -1;
      for (var i = 0; i < letters.length; i++) { if (letters[i] && !letters[i].hidden && letters[i].getBoundingClientRect().top <= line) idx = i; }
      if (idx !== lcur) { if (lcur > -1) az[lcur].classList.remove('on'); lcur = idx; if (lcur > -1) az[lcur].classList.add('on'); }
    };
    window.addEventListener('scroll', function () { requestAnimationFrame(lspy); }, { passive: true }); lspy();
    if (q) {
      var entries = $$('.entry'), none = $('.gloss-none');
      q.addEventListener('input', function () {
        var v = q.value.trim().toLowerCase(), any = false;
        entries.forEach(function (en) { var hit = !v || en.getAttribute('data-term').indexOf(v) > -1 || (v.length > 3 && en.textContent.toLowerCase().indexOf(v) > -1); en.hidden = !hit; if (hit) any = true; });
        letters.forEach(function (h, i) {
          var has = false, n = h.nextElementSibling;
          while (n && !n.classList.contains('letter')) { if (n.classList.contains('entry') && !n.hidden) { has = true; break; } n = n.nextElementSibling; }
          h.hidden = !has; az[i].classList.toggle('off', !has);
        });
        if (none) none.hidden = any;
      });
    }
    if (location.hash && location.hash.indexOf('#t-') === 0) {
      var t = d.getElementById(location.hash.slice(1));
      if (t && t.parentNode) t.parentNode.classList.add('hit');
    }
  }

  // glossary terms inside articles: a small definition card
  var gls = $$('a.gl');
  if (gls.length) {
    var pop = d.createElement('div'); pop.className = 'gl-pop'; pop.setAttribute('role', 'tooltip'); d.body.appendChild(pop);
    var hideT, open = null;
    var show = function (a) {
      clearTimeout(hideT); open = a;
      pop.innerHTML = '';
      var b = d.createElement('b'); b.textContent = a.textContent; pop.appendChild(b);
      pop.appendChild(d.createTextNode(a.getAttribute('data-def') || ''));
      var more = d.createElement('a'); more.href = a.getAttribute('href'); more.textContent = 'Glossary'; pop.appendChild(d.createElement('br')); pop.appendChild(more);
      var r = a.getBoundingClientRect(), pw = Math.min(360, window.innerWidth - 32);
      pop.style.width = pw + 'px';
      var left = Math.max(16, Math.min(window.innerWidth - pw - 16, r.left + r.width / 2 - pw / 2));
      pop.style.left = (left + window.scrollX) + 'px';
      pop.style.top = (r.bottom + window.scrollY + 10) + 'px';
      pop.classList.add('show');
      var ph = pop.offsetHeight;
      if (r.bottom + 10 + ph > window.innerHeight && r.top - ph - 10 > 70) pop.style.top = (r.top + window.scrollY - ph - 10) + 'px';
    };
    var hide = function () { hideT = setTimeout(function () { pop.classList.remove('show'); open = null; }, 160); };
    gls.forEach(function (a) {
      a.addEventListener('mouseenter', function () { show(a); });
      a.addEventListener('mouseleave', hide);
      a.addEventListener('focus', function () { show(a); });
      a.addEventListener('blur', hide);
      a.addEventListener('click', function (e) { if (window.matchMedia('(hover: none)').matches && open !== a) { e.preventDefault(); show(a); } });
    });
    pop.addEventListener('mouseenter', function () { clearTimeout(hideT); });
    pop.addEventListener('mouseleave', hide);
    d.addEventListener('click', function (e) { if (open && !e.target.closest('a.gl') && !e.target.closest('.gl-pop')) { pop.classList.remove('show'); open = null; } });
  }

  // forms
  $$('form[data-preview-form]').forEach(function (f) {
    var isQuote = f.classList.contains('form-quote');
    var reqFields = $$('.field', f).filter(function (fl) { return fl.hasAttribute('data-required') || $('[required]', fl); });
    var filled = function (fl) {
      var ok = true;
      $$('input[required],textarea[required],select[required]', fl).forEach(function (i) {
        if (i.type === 'checkbox' ? !i.checked : !String(i.value).trim()) ok = false;
        if (i.type === 'email' && i.value && !/^\S+@\S+\.\S+$/.test(i.value)) ok = false;
      });
      if (fl.hasAttribute('data-required') && !$('input:checked', fl)) ok = false;
      return ok;
    };
    var prog = null;
    if (isQuote && reqFields.length > 6) {
      prog = d.createElement('div'); prog.className = 'form-progress'; prog.setAttribute('aria-hidden', 'true');
      prog.innerHTML = '<span></span><i></i>';
      f.parentNode.insertBefore(prog, f);
    }
    var update = function () {
      if (!prog) return;
      var n = reqFields.filter(filled).length;
      prog.firstChild.textContent = n + ' of ' + reqFields.length + ' required';
      prog.style.setProperty('--p', n / reqFields.length);
    };
    update();
    var clear = function (e) { var fl = e.target.closest('.field'); if (fl) fl.classList.remove('invalid'); update(); };
    f.addEventListener('input', clear); f.addEventListener('change', clear);

    f.addEventListener('submit', function (e) {
      e.preventDefault();
      var bad = null;
      reqFields.forEach(function (fl) { var ok = filled(fl); fl.classList.toggle('invalid', !ok); if (!ok && !bad) bad = fl; });
      var note = $('.form-note', f);
      note.innerHTML = '';
      if (bad) {
        note.textContent = 'Please complete the highlighted fields.'; note.classList.add('show');
        bad.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'center' });
        var i = $('input,textarea,select', bad); if (i) i.focus({ preventScroll: true });
        return;
      }
      // gather answers in page order
      var lines = [];
      $$('.field', f).forEach(function (fl) {
        var lab = $('legend, label', fl); if (!lab || fl.classList.contains('submit')) return;
        var name = lab.textContent.replace(/\s*\*\s*$/, '').trim(), val = '';
        if (fl.classList.contains('date')) val = $$('select,input', fl).map(function (x) { return x.value; }).filter(Boolean).join(' ');
        else if (fl.classList.contains('choice')) val = $$('input:checked', fl).map(function (x) { return x.value; }).join(', ');
        else if (fl.classList.contains('consent')) val = $('input', fl).checked ? 'Yes' : 'No';
        else { var inp = $('input,textarea,select', fl); val = inp ? inp.value.trim() : ''; }
        if (val) lines.push(name + ': ' + val);
      });
      var subject = f.getAttribute('data-title') || 'Website request';
      var href = 'mailto:quotes@sourcebrokerage.com?subject=' + encodeURIComponent(subject) + '&body=' + encodeURIComponent(lines.join('\n'));
      var h = d.createElement('strong'); h.textContent = 'Ready to send.';
      var a = d.createElement('a'); a.className = 'btn btn-dark'; a.href = href;
      a.innerHTML = '<span>Send by email</span>';
      var p = d.createElement('p'); p.className = 'small';
      p.textContent = 'This is a design preview, so the form is not connected to Source Brokerage\u2019s inbox yet. The button opens an email to quotes@sourcebrokerage.com with everything you entered.';
      note.appendChild(h); note.appendChild(a); note.appendChild(p); note.classList.add('show');
    });
  });
})();
