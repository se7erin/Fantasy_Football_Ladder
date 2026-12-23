/* A plain shirt in each club's colours, drawn here: a body, sleeves, a collar and, for some clubs, stripes. No badges. */
(function () {
  'use strict';
  const L = window.Ladder;
  // [body, sleeves, collar, stripes]
  const KIT = {
    ARS: ['#d2142c', '#f4f4f0', '#f4f4f0'], AVL: ['#7b1c3e', '#97c5ea', '#97c5ea'], BHA: ['#f4f4f0', '#1358b8', '#1358b8', '#1358b8'],
    BOU: ['#c8102e', '#17171a', '#17171a', '#17171a'], BRE: ['#f4f4f0', '#d3142b', '#17171a', '#d3142b'], BUR: ['#6c1d45', '#99d6ea', '#99d6ea'],
    CHE: ['#1546a0', '#1546a0', '#f4f4f0'], COV: ['#7fbfe8', '#7fbfe8', '#1c2f5c'], CRY: ['#1b458f', '#1b458f', '#f4f4f0', '#c4122e'],
    EVE: ['#1d4db3', '#f4f4f0', '#f4f4f0'], FUL: ['#f4f4f0', '#f4f4f0', '#17171a'], HUL: ['#f2a115', '#17171a', '#17171a', '#17171a'],
    IPS: ['#2a56b0', '#f4f4f0', '#f4f4f0'], LEE: ['#f4f4f0', '#f4f4f0', '#1d428a'], LEI: ['#1450b4', '#1450b4', '#f2c14e'],
    LIV: ['#b80f24', '#b80f24', '#f4f4f0'], MCI: ['#8cc4ea', '#8cc4ea', '#f4f4f0'], MUN: ['#cf1f2e', '#cf1f2e', '#17171a'],
    NEW: ['#f4f4f0', '#17171a', '#17171a', '#17171a'], NFO: ['#d5152e', '#d5152e', '#f4f4f0'], SOU: ['#f4f4f0', '#d3142b', '#17171a', '#d3142b'],
    SUN: ['#f4f4f0', '#d3142b', '#17171a', '#d3142b'], TOT: ['#f4f4f0', '#1b2450', '#1b2450'], WHU: ['#7a263a', '#97c5ea', '#97c5ea'], WOL: ['#f3b13c', '#f3b13c', '#17171a'],
  };
  const NAME = { ARS: 'Arsenal', AVL: 'Aston Villa', BHA: 'Brighton', BOU: 'Bournemouth', BRE: 'Brentford', BUR: 'Burnley', CHE: 'Chelsea', COV: 'Coventry', CRY: 'Crystal Palace', EVE: 'Everton', FUL: 'Fulham',
    HUL: 'Hull', IPS: 'Ipswich', LEE: 'Leeds', LEI: 'Leicester', LIV: 'Liverpool', MCI: 'Man City', MUN: 'Man United', NEW: 'Newcastle', NFO: 'Nottingham Forest', SOU: 'Southampton', SUN: 'Sunderland', TOT: 'Tottenham', WHU: 'West Ham', WOL: 'Wolves' };
  L.clubName = (team) => NAME[team] || team || '';
  const OTHER = ['#8a948f', '#8a948f', '#f4f4f0'];
  const el = (tag, attrs) => { const e = document.createElementNS(L.SVGNS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); return e; };

  L.kit = function (team, cls) {
    const [body, sleeves, collar, stripes] = KIT[team] || OTHER;
    const svg = el('svg', { viewBox: '0 0 48 44', 'aria-hidden': 'true', class: 'kit' + (cls ? ' ' + cls : ''), 'data-team': team || '' });
    const line = { class: 'kit-line', 'stroke-width': '1.2', 'stroke-linejoin': 'round' };
    svg.append(el('path', { d: 'M14.6 5 5.4 9.4 1.2 19.2 9 22.8 14.6 16Z', fill: sleeves, ...line }), el('path', { d: 'M33.4 5 42.6 9.4 46.8 19.2 39 22.8 33.4 16Z', fill: sleeves, ...line }),
      el('path', { d: 'M14.4 5 18.4 3Q24 8.6 29.6 3L33.6 5V40.6Q33.6 42 32.2 42H15.8Q14.4 42 14.4 40.6Z', fill: body, ...line }));
    if (stripes) for (const [x, y] of [[16.6, 4.8], [22.5, 7], [28.4, 4.8]]) svg.append(el('rect', { x, y, width: 3, height: 41.4 - y, fill: stripes }));
    svg.append(el('path', { d: 'M18.4 3Q24 8.6 29.6 3', fill: 'none', stroke: collar, 'stroke-width': '2', 'stroke-linecap': 'round' }));
    return svg;
  };

  // the markings of our half, the goal at the top; stretched to whatever the pitch measures
  L.pitchLines = function () {
    const svg = el('svg', { class: 'pitch-lines', viewBox: '0 0 100 100', preserveAspectRatio: 'none', 'aria-hidden': 'true' });
    const line = { fill: 'none', stroke: 'currentColor', 'stroke-width': '1.4', 'vector-effect': 'non-scaling-stroke' };
    svg.append(el('rect', { x: 2.5, y: 2, width: 95, height: 96, ...line }), el('rect', { x: 26, y: 2, width: 48, height: 17, ...line }), el('rect', { x: 38, y: 2, width: 24, height: 6.5, ...line }),
      el('path', { d: 'M41 19Q50 25.5 59 19', ...line }), el('path', { d: 'M36 98Q37 83 50 83 63 83 64 98', ...line }));
    return svg;
  };
})();
