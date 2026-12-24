// The account form works independently, including when the map data is unavailable.
(() => {
  const atlas = document.querySelector('.atlas');
  const source = new URL(atlas.dataset.schools, document.baseURI);
  fetch(source, { credentials: 'omit' })
    .then((response) => {
      if (!response.ok) throw Error(response.status);
      return response.json();
    })
    .then(start)
    .catch((error) => {
      atlas.classList.remove('ready');
      atlas.querySelector('.tools').hidden = atlas.querySelector('.details').hidden = true;
      // A server without the list only has the map to show, which is no failure.
      atlas.querySelector('#mapHint').textContent =
        error.message === '404' ? '' : '航线暂时不可用，仍可正常登录';
    });
  function start(allSchools) {
    const byId = Object.fromEntries(allSchools.map((s) => [s.id, s]));
    const $ = (s) => document.querySelector(s),
      attr = (el, k, val) => el.setAttribute(k, val);
    const reduce = matchMedia('(prefers-reduced-motion: reduce)');
    const ns = 'http://www.w3.org/2000/svg';
    const slots = [
      [110, 210, 'sta'],
      [274, 149, 'har'],
      [466, 142, 'ox'],
      [188, 438, 'uch'],
      [353, 404, 'yal'],
      [575, 333, 'cam'],
    ];
    const primary = ['ox', 'har', 'cam', 'sta', 'icl', 'yal', 'edi', 'pri', 'mit', 'uch', 'ucl', 'col'];
    const order = [...primary, ...allSchools.map((s) => s.id).filter((id) => !primary.includes(id))];
    const shortNames = {
      mit: 'MIT',
      cit: 'Caltech',
      ucl: 'UCL',
      wus: 'WashU',
      lse: 'LSE',
      ucb: 'UC Berkeley',
      ucla: 'UCLA',
      ucsd: 'UCSD',
      cmu: 'CMU',
      usc: 'USC',
      unc: 'UNC',
      um: 'UMich',
      jhu: 'JHU',
      ut: 'UT Austin',
      pen: 'UPenn',
      kcl: 'KCL',
      icl: '帝国理工',
      nw: '西北大学',
      cor: '康奈尔',
      van: '范德堡',
      geo: '乔治敦',
      dar: '达特茅斯',
      uva: '弗吉尼亚',
      man: '曼彻斯特',
      pri: '普林斯顿',
      col: '哥伦比亚',
    };
    const alias = {
      ox: 'oxford 牛津',
      cam: 'cambridge',
      icl: 'imperial icl',
      har: '哈佛',
      sta: 'stanford',
      uch: 'uchicago 芝大',
      col: '哥大',
      ucb: '伯克利 ucb',
      pen: '宾大',
      lse: '伦敦政经',
      jhu: '约翰霍普金斯',
      pri: '普林',
      uf: 'uf',
      uva: 'uva',
      ut: '德州大学 德克萨斯',
      wus: '华大',
      usc: '南加大',
      kcl: '伦敦国王',
      ucsd: '圣地亚哥',
      um: '安娜堡 密大',
      ucla: '洛杉矶',
    };
    const dialog = $('#catalog'),
      input = $('#catalog input'),
      rows = $('.rows');
    const yearPicker = $('#year');
    const editions = [...new Set(allSchools.flatMap((s) => Object.keys(s.qs || {})))].sort();
    const current = String(new Date().getFullYear());
    let edition = editions.includes(current) ? current : editions[editions.length - 1];
    const qsFor = (s) => s.qs?.[edition] || '';
    const rankNumber = (s) => Number(qsFor(s).replace('=', '')) || Infinity;
    function displayRank() {
      const s = byId[chosen];
      if (!edition) {
        if (manual) $('#announcement').textContent = s.cn + '，' + s.city;
        return;
      }
      const raw = qsFor(s);
      const label = raw
        ? (raw.startsWith('=') ? '并列第 ' : '世界第 ') + raw.replace('=', '') + ' 名'
        : '暂无排名';
      $('#rank').textContent = label;
      if (manual) $('#announcement').textContent = s.cn + '，QS ' + edition + ' 世界大学排名，' + label;
    }
    let chosen = 'ox',
      paused = reduce.matches,
      manual = false,
      elapsed = 0,
      prior = 0,
      raf = 0,
      dist = 0,
      group = 'any',
      flight = 0;
    function sym(name, attrs) {
      const n = document.createElementNS(ns, name);
      for (const k in attrs) attr(n, k, attrs[k]);
      return n;
    }
    function pos(g, x, y) {
      attr(g, 'transform', 'translate(' + x + ',' + y + ')');
    }
    function textFor(id) {
      return shortNames[id] || byId[id].cn;
    }
    // The public map can ship with locations alone. An initial never requests a school logo.
    function initial(img, school) {
      const letter = school.en.replace(/^University of /, '').match(/[a-z]/i)?.[0].toUpperCase() || 'S';
      const svg = `<svg xmlns="${ns}" viewBox="0 0 64 64">
        <circle cx="32" cy="32" r="32" fill="${school.uk ? '#214565' : '#12594f'}"/>
        <circle cx="32" cy="32" r="27" fill="none" stroke="#e5c684" stroke-width="1.6"/>
        <text x="32" y="44" text-anchor="middle" fill="#fff9e7" font-family="Georgia,serif" font-size="36">${letter}</text>
      </svg>`;
      img.onerror = null;
      img.hidden = false;
      img.classList.remove('fit');
      img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
    }
    function mark(img, school) {
      if (!school.src) return initial(img, school);
      const url = new URL(school.src, source);
      if (url.origin !== source.origin) return initial(img, school);
      if (img.src !== url.href) {
        img.hidden = false;
        img.onerror = () => initial(img, school);
        img.src = url.href;
      }
      img.classList.toggle(
        'fit',
        ['mit', 'ucl', 'jhu', 'nw', 'um', 'ut', 'war', 'van', 'kcl', 'unc', 'usc'].includes(school.id),
      );
    }
    // The geographic points stay fixed. Six buttons sit around the clusters to keep the crests distinct.
    function glowDots() {
      const g = $('#lights');
      let seed = 1897;
      const r = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
      for (const s of allSchools) {
        const c = s.uk ? 1.3 : 2.35;
        g.append(
          sym('circle', { cx: s.x, cy: s.y, r: c * 6, fill: 'url(#teal)', opacity: 0.34 }),
          sym('circle', { cx: s.x, cy: s.y, r: c, fill: '#affff0', opacity: 0.76 }),
        );
      }
      for (let i = 0; i < 205; i++) {
        const p = byId[order[Math.floor(r() * order.length)]],
          r1 = r() * 26,
          d = r() * Math.PI * 2;
        const n = sym('circle', {
          cx: p.x + r1 * Math.cos(d),
          cy: p.y + 0.63 * r1 * Math.sin(d),
          r: 0.45 + 1.4 * r(),
          fill: i % 6 ? '#9affed' : '#ffdb96',
          class: 'diamond',
        });
        n.style.animationDelay = -r() * 4 + 's';
        g.append(n);
      }
    }
    function arc(s) {
      const dx = 868 - s.x,
        hi = s.uk ? 85 : s.x < 151 ? 148 : s.x < 249 ? 125 : 101;
      return (
        'M868 348 C' +
        (868 - dx * 0.25) +
        ' ' +
        (348 - hi * 1.14) +
        ' ' +
        (s.x + dx * 0.35) +
        ' ' +
        (s.y - hi) +
        ' ' +
        s.x +
        ' ' +
        s.y
      );
    }
    function slotOf(s) {
      const pinned = slots.findIndex((v) => v[2] === s.id);
      if (pinned !== -1) return pinned;
      if (s.uk) return s.x < 495 || s.y < 259 ? 2 : 5;
      if (s.x < 160) return 0;
      if (s.x < 247) return 3;
      return s.y < 310 ? 1 : 4;
    }
    const pins = slots.map(([x, y], i) => {
      const b = document.createElement('button');
      b.className = 'relay' + (i < 3 ? ' upper' : '');
      b.style.left = x / 10 + '%';
      b.style.top = y / 6.2 + '%';
      b.innerHTML = '<span class="medal"><img alt=""></span><span class="pintext"></span>';
      b.onclick = () => navigate(b.dataset.id, true);
      $('#pins').append(b);
      return b;
    });
    function updatePins(s) {
      const which = slotOf(s);
      $('#secondary').textContent = '';
      $('#leaders').textContent = '';
      slots.forEach(([x, y, id], i) => {
        const a = i === which ? s : byId[id],
          b = pins[i];
        b.dataset.id = a.id;
        attr(b, 'aria-pressed', i === which);
        attr(b, 'aria-label', '飞往' + a.cn);
        attr(b, 'aria-description', a.en);
        mark(b.querySelector('img'), a);
        b.querySelector('.pintext').textContent = textFor(a.id);
        $('#leaders').append(
          sym('line', {
            x1: x,
            y1: y,
            x2: a.x,
            y2: a.y,
            stroke: i === which ? '#ffdf94' : '#c9f1ee',
            'stroke-width': i === which ? 1.8 : 1.2,
          }),
        );
        $('#leaders').append(
          sym('circle', { cx: a.x, cy: a.y, r: 4.5, fill: '#c7fff3', stroke: '#96eee2' }),
        );
        if (i !== which) $('#secondary').append(sym('path', { d: arc(a) }));
      });
      return which;
    }
    function draw(progress) {
      const len = Math.max(0.1, progress * dist),
        path = $('#route'),
        here = path.getPointAtLength(len),
        p = path.getPointAtLength(Math.max(0, len - 1.2));
      const deg = 45 + (Math.atan2(here.y - p.y, here.x - p.x) * 180) / Math.PI;
      attr($('#plane'), 'transform', 'translate(' + here.x + ' ' + here.y + ') rotate(' + deg + ')');
      for (const g of [path, $('#glow')]) attr(g, 'stroke-dashoffset', dist - len);
      attr($('#arrival'), 'opacity', progress > 0.91 ? 1 : 0.46);
      attr($('#plane'), 'opacity', Math.max(0, Math.min(1, (1 - progress) * 20)));
    }
    let advanceTimer = 0,
      visible = true;
    function tick(now) {
      elapsed += prior ? Math.min(100, now - prior) : 0;
      prior = now;
      const t = Math.min(1, elapsed / flight);
      draw(t);
      if (t < 1) {
        raf = requestAnimationFrame(tick);
        return;
      }
      pins[slotOf(byId[chosen])].classList.add('fired');
      if (manual) {
        paused = true;
        showState();
        return;
      }
      advanceTimer = setTimeout(advance, 3250);
    }
    function advance() {
      if (atlas.querySelector('.relay:hover, .relay:focus, select:focus')) {
        advanceTimer = setTimeout(advance, 450);
        return;
      }
      navigate(primary[(primary.indexOf(chosen) + 1) % primary.length], false);
    }
    function schedule() {
      cancelAnimationFrame(raf);
      clearTimeout(advanceTimer);
      prior = 0;
      const suspended = !visible || document.hidden || dialog.open;
      atlas.classList.toggle('suspended', suspended);
      if (!paused && !suspended) raf = requestAnimationFrame(tick);
    }
    function showState() {
      document.body.classList.toggle('paused', paused);
      const b = $('#toggle');
      b.title = paused ? '播放动画' : '暂停动画';
      attr(b, 'aria-label', b.title);
    }
    function navigate(id, clicked) {
      const s = byId[id];
      chosen = id;
      manual = clicked;
      elapsed = 0;
      if (clicked) paused = reduce.matches;
      for (const p of pins) p.classList.remove('fired');
      updatePins(s);
      $('#zh').textContent = s.cn;
      $('#en').textContent = s.en;
      $('#city').textContent =
        (s.uk ? '英国' : '美国') + '  ·  ' + (!s.uk && s.city === '剑桥' ? '马萨诸塞州剑桥市' : s.city);
      mark($('#emblem'), s);
      displayRank();
      const path = arc(s);
      for (const el of [$('#trace'), $('#glow'), $('#route')]) attr(el, 'd', path);
      dist = $('#route').getTotalLength();
      flight = 2800 + dist * 2.75;
      for (const el of [$('#glow'), $('#route')]) attr(el, 'stroke-dasharray', dist + ' ' + (dist + 3));
      pos($('#arrival'), s.x, s.y);
      showState();
      draw(paused ? 1 : 0.002);
      schedule();
    }
    function walk(d) {
      navigate(order[(order.indexOf(chosen) + d + order.length) % order.length], true);
    }
    $('#back').onclick = () => walk(-1);
    $('#forward').onclick = () => walk(1);
    $('#replay').onclick = () => navigate(chosen, true);
    $('#toggle').onclick = () => {
      paused = !paused;
      if (!paused) {
        manual = false;
        if (elapsed >= flight) elapsed = 0;
        prior = 0;
      }
      showState();
      schedule();
    };
    document.addEventListener('visibilitychange', schedule);
    atlas.addEventListener('keydown', (e) => {
      if (e.target.closest('select') || e.altKey || e.ctrlKey || e.metaKey) return;
      if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
        e.preventDefault();
        walk(e.key === 'ArrowLeft' ? -1 : 1);
      }
    });
    if ('IntersectionObserver' in window) {
      new IntersectionObserver((entries) => {
        visible = entries[0].isIntersecting;
        schedule();
      }).observe(atlas);
    }
    reduce.addEventListener?.('change', (e) => {
      paused = e.matches;
      showState();
      if (paused) draw(1);
      schedule();
    });
    // A single QS edition controls both the active destination and the searchable list.
    for (const year of editions) {
      yearPicker.add(new Option(year, year));
      const button = document.createElement('button');
      button.textContent = year;
      button.dataset.edition = year;
      button.onclick = () => setEdition(year);
      $('.editions').append(button);
    }
    yearPicker.onchange = () => {
      manual = true;
      setEdition(yearPicker.value);
      // Cancel a pending automatic departure while the visitor compares editions.
      schedule();
    };
    function setEdition(year) {
      edition = year;
      document
        .querySelectorAll('[data-edition]')
        .forEach((b) => attr(b, 'aria-pressed', b.dataset.edition === year));
      $('#qs-source').href = 'https://www.topuniversities.com/world-university-rankings/' + year;
      $('#qs-source').textContent = 'QS ' + year + ' 榜单 ↗';
      yearPicker.value = year;
      displayRank();
      if (dialog.open) listSchools();
    }
    function listSchools() {
      const q = input.value.trim().toLowerCase();
      rows.textContent = '';
      const visible = allSchools.filter(
        (s) =>
          (group === 'any' || s.uk === (group === 'uk')) &&
          [s.cn, s.en, s.city, shortNames[s.id], alias[s.id]].join(' ').toLowerCase().includes(q),
      );
      if (edition) visible.sort((a, b) => rankNumber(a) - rankNumber(b));
      for (const s of visible) {
        const b = $('#schoolRow').content.firstElementChild.cloneNode(true);
        b.dataset.school = s.id;
        const description = [s.cn, s.en, s.city];
        const place = b.querySelector('.qs-place');
        if (edition) {
          const rank = qsFor(s),
            tied = rank.startsWith('='),
            label = rank ? '#' + rank.replace('=', '') : '暂无';
          place.querySelector('em').textContent = tied ? '并列' : '';
          place.append(label);
          description.push('QS ' + edition + ' 世界排名', tied ? '并列' : '', label);
        } else {
          place.hidden = true;
        }
        attr(b, 'aria-label', description.join(' '));
        b.querySelector('strong').textContent = s.cn;
        b.querySelector('small').textContent = s.en;
        b.querySelector('i').textContent = (s.uk ? '英国' : '美国') + ' · ' + s.city;
        mark(b.querySelector('img'), s);
        attr(b, 'aria-current', chosen === s.id);
        b.onclick = () => {
          dialog.close();
          navigate(s.id, true);
          pins[slotOf(s)].focus({ preventScroll: true });
        };
        rows.append(b);
      }
      if (!visible.length) rows.innerHTML = '<p>没有找到这所院校，试试英文校名或切换地区。</p>';
      rows.scrollTop = 0;
    }
    function filter(x) {
      group = x;
      document
        .querySelectorAll('[data-group]')
        .forEach((b) => attr(b, 'aria-pressed', b.dataset.group === x));
      listSchools();
    }
    for (const button of document.querySelectorAll('[data-group]')) {
      const group = button.dataset.group;
      const count = allSchools.filter((s) => group === 'any' || s.uk === (group === 'uk')).length;
      button.append(' ' + count);
      button.onclick = () => filter(group);
    }
    function openSchools() {
      if (dialog.open || !dialog.showModal) return;
      input.value = '';
      filter('any');
      dialog.showModal();
      schedule();
      if (innerWidth > 700) input.focus();
    }
    $('#all').onclick = openSchools;
    input.oninput = listSchools;
    input.onkeydown = (e) => {
      if (!e.isComposing && e.key === 'Enter' && rows.childElementCount === 1)
        rows.querySelector('button')?.click();
    };
    $('#close').onclick = () => dialog.close();
    dialog.onclose = schedule;
    dialog.onclick = (e) => {
      if (e.target === dialog) {
        let b = dialog.getBoundingClientRect();
        if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)
          dialog.close();
      }
    };
    atlas.classList.add('ready');
    $('.tools').hidden = $('.details').hidden = false;
    $('#all').hidden = !dialog.showModal;
    if (edition) {
      $('#mapHint').textContent = allSchools.every((s) => s.src)
        ? '点击校徽，查看航线和 QS 排名'
        : '点击院校，查看航线和 QS 排名';
      setEdition(edition);
    } else {
      $('.rank').hidden = $('.ranking-bar').hidden = $('#qs-source').hidden = true;
      attr(rows, 'aria-label', '院校列表');
      $('#mapHint').textContent = '点击院校，查看升学航线';
    }
    glowDots();
    navigate('ox', false);
    if (location.hash === '#schools') openSchools();
  }
})();
