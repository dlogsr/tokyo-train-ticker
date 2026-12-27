/* Loop mode — JR "Train Channel" style in-train display for the Yamanote line.
 *
 * Pure rendering: LoopView.render(svg, snapshot, {view, lang, lines}) draws a
 * 320×220 scene into an <svg>. Coordinates are fixed pixels so the Pi's pygame
 * renderer can mirror them one-to-one.
 *   view: 'map'   — two-row loop with minutes to each upcoming station
 *         'strip' — curved band with the next four stops + transfers
 *   lang: 0 kanji · 1 kana · 2 English (cycles like the real display)
 */
const LoopView = (() => {
  const W = 320, H = 220, HEAD_H = 62;
  const GREEN = '#62b33a', DARK_GREEN = '#3f8a22', RED = '#b8202e', INK = '#1c2026';
  const N = 30, TRAIN_SLOT = 11;   // next stop sits 4th from the left on the bottom row
  const JA_FONT = "'Noto Sans JP', sans-serif";

  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const _ctx = document.createElement('canvas').getContext('2d');
  function fitSize(text, maxW, size, weight = 700) {
    _ctx.font = `${weight} ${size}px ${JA_FONT}`;
    const w = _ctx.measureText(text).width;
    return w > maxW ? Math.floor(size * maxW / w) : size;
  }
  const txt = (x, y, s, size, fill, extra = '') =>
    `<text x="${x}" y="${y}" font-family="${JA_FONT}" font-size="${size}" fill="${fill}" ${extra}>${esc(s)}</text>`;

  function stationName(st, lang) {
    return lang === 0 ? st.name_ja : lang === 1 ? st.name_kana : st.name_en;
  }

  function stepsAhead(from, to, dir) {
    const step = dir === 'inner' ? 1 : -1;
    return (((to - from) * step) % N + N) % N;
  }

  // ── Header ────────────────────────────────────────────────────────────────

  function header(snap, lang) {
    const t = snap.tracked, st = snap.stations;
    const next = st[t.next_idx];
    const stopped = t.to_idx === null;
    const bound = t.bound_for.map(i => st[i]);
    let s = `<defs><linearGradient id="tcHead" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#4a4d51"/><stop offset="1" stop-color="#2b2d30"/></linearGradient></defs>
      <rect width="${W}" height="${HEAD_H}" fill="url(#tcHead)"/>`;

    // Bound for (left block)
    if (lang === 2) {
      s += txt(5, 18, 'Bound for', 7, '#b9bcc2');
      bound.forEach((b, i) => { s += txt(5, 31 + i * 12, b.name_en + (i < bound.length - 1 ? ' &' : ''), fitSize(b.name_en + ' &', 78, 10), '#fff', 'font-weight="700"'); });
    } else {
      const j = bound.map(b => b.name_ja).join('・');
      s += txt(5, 30, j, fitSize(j, 78, 13), '#fff', 'font-weight="700"');
      s += txt(82, 44, '方面', 8, '#d8dadd', 'text-anchor="end"');
    }

    // Line colour bar
    s += `<rect x="86" y="5" width="6" height="${HEAD_H - 10}" fill="${GREEN}"/>`;

    // Next / now stopping at + station code + number badge
    const label = lang === 2 ? (stopped ? 'Now stopping at' : 'Next') : (stopped ? 'ただいま' : 'つぎは');
    s += txt(98, 13, label, fitSize(label, 50, 9), '#fff', 'font-weight="700"');
    s += txt(110, 24, next.abbr, 8, '#fff', 'font-weight="700" text-anchor="middle"');
    s += `<rect x="98" y="27" width="24" height="27" rx="3" fill="#fff" stroke="${GREEN}" stroke-width="2.5"/>`;
    s += txt(110, 38, 'JY', 7.5, INK, 'font-weight="700" text-anchor="middle"');
    s += txt(110, 50, next.code.slice(2), 11, INK, 'font-weight="700" text-anchor="middle"');

    // Big station name
    const name = stationName(next, lang);
    const size = fitSize(name, 186, lang === 2 ? 26 : 30);
    s += txt(130, 52, name, size, '#fff', 'font-weight="700"');

    // Clock (JST) + train number / delay
    const clk = new Date().toLocaleTimeString('ja-JP', {timeZone: 'Asia/Tokyo', hour: '2-digit', minute: '2-digit'});
    s += txt(316, 12, clk, 10, '#e6e7e9', 'text-anchor="end"');
    const delay = t.delay_min > 0 ? ` +${t.delay_min}m` : '';
    s += txt(316, 22, `${snap.demo ? 'DEMO ' : ''}${t.train_number}${delay}`, 6.5, t.delay_min > 0 ? '#ffb347' : '#9a9da3', 'text-anchor="end"');
    return s;
  }

  function bodyBg() {
    return `<defs><linearGradient id="tcBody" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#eef0f4"/><stop offset="1" stop-color="#d6dae2"/></linearGradient></defs>
      <rect y="${HEAD_H}" width="${W}" height="${H - HEAD_H}" fill="url(#tcBody)"/>`;
  }

  function trainMarker(x, y, angleDeg, scale = 1) {
    // Red pentagon "train" pointing along the direction of travel
    const p = [[-7, -5], [3, -5], [8, 0], [3, 5], [-7, 5]].map(([a, b]) => `${a * scale},${b * scale}`).join(' ');
    return `<g transform="translate(${x},${y}) rotate(${angleDeg})">
      <polygon points="${p}" fill="${RED}" stroke="#fff" stroke-width="1.2"/></g>`;
  }

  // ── Loop map ──────────────────────────────────────────────────────────────

  const XL = 22, XR = 298, T = 116, B = 146, CY = (T + B) / 2, R = (B - T) / 2;
  const DX = (XR - XL) / 14;

  // Slot 0..14: bottom row right→left; 15..29: top row left→right; ends are semicircles.
  function slotXY(s) {
    s = ((s % N) + N) % N;
    if (s <= 14) return [XR - s * DX, B];
    if (s < 15) { const a = Math.PI / 2 + (s - 14) * Math.PI; return [XL + R * Math.cos(a), CY + R * Math.sin(a)]; }
    if (s <= 29) return [XL + (s - 15) * DX, T];
    const a = -Math.PI / 2 + (s - 29) * Math.PI;
    return [XR + R * Math.cos(a), CY + R * Math.sin(a)];
  }

  function verticalLabel(x, yEdge, label, up) {
    // Stack kanji vertically; long names split into two columns.
    const chars = [...label.replace(/ー/g, '｜')];
    const cols = chars.length > 5 ? [chars.slice(0, 2), chars.slice(2)] : [chars];
    const size = chars.length > 5 ? 6.2 : 8.5, step = size + 0.6;
    let s = '';
    cols.forEach((col, ci) => {
      const cx = x + (cols.length === 1 ? 0 : (ci === 0 ? -4 : 4));
      col.forEach((ch, k) => {
        const y = up ? yEdge - (col.length - k - 1) * step : yEdge + (k + 1) * step - 1;
        s += txt(cx, y, ch, size, INK, 'font-weight="700" text-anchor="middle"');
      });
    });
    return s;
  }

  function mapView(snap) {
    const t = snap.tracked, st = snap.stations;
    const eta = new Map(t.etas.map(e => [e.idx, e.min]));
    const ahead = i => stepsAhead(t.next_idx, i, t.direction);
    const slotOf = i => (TRAIN_SLOT + ahead(i)) % N;
    let s = `<rect x="${XL - R}" y="${T}" width="${XR - XL + 2 * R}" height="${B - T}" rx="${R}" fill="none" stroke="${GREEN}" stroke-width="10"/>`;
    s += `<rect x="${XL - R + 5}" y="${T + 5}" width="${XR - XL + 2 * R - 10}" height="${B - T - 10}" rx="${R - 5}" fill="none" stroke="#ffffff" stroke-opacity="0.35" stroke-width="1"/>`;

    st.forEach((station, i) => {
      const slot = slotOf(i);
      const [x, y] = slotXY(slot);
      const top = slot >= 15;
      s += verticalLabel(x, top ? T - 9 : B + 9, station.name_ja, top);
      const m = eta.get(i);
      // Minutes only for stops ahead up to the end of the top row, like the real display
      const showMin = m !== undefined && ahead(i) <= N - 1 - TRAIN_SLOT;
      if (i === t.next_idx && t.to_idx === null) {
        // stopped here: the train marker sits on the station instead of a bubble
      } else if (showMin) {
        const isNext = i === t.next_idx;
        s += `<circle cx="${x}" cy="${y}" r="6.6" fill="${isNext ? '#ffd21f' : '#fff'}" stroke="${DARK_GREEN}" stroke-width="0.8"/>`;
        s += txt(x, y + 3, m, m >= 10 ? 7 : 8, INK, 'font-weight="700" text-anchor="middle"');
      } else {
        s += `<circle cx="${x}" cy="${y}" r="2.6" fill="#fff"/>`;
      }
    });

    // Train: between the previous stop and the next one when moving, on the station when stopped
    const ts = t.to_idx === null ? TRAIN_SLOT : TRAIN_SLOT - 0.5;
    const [mx, my] = slotXY(ts), [nx, ny] = slotXY(ts + 0.05);
    const ang = Math.atan2(ny - my, nx - mx) * 180 / Math.PI;
    s += trainMarker(mx, my, ang, t.to_idx === null ? 1.1 : 0.9);

    s += txt(160, 216, '待ち合わせ時間は含まれません · Times may differ by train', 5.5, '#6b7079', 'text-anchor="middle"');
    return s;
  }

  // ── Follow strip ──────────────────────────────────────────────────────────

  const curveX = y => 48 + 104 * Math.pow(Math.max(0, (y - HEAD_H)) / (H - HEAD_H), 1.6);

  function stripView(snap, lang, lines) {
    const t = snap.tracked, st = snap.stations;
    const next = st[t.next_idx];
    let pts = [];
    for (let y = HEAD_H; y <= H + 4; y += 4) pts.push(`${curveX(y).toFixed(1)},${y}`);
    let s = `<polyline points="${pts.join(' ')}" fill="none" stroke="${GREEN}" stroke-width="30"/>`;

    // Upcoming stops, nearest at the bottom
    const rows = [190, 160, 130, 100];
    t.etas.slice(0, 4).forEach((e, k) => {
      const station = st[e.idx];
      const y = rows[k], x = curveX(y);
      s += `<circle cx="${x}" cy="${y}" r="10" fill="#fff"/>`;
      s += txt(x, y + 4.5, e.min, 12, INK, 'font-weight="700" text-anchor="middle"');
      if (k === 3) s += txt(x - 13, y - 9, '(min)', 5.5, '#555', 'text-anchor="end"');
      const lx = x + 22;
      s += `<rect x="${lx}" y="${y - 9}" width="15" height="17" rx="2" fill="#fff" stroke="${GREEN}" stroke-width="1.5"/>`;
      s += txt(lx + 7.5, y - 2, 'JY', 5, INK, 'font-weight="700" text-anchor="middle"');
      s += txt(lx + 7.5, y + 5.5, station.code.slice(2), 7, INK, 'font-weight="700" text-anchor="middle"');
      const name = stationName(station, lang);
      s += txt(lx + 20, y + 6, name, fitSize(name, W - lx - 24, k === 0 ? 17 : 15), INK, 'font-weight="700"');
    });

    // Train at the bottom of the band (on the next stop when stopped there)
    const my = t.to_idx === null ? rows[0] : 209;
    s += trainMarker(curveX(my), my, -110, 1.1);

    // Transfers at the next stop
    const tr = next.transfers.map(c => lines.find(l => l.code === c)).filter(Boolean).slice(0, 4);
    if (tr.length) {
      const title = lang === 2 ? ['Transfer at', `${next.name_en} Station`] : [`${next.name_ja}駅`, 'のりかえ'];
      s += txt(5, 120, title[0], 7, INK, '');
      s += txt(5, 131, title[1], fitSize(title[1], 70, 8.5), INK, 'font-weight="700"');
      tr.forEach((l, k) => {
        const y = 143 + k * 13;
        const r = l.shape === 'circle' ? 5 : 1.5;
        s += `<rect x="5" y="${y - 7}" width="11" height="10" rx="${r}" fill="#fff" stroke="${l.color}" stroke-width="1.3"/>`;
        s += txt(10.5, y, l.code, l.code.length > 1 ? 4.5 : 6, l.color, 'font-weight="700" text-anchor="middle"');
        const nm = lang === 2 ? l.name : (typeof LINE_NAME_JA !== 'undefined' && LINE_NAME_JA[l.code]) || l.name;
        s += txt(19, y, nm, fitSize(nm, curveX(y) - 40, 7.5, 400), INK, '');
      });
    }
    s += txt(5, 216, 'Transfer/waiting times not included. Times may differ by train.', 5, '#6b7079', '');
    return s;
  }

  function render(svg, snap, {view = 'map', lang = 0, lines = []} = {}) {
    if (!snap || !snap.tracked) {
      svg.innerHTML = bodyBg() + txt(160, 120, 'No Yamanote train data', 10, '#666', 'text-anchor="middle"');
      return;
    }
    svg.innerHTML = header(snap, lang) + bodyBg() + (view === 'map' ? mapView(snap) : stripView(snap, lang, lines));
  }

  return { render };
})();
