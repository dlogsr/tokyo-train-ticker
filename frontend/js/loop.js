/* Loop mode — JR E235 in-train display for the Yamanote line.
 *
 * Pure rendering: LoopView.render(svg, snapshot, opts) draws a 320×220 scene
 * into an <svg>. Coordinates are fixed pixels so the Pi's renderer can mirror
 * them one-to-one.
 *   view:   'map'   — fixed two-row loop; the train moves around it
 *           'strip' — curved band with the next five stops + transfers,
 *                     mirrored for the outer loop
 *           'both'  — map above strip, for tall screens (320×378)
 *   tick:   header language step (kana → kanji → English; no kana when stopped)
 *   bodyEn: English body labels (the real display alternates these separately)
 *   wipe:   animate the strip's band from grey to green
 *   theme:  'light' (as on the train) or 'dark'
 *   pensta: the current strip routine: 'wave', 'conductor' or 'waddle'
 */
const LoopView = (() => {
  const W = 320, H = 220, HEAD_H = 62, N = 30;
  const YELLOW = '#f7b519', INK = '#1c2026';   // INK: text on bubbles, badges and the band
  const THEMES = {
    light: {head: '#2c2f2d', body: '#eceef6', text: INK, note: '#4a4f58', green: '#62b33a', edge: '#3f8a22', grey: '#8b9098', red: '#8e1420', chip: '#fff'},
    dark:  {head: '#1b1e21', body: '#0b0d10', text: '#dfe3e8', note: '#7d848e', green: '#4a932b', edge: '#2f6619', grey: '#454a52', red: '#a3182a', chip: '#dfe3e8'},
  };
  let th = THEMES.light;                       // set by render()
  const FONT = "'Noto Sans', 'Noto Sans JP', sans-serif";   // Noto Sans JP lacks ō/ū
  const MAJOR = new Set(['JY01', 'JY05', 'JY13', 'JY17', 'JY20', 'JY25']);
  const MAX_MIN = 30;                       // beyond this the map shows plain dots
  const BADGE_CODE = {JH: 'JS'};            // app code → official Shonan-Shinjuku symbol

  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const _ctx = document.createElement('canvas').getContext('2d');
  function textW(text, size, weight = 700) {
    _ctx.font = `${weight} ${size}px ${FONT}`;
    return _ctx.measureText(text).width;
  }
  function fitSize(text, maxW, size, weight = 700) {
    const w = textW(text, size, weight);
    return w > maxW ? Math.floor(size * maxW / w * 2) / 2 : size;
  }
  const txt = (x, y, s, size, fill, {bold = false, anchor = 'start', extra = ''} = {}) =>
    `<text x="${x}" y="${y}" font-family="${FONT}" font-size="${size}" fill="${fill}" font-weight="${bold ? 700 : 400}" text-anchor="${anchor}" ${extra}>${esc(s)}</text>`;

  // Two-kanji names are spread out: 神 田
  const spread = name => [...name].length === 2 ? [...name].join('　') : name;

  function jyBadge(x, y, code, size) {
    const w = size, h = size * 1.12;
    return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${size * 0.13}" fill="${th.chip}" stroke="${th.green}" stroke-width="${size * 0.1}"/>`
      + txt(x + w / 2, y + h * 0.43, 'JY', size * 0.36, INK, {bold: true, anchor: 'middle'})
      + txt(x + w / 2, y + h * 0.87, code.slice(2), size * 0.47, INK, {bold: true, anchor: 'middle'});
  }

  // ── Header ────────────────────────────────────────────────────────────────

  const LABELS = {
    kana:  {next: 'つぎは', arriving: 'まもなく', stopped: 'ただいま'},
    kanji: {next: '次は',   arriving: 'まもなく', stopped: 'ただいま'},
    en:    {next: 'Next',   arriving: 'Arriving at', stopped: 'Now stopping at'},
  };

  function header(snap, tick) {
    const t = snap.tracked, st = snap.stations, next = st[t.next_idx];
    const seq = t.phase === 'stopped' ? ['kanji', 'en'] : ['kana', 'kanji', 'en'];
    const lang = seq[tick % seq.length];
    const bound = t.bound_for.map(i => st[i]);
    let s = `<rect width="${W}" height="${HEAD_H}" fill="${th.head}"/>`;

    if (lang === 'en') {
      s += txt(5, 27, 'Bound for', 7, '#aeb1b0');
      bound.forEach((b, i) => {
        const line = b.name_en + (i < bound.length - 1 ? ' &' : '');
        s += txt(5, 39 + i * 12, line, fitSize(line, 78, 10.5, 400), '#fff');
      });
    } else {
      const line = bound.map(b => b.name_ja).join('・');
      s += txt(82, 40, line, fitSize(line, 78, 15, 400), '#fff', {anchor: 'end'});
      s += txt(82, 53, '方面', 8.5, '#fff', {anchor: 'end'});
    }
    s += `<rect x="86" y="4" width="11" height="${HEAD_H - 8}" fill="${th.green}"/>`;

    s += txt(102, 14, LABELS[lang][t.phase], 10.5, '#fff');
    if (next.abbr) s += txt(115, 25, next.abbr, 8.5, '#fff', {bold: true, anchor: 'middle'});
    s += jyBadge(103, 29, next.code, 24);

    const name = lang === 'en' ? next.name_en : lang === 'kana' ? next.name_kana : spread(next.name_ja);
    s += txt(224, 54, name, fitSize(name, 182, lang === 'en' ? 31 : 33), '#fff', {bold: true, anchor: 'middle'});

    const clk = new Date().toLocaleTimeString('ja-JP', {timeZone: 'Asia/Tokyo', hour: '2-digit', minute: '2-digit'});
    s += txt(262, 14, clk, 11, '#e6e7e9', {anchor: 'end'});
    const delay = t.delay_min > 0 ? ` +${t.delay_min}m` : '';
    s += txt(316, 11, `${snap.demo ? 'DEMO ' : ''}${t.train_number}${delay}`, 7, t.delay_min > 0 ? '#ffb347' : '#a5a8a7', {anchor: 'end'});
    // Moon / sun: tapping the header switches the theme
    s += `<circle cx="312" cy="19" r="3.2" fill="#a5a8a7"/>`;
    if (th === THEMES.light) s += `<circle cx="313.6" cy="18" r="2.9" fill="${th.head}"/>`;
    return s;
  }

  const bodyBg = () => `<rect y="${HEAD_H}" width="${W}" height="${H - HEAD_H}" fill="${th.body}"/>`;

  // Points along +x before rotation. Moving: blinking chevron. Stopped: pentagon with a dot.
  function trainMarker(x, y, angleDeg, half, stopped) {
    const h = half, g = `<g transform="translate(${x},${y}) rotate(${angleDeg})">`;
    if (stopped) {
      return `${g}<polygon points="${-h},${-h} ${h * 0.6},${-h} ${h * 1.3},0 ${h * 0.6},${h} ${-h},${h}" fill="${th.red}" stroke="#fff" stroke-width="1"/>
        <circle r="${h * 0.32}" fill="#fff"/></g>`;
    }
    return `${g}<polygon class="loop-blink" points="${-h * 0.7},${-h} ${h * 0.1},${-h} ${h * 0.7},0 ${h * 0.1},${h} ${-h * 0.7},${h} ${-h * 0.1},0" fill="${th.red}"/></g>`;
  }

  function note(en, x, anchor, wrap = false) {
    const parts = en
      ? ['Transfer and waiting times are not included.', 'Times may differ by train.']
      : ['のりかえ、待合せ時間は含まれません。', '電車により多少時間が異なります。'];
    const lines = wrap ? parts : [parts.join(en ? ' ' : '')];
    return lines.map((line, i) => txt(x, 217 - 6 * (lines.length - 1 - i), line, 5, th.note, {anchor})).join('');
  }

  // ── Loop map ──────────────────────────────────────────────────────────────

  const XL = 24, XR = 296, T = 121, B = 149, CY = (T + B) / 2, R = (B - T) / 2;
  const DX = (XR - XL) / 14, TRACK = 11;

  // Slot 0..14: bottom row right→left (Tokyo…Shinjuku); 15..29: top row left→right
  // (Shin-Okubo…Kanda). The ends are semicircles.
  function slotXY(s) {
    s = ((s % N) + N) % N;
    if (s <= 14) return [XR - s * DX, B];
    if (s < 15) { const a = Math.PI / 2 + (s - 14) * Math.PI; return [XL + R * Math.cos(a), CY + R * Math.sin(a)]; }
    if (s <= 29) return [XL + (s - 15) * DX, T];
    const a = -Math.PI / 2 + (s - 29) * Math.PI;
    return [XR + R * Math.cos(a), CY + R * Math.sin(a)];
  }
  const slotOf = idx => (N - idx) % N;

  function verticalLabel(x, yEdge, name, up, bold) {
    // Kanji stacked vertically; long names take two columns, read right to left.
    const chars = [...name.replace(/ー/g, '｜')];
    const cols = chars.length > 5 ? [chars.slice(0, 2), chars.slice(2)] : [chars];
    const size = cols.length > 1 ? 6.2 : 9, step = size + 0.4;
    return cols.map((col, ci) => {
      const cx = x + (cols.length === 1 ? 0 : ci === 0 ? 4 : -3.5);
      return col.map((ch, k) => {
        const y = up ? yEdge - (col.length - k - 1) * step : yEdge + (k + 1) * step - 1;
        return txt(cx, y, ch, size, th.text, {bold, anchor: 'middle'});
      }).join('');
    }).join('');
  }

  function diagonalLabel(x, yEdge, name, up, bold) {
    const y = up ? yEdge : yEdge + 4;
    return txt(0, 0, name, fitSize(name, 54, 7.5, bold ? 700 : 400), th.text,
      {bold, anchor: up ? 'start' : 'end', extra: `transform="translate(${x + (up ? 1 : 3)},${y}) rotate(-60)"`});
  }

  function mapView(snap, en) {
    const t = snap.tracked, st = snap.stations, stopped = t.phase === 'stopped';
    const eta = new Map(t.etas.map(e => [e.idx, e.min]));
    const slotDir = t.direction === 'inner' ? -1 : 1;
    let s = `<rect x="${XL - R}" y="${T}" width="${XR - XL + 2 * R}" height="${B - T}" rx="${R}" fill="none" stroke="${th.green}" stroke-width="${TRACK}"/>`;

    // White notches at both ends point the way the train runs
    [[XL - R, slotDir], [XR + R, -slotDir]].forEach(([x, up]) => {
      const d = up > 0 ? -3 : 3;
      s += `<polyline points="${x - TRACK / 2},${CY - d / 2} ${x},${CY + d / 2} ${x + TRACK / 2},${CY - d / 2}" fill="none" stroke="#fff" stroke-width="1.2"/>`;
    });

    const lastMin = t.etas.filter(e => e.min <= MAX_MIN).slice(-1)[0];
    st.forEach((station, i) => {
      const slot = slotOf(i), top = slot >= 15, [x, y] = slotXY(slot);
      s += (en ? diagonalLabel : verticalLabel)(x, top ? T - 10 : B + 10, en ? station.name_en : station.name_ja, top, MAJOR.has(station.code));
      if (i === t.next_idx && stopped) return;            // the marker sits here
      const m = eta.get(i);
      if (m !== undefined && m <= MAX_MIN) {
        s += `<circle cx="${x}" cy="${y}" r="6.4" fill="${i === t.next_idx ? YELLOW : th.chip}"/>`;
        s += txt(x, y + 3, m, 8, INK, {bold: true, anchor: 'middle'});
        if (lastMin && i === lastMin.idx) s += txt(x + DX / 2, y + 5, en ? '(min)' : '(分)', 3.6, INK, {anchor: 'middle'});
      } else {
        s += `<circle cx="${x}" cy="${y}" r="2.4" fill="${th.chip}"/>`;
      }
    });

    const ts = slotOf(t.next_idx) - (stopped ? 0 : 0.5 * slotDir);
    const [mx, my] = slotXY(ts), [ax, ay] = slotXY(ts + 0.02 * slotDir), [bx, by] = slotXY(ts - 0.02 * slotDir);
    const ang = Math.atan2(ay - by, ax - bx) * 180 / Math.PI;
    s += trainMarker(mx, my, ang, stopped ? 7 : TRACK / 2, stopped);
    return s;
  }

  // ── Follow strip ──────────────────────────────────────────────────────────

  // The band is the area between two quadratic curves; u runs 0 (far) → 1 (train end).
  const OUTER = [[88, 62], [190, 85], [238, 220]], INNER = [[4, 62], [140, 75], [186, 220]];
  const quad = (c, u) => [0, 1].map(k => (1 - u) ** 2 * c[0][k] + 2 * u * (1 - u) * c[1][k] + u * u * c[2][k]);
  const mid = u => { const a = quad(OUTER, u), b = quad(INNER, u); return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; };
  function edgeX(c, y) {
    let lo = 0, hi = 1;
    for (let k = 0; k < 20; k++) { const m = (lo + hi) / 2; if (quad(c, m)[1] < y) lo = m; else hi = m; }
    return quad(c, lo)[0];
  }
  const ROWS = [{u: .80, r: 10, f: 18}, {u: .655, r: 9, f: 16.5}, {u: .515, r: 8, f: 14.5}, {u: .38, r: 7, f: 12.5}, {u: .255, r: 6, f: 11}];

  function stripView(snap, en, lines, wipe) {
    const t = snap.tracked, st = snap.stations, stopped = t.phase === 'stopped', next = st[t.next_idx];
    const flip = t.direction === 'outer';
    const fx = x => flip ? W - x : x;
    const near = flip ? 'end' : 'start';                 // text growing away from the band
    const P = ([x, y]) => `${fx(x).toFixed(1)},${y}`;
    const band = `M${P(OUTER[0])} Q${P(OUTER[1])} ${P(OUTER[2])} L${P(INNER[2])} Q${P(INNER[1])} ${P(INNER[0])} Z`;

    let s = `<path d="${band}" fill="${wipe ? th.grey : th.green}"/>`;
    if (wipe) {
      s += `<clipPath id="loopWipe"><rect x="0" y="${HEAD_H}" width="${W}" height="${H - HEAD_H}">
          <animate attributeName="y" from="${H}" to="${HEAD_H}" dur="1.3s" begin="indefinite" fill="freeze"/></rect></clipPath>
        <path d="${band}" fill="${th.green}" clip-path="url(#loopWipe)"/>`;
    }
    s += `<path d="M${P(INNER[0])} Q${P(INNER[1])} ${P(INNER[2])}" fill="none" stroke="${th.edge}" stroke-width="1.6"/>`;

    t.etas.slice(0, ROWS.length).forEach((e, k) => {
      const {u, r, f} = ROWS[k], station = st[e.idx];
      const [cx, cy] = mid(u), x = fx(cx);
      if (!(k === 0 && stopped)) {
        s += `<circle cx="${x}" cy="${cy}" r="${r}" fill="${k === 0 ? YELLOW : th.chip}"/>`;
        s += txt(x, cy + r * 0.45, e.min, r * 1.25, INK, {bold: true, anchor: 'middle'});
        if (k === ROWS.length - 1) s += txt(x + 7.5, cy + 2, en ? '(min)' : '(分)', 4, INK);
      }
      const bs = f * 0.85, lx = edgeX(OUTER, cy) + 5;
      s += jyBadge(flip ? W - lx - bs : lx, cy - bs * 0.56, station.code, bs);
      const nx = lx + bs + 3, room = W - nx - 3;
      const name = en ? station.name_en : spread(station.name_ja);
      const parts = name.split(' ');
      if (en && parts.length === 2 && fitSize(name, room, f) < f * 0.7) {   // Takanawa / Gateway
        const fs = fitSize(parts[0], room, f * 0.6);
        parts.forEach((p, j) => { s += txt(fx(nx), cy - 1 + j * fs, p, fs, th.text, {bold: true, anchor: near}); });
      } else {
        const fs = fitSize(name, room, f);
        s += txt(fx(nx), cy + fs * 0.37, name, fs, th.text, {bold: true, anchor: near});
      }
    });

    const mu = stopped ? ROWS[0].u : 0.94;
    const [mx, my] = mid(mu), [ax, ay] = mid(mu - 0.02);
    s += trainMarker(fx(mx), my, Math.atan2(ay - my, fx(ax) - fx(mx)) * 180 / Math.PI, stopped ? 11 : 9, stopped);

    // Transfers sit inside the curve: left for the inner loop, right-hand side when mirrored
    const tr = next.transfers.map(c => lines.find(l => l.code === c)).filter(Boolean);
    const bx = flip ? 208 : 5;
    if (tr.length) {
      const [t1, t2] = en ? ['Transfer at', `${next.name_en} Station`] : [`${next.name_ja}駅`, '乗換えのご案内'];
      s += txt(bx, 118, t1, 7, th.text, {bold: !en});
      s += txt(bx, 128, t2, fitSize(t2, 88, 7.5), th.text, {bold: en});
      const symbol = (l, x, y) => {
        const code = BADGE_CODE[l.code] || l.code;
        return `<rect x="${x}" y="${y - 7}" width="9" height="9" rx="${l.shape === 'circle' ? 4.5 : 1}" fill="${th.chip}" stroke="${l.color}" stroke-width="1.4"/>`
          + txt(x + 4.5, y - 0.6, code, code.length > 1 ? 4.6 : 6, INK, {bold: true, anchor: 'middle'});
      };
      const named = tr.length > 7 ? tr.slice(0, 6) : tr;
      named.forEach((l, k) => {
        const y = 140 + k * 10.5;
        const nm = en ? `${l.name} Line`.replace(/ Line Line$/, ' Line') : (typeof LINE_NAME_JA !== 'undefined' && LINE_NAME_JA[l.code]) || l.name;
        s += symbol(l, bx, y) + txt(bx + 13, y, nm, fitSize(nm, 92, 7.5, 400), th.text);
      });
      tr.slice(named.length).forEach((l, k) => { s += symbol(l, bx + k * 12, 140 + named.length * 10.5); });
    }
    return s + note(en, flip ? W - 5 : 5, flip ? 'end' : 'start', true);
  }

  // Keep the sprite outside the scene group so language/ETA redraws don't
  // restart its animation. Coordinates are relative to Pensta's feet.
  const penstaPart = (name, cls = '') => `<use href="pensta/art.svg#${name}" class="${cls}"/>`;
  const standardPensta = penstaPart('far-foot', 'pensta-step-back') + penstaPart('near-foot', 'pensta-step-front')
    + `<g transform="translate(10.2,18)">${penstaPart('wave-flipper', 'pensta-flipper')}</g>`
    + penstaPart('leaning');
  function conductorPensta(phase) {
    const prop = phase === 'next' ? penstaPart('watch') : penstaPart('flag');
    const placement = {next: 'translate(-6,1.5)', arriving: 'translate(-4,1)', stopped: 'translate(-4,2) rotate(-78)'};
    return penstaPart('conductor') + `<g transform="translate(13,22)"><g class="pensta-gesture">
      <g transform="${placement[phase]}">${prop}</g>${penstaPart('conductor-arm')}
    </g></g>`;
  }

  function renderPensta(svg, t, view, theme, routine) {
    let sprite = svg.children[1];
    if (view === 'map') { sprite?.remove(); return; }
    if (!sprite) {
      sprite = document.createElementNS('http://www.w3.org/2000/svg', 'g');
      sprite.setAttribute('aria-hidden', 'true');
      svg.appendChild(sprite);
    }
    const outer = t.direction === 'outer';
    const x = outer ? W - 134 : 134;
    const y = H + 2 + (view === 'both' ? H - HEAD_H : 0);
    sprite.setAttribute('transform', `translate(${x},${y}) scale(${outer ? 1.5 : -1.5},1.5)`);
    sprite.setAttribute('class', `loop-pensta ${theme} ${routine} ${t.phase}`);
    const pose = `${t.train_number}:${t.next_idx}:${routine}:${t.phase}`;
    if (sprite.dataset.pose !== pose) {
      sprite.dataset.pose = pose;
      const art = routine === 'conductor' ? conductorPensta(t.phase) : standardPensta;
      sprite.innerHTML = `<g class="pensta-body"><g transform="translate(-19,-44)">${art}</g></g>`;
    }
  }

  function render(svg, snap, {view = 'map', tick = 0, bodyEn = false, lines = [], wipe = false, theme = 'light', pensta = 'wave'} = {}) {
    th = THEMES[theme] || THEMES.light;
    const body = H - HEAD_H, height = view === 'both' ? H + body : H;
    svg.setAttribute('viewBox', `0 0 ${W} ${height}`);
    svg.style.background = th.body;                 // letterbox matches the scene
    if (!snap || !snap.tracked) {
      svg.innerHTML = txt(160, 120, 'No Yamanote train data', 10, '#666', {anchor: 'middle'});
      return;
    }
    if (!svg.firstElementChild?.classList.contains('loop-scene')) svg.innerHTML = '<g class="loop-scene"></g>';
    const scene = svg.firstElementChild;
    // Body first: the header covers the top of the band
    const strip = view === 'map' ? '' : stripView(snap, bodyEn, lines, wipe);
    scene.innerHTML = (view === 'both' ? `<g transform="translate(0,${body})">${strip}</g>` : strip)
      + (view === 'strip' ? '' : (view === 'both' ? bodyBg() : '') + mapView(snap, bodyEn) + (view === 'map' ? note(bodyEn, 6, 'start') : ''))
      + header(snap, tick);
    const anim = scene.querySelector('animate');
    if (anim) anim.beginElement();
    renderPensta(svg, snap.tracked, view, theme, pensta);
  }

  return { render, HEAD_H };
})();
