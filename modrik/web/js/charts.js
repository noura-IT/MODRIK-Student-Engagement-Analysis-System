// Hand-written SVG charts (no third-party library). Colours come from CSS classes so the theme controls them.
import { h } from './ui.js';

const NS = 'http://www.w3.org/2000/svg';
function s(name, attrs, ...children) {
  const el = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined) el.setAttribute(k, String(v));
  for (const c of children.flat()) if (c !== null && c !== undefined) el.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
  return el;
}
const text = (x, y, str, attrs) => s('text', { x, y, ...attrs }, String(str));
const LEVEL_CLASS = { Low: 'f-low', Medium: 'f-med', High: 'f-high' };
export const LEVEL_SWATCH = { Low: 'low', Medium: 'med', High: 'high' };

function svgRoot(w, h_, label) {
  return s('svg', { class: 'chart', viewBox: `0 0 ${w} ${h_}`, role: 'img', 'aria-label': label, preserveAspectRatio: 'xMidYMid meet' }, s('title', {}, label));
}

/** Horizontal bars. items: [{label, value, cls?, note?}] */
export function hbars(items, { label, unit = '', max } = {}) {
  const rowH = 30, w = 640, left = 190, right = 70;
  const top = Math.max(max || 0, ...items.map((i) => i.value), 1);
  const svg = svgRoot(w, items.length * rowH + 8, label || 'Bar chart');
  items.forEach((it, i) => {
    const y = i * rowH + 4, bw = Math.max(0, ((w - left - right) * it.value) / top);
    svg.appendChild(text(left - 8, y + 18, it.label, { 'text-anchor': 'end' }));
    svg.appendChild(s('rect', { x: left, y: y + 3, width: w - left - right, height: 18, class: 'f-track', rx: 3 }));
    svg.appendChild(s('rect', { x: left, y: y + 3, width: bw, height: 18, class: it.cls || 'f-neutral', rx: 3 }));
    svg.appendChild(text(left + (w - left - right) + 8, y + 18, `${it.value}${unit}`, {}));
  });
  return svg;
}

/** One 100% stacked bar. segments: [{label, value, cls}] */
export function stackedBar(segments, { label, width = 640, height = 34 } = {}) {
  const total = segments.reduce((a, b) => a + b.value, 0) || 1;
  const svg = svgRoot(width, height + 4, label || 'Distribution');
  let x = 0;
  for (const seg of segments) {
    const w = (width * seg.value) / total;
    if (w <= 0) continue;
    svg.appendChild(s('rect', { x, y: 2, width: w, height, class: seg.cls }, s('title', {}, `${seg.label}: ${seg.value}`)));
    if (w > 54) svg.appendChild(text(x + w / 2, height / 2 + 7, `${Math.round((seg.value / total) * 100)}%`, { 'text-anchor': 'middle', fill: '#fff', style: null, class: 'barlabel' }));
    x += w;
  }
  svg.querySelectorAll('.barlabel').forEach((t) => { t.setAttribute('fill', '#ffffff'); t.setAttribute('font-weight', '700'); });
  return svg;
}

export function levelLegend(levels) {
  return h('ul', { class: 'legend' }, ['Low', 'Medium', 'High'].map((l) => h('li', {}, h('span', { class: `sw ${LEVEL_SWATCH[l]}` }), `${l}: ${levels[l] ?? 0}`)));
}

/** Histogram of the score. bins: [{from,to,count}]; markers: [{x, label}] */
export function histogram(bins, { label, markers = [] } = {}) {
  const w = 640, ht = 240, l = 44, r = 12, t = 16, b = 36;
  if (!bins.length) return h('p', { class: 'muted' }, 'No scores yet.');
  const lo = bins[0].from, hi = bins[bins.length - 1].to, maxC = Math.max(...bins.map((x) => x.count), 1);
  const X = (v) => l + ((w - l - r) * (v - lo)) / (hi - lo);
  const Y = (c) => t + (ht - t - b) * (1 - c / maxC);
  const svg = svgRoot(w, ht, label || 'Histogram of Engagement Percentages');
  for (let i = 0; i <= 4; i++) {
    const c = Math.round((maxC * i) / 4), y = Y(c);
    svg.appendChild(s('line', { x1: l, x2: w - r, y1: y, y2: y, class: 'axis' }));
    svg.appendChild(text(l - 6, y + 4, c, { 'text-anchor': 'end', class: 'smalltext' }));
  }
  for (const bin of bins) {
    const x = X(bin.from) + 1, bw = Math.max(1, X(bin.to) - X(bin.from) - 2), y = Y(bin.count);
    svg.appendChild(s('rect', { x, y, width: bw, height: ht - b - y, class: 'f-neutral' }, s('title', {}, `${bin.from} to under ${bin.to}: ${bin.count} students`)));
    svg.appendChild(text(x + bw / 2, ht - b + 14, bin.from, { 'text-anchor': 'middle', class: 'smalltext' }));
  }
  svg.appendChild(text(w / 2, ht - 4, 'Engagement Percentage (5-point bands)', { 'text-anchor': 'middle', class: 'smalltext' }));
  for (const m of markers) {
    if (m.x < lo || m.x > hi) continue;
    svg.appendChild(s('line', { x1: X(m.x), x2: X(m.x), y1: t, y2: ht - b, class: 'marker' }));
    svg.appendChild(text(X(m.x) + 4, t + 10, m.label, { class: 'smalltext' }));
  }
  return svg;
}

/** Three 0-100 bars for the dimensions of one student, with the concern threshold marked. */
export function dimensionBars(items, { label, threshold } = {}) {
  const rowH = 38, w = 640, left = 180, right = 60;
  const svg = svgRoot(w, items.length * rowH + 22, label || 'Dimension scores');
  const X = (v) => left + ((w - left - right) * v) / 100;
  items.forEach((it, i) => {
    const y = i * rowH + 6;
    svg.appendChild(text(left - 8, y + 19, it.label, { 'text-anchor': 'end' }));
    svg.appendChild(s('rect', { x: left, y: y + 4, width: w - left - right, height: 20, class: 'f-track', rx: 3 }));
    svg.appendChild(s('rect', { x: left, y: y + 4, width: Math.max(0, X(it.value) - left), height: 20, class: it.value < (threshold ?? -1) ? 'f-low' : 'f-neutral', rx: 3 }));
    svg.appendChild(text(w - right + 8, y + 19, it.value.toFixed(1), {}));
  });
  if (threshold !== undefined && threshold !== null) {
    const y2 = items.length * rowH + 4;
    svg.appendChild(s('line', { x1: X(threshold), x2: X(threshold), y1: 2, y2, class: 'marker' }));
    svg.appendChild(text(X(threshold), y2 + 13, `concern below ${threshold}`, { 'text-anchor': 'middle', class: 'smalltext' }));
  }
  return svg;
}

export function levelSegments(levels) {
  return ['Low', 'Medium', 'High'].map((k) => ({ label: k, value: levels[k] || 0, cls: LEVEL_CLASS[k] }));
}
