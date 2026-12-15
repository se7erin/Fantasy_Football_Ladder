"""Chart builders for the report: HTML dot plots (estimate + 95% interval per season) and small inline SVG panels.

Encoding (validated with the dataviz palette checker, both themes): 2024-25, the development season, is context:
a hollow grey circle; 2025-26 (holdout 1) a filled blue circle; 2026-27 (holdout 2) a filled magenta diamond.
Every chart has a legend, tooltips on hover and keyboard focus (data-tip, filled by textContent), and a table view.
"""
import html
import math

SEASON_KEYS = {'2024-25': 'dev', '2025-26': 'h1', '2026-27': 'h2'}
SEASON_NAMES = {'2024-25': '2024-25 (development, in-sample)', '2025-26': '2025-26 (holdout 1)',
                '2026-27': '2026-27 GW1-12 (holdout 2, small)'}


def esc(s):
    return html.escape(str(s), quote=True)


def fnum(v, d=2, signed=False):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return '–'
    s = f'{v:+.{d}f}' if signed else f'{v:.{d}f}'
    return s.replace('-', '−')


def nice_ticks(lo, hi, n=5):
    span = hi - lo
    if span <= 0:
        return [lo]
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10)), key=lambda st: abs(span / st - n))
    t0 = math.ceil(lo / step) * step
    out = []
    t = t0
    while t <= hi + 1e-9:
        out.append(round(t, 10))
        t += step
    return out


SEASON_SERIES = [(s, SEASON_NAMES[s], SEASON_KEYS[s]) for s in ('2024-25', '2025-26', '2026-27')]
RULE_SERIES = [('v1', 'v1 (current app rules)', 'dev'), ('v2', 'v2 (proposal)', 'h1')]


def legend(seasons=('2024-25', '2025-26', '2026-27'), extra=None, series=None):
    items = []
    for key, name, cls in (series or [(s, SEASON_NAMES[s], SEASON_KEYS[s]) for s in seasons]):
        items.append(f'<span class="lg"><span class="mk mk-{cls}" aria-hidden="true"></span>{esc(name)}</span>')
    for cls, txt in (extra or []):
        items.append(f'<span class="lg"><span class="{cls}" aria-hidden="true"></span>{esc(txt)}</span>')
    return '<div class="legend">' + ''.join(items) + '<span class="lg lg-ci"><span class="ci-key" aria-hidden="true"></span>95% interval</span></div>'


def dotplot(rows, xlabel, zero=None, unit='', seasons=('2024-25', '2025-26', '2026-27'), digits=2, note_col=None,
            domain=None, table_cols=None, series=None):
    """rows: [{'label': str, 'sub': str|None, 'chip': css-class|None, 'pts': {season: {'mean','lo','hi','n'}}, 'note': str}]"""
    series = series or [(s, s, SEASON_KEYS[s]) for s in seasons]
    seasons = [k for k, _, _ in series]
    cls_of = {k: c for k, _, c in series}
    name_of = {k: n for k, n, _ in series}
    vals = []
    for r in rows:
        for s in seasons:
            p = r['pts'].get(s)
            if p and p.get('mean') is not None and not math.isnan(p['mean']):
                vals += [p['mean']] + [x for x in (p.get('lo'), p.get('hi')) if x is not None and not math.isnan(x)]
    if zero is not None:
        vals.append(zero)
    lo, hi = (min(vals), max(vals)) if domain is None else domain
    pad = (hi - lo) * 0.06 or 1
    lo, hi = lo - pad, hi + pad
    ticks = nice_ticks(lo, hi, 5)
    X = lambda v: 100 * (min(max(v, lo), hi) - lo) / (hi - lo)  # noqa: E731
    lane = {s: i for i, s in enumerate(seasons)}
    out = ['<div class="dp" role="group">']
    grid = ''.join(f'<span class="dp-grid" style="left:{X(t):.2f}%"></span>' for t in ticks)
    zl = f'<span class="dp-zero" style="left:{X(zero):.2f}%"></span>' if zero is not None and lo <= zero <= hi else ''
    for r in rows:
        chip = f'<span class="chip {r["chip"]}" aria-hidden="true"></span>' if r.get('chip') else ''
        sub = f'<span class="dp-sub">{esc(r["sub"])}</span>' if r.get('sub') else ''
        note = f'<span class="dp-note">{esc(r["note"])}</span>' if note_col and r.get('note') is not None else ''
        marks = []
        for s in seasons:
            p = r['pts'].get(s)
            if not p or p.get('mean') is None or (isinstance(p['mean'], float) and math.isnan(p['mean'])):
                continue
            k = cls_of[s]
            top = 8 + 11 * lane[s]
            if p.get('lo') is not None and not math.isnan(p['lo']):
                a, b = X(p['lo']), X(p['hi'])
                marks.append(f'<span class="dp-ci ci-{k}" style="left:{a:.2f}%;width:{max(b - a, 0.3):.2f}%;top:{top}px"></span>')
            n = f", {int(p['n'])} player-weeks" if p.get('n') is not None and not (isinstance(p['n'], float) and math.isnan(p['n'])) else ''
            ci = f" [{fnum(p['lo'], digits)}, {fnum(p['hi'], digits)}]" if p.get('lo') is not None and not math.isnan(p['lo']) else ''
            small = ' (small sample)' if p.get('n') is not None and not (isinstance(p['n'], float) and math.isnan(p['n'])) and p['n'] < 30 else ''
            tip = f"{r['label']} · {name_of[s]}: {fnum(p['mean'], digits)}{unit}{ci}{n}{small}"
            marks.append(f'<span class="dp-pt mk mk-{k}" style="left:{X(p["mean"]):.2f}%;top:{top}px" tabindex="0" '
                         f'data-tip="{esc(tip)}" aria-label="{esc(tip)}"></span>')
        out.append(f'<div class="dp-row"><div class="dp-label">{chip}<span>{esc(r["label"])}</span>{sub}{note}</div>'
                   f'<div class="dp-track" style="height:{10 + 11 * len(seasons)}px">{grid}{zl}{"".join(marks)}</div></div>')
    out.append('<div class="dp-row dp-axisrow"><div class="dp-label"></div><div class="dp-axis">' +
               ''.join(f'<span style="left:{X(t):.2f}%">{esc(fnum(t, 1 if abs(t) < 100 else 0))}</span>' for t in ticks) +
               f'</div></div><div class="dp-xlabel">{esc(xlabel)}</div></div>')
    # table view
    th = ''.join(f'<th>{esc(name_of[s])}</th>' for s in seasons)
    trs = []
    for r in rows:
        cells = []
        for s in seasons:
            p = r['pts'].get(s)
            if not p or p.get('mean') is None or (isinstance(p['mean'], float) and math.isnan(p['mean'])):
                cells.append('<td>–</td>')
                continue
            ci = f" [{fnum(p['lo'], digits)}, {fnum(p['hi'], digits)}]" if p.get('lo') is not None and not math.isnan(p['lo']) else ''
            n = f"<small> n={int(p['n'])}</small>" if p.get('n') is not None and not (isinstance(p['n'], float) and math.isnan(p['n'])) else ''
            cells.append(f'<td>{fnum(p["mean"], digits)}{ci}{n}</td>')
        trs.append(f'<tr><th scope="row">{esc(r["label"])}</th>{"".join(cells)}</tr>')
    out.append(f'<details class="tv"><summary>Show as table</summary><div class="tw"><table><thead><tr><th>{esc(xlabel)}</th>{th}</tr></thead>'
               f'<tbody>{"".join(trs)}</tbody></table></div></details>')
    return '\n'.join(out)


class Panel:
    """A small SVG chart panel with one linear x and y scale (viewBox units; scales uniformly)."""

    def __init__(self, w=420, h=260, xdom=(0, 1), ydom=(0, 1), m=(14, 14, 40, 46), title=''):
        self.w, self.h = w, h
        self.mt, self.mr, self.mb, self.ml = m
        self.xd, self.yd = xdom, ydom
        self.parts = []
        self.title = title

    def x(self, v):
        return self.ml + (v - self.xd[0]) / (self.xd[1] - self.xd[0]) * (self.w - self.ml - self.mr)

    def y(self, v):
        return self.h - self.mb - (v - self.yd[0]) / (self.yd[1] - self.yd[0]) * (self.h - self.mt - self.mb)

    def axes(self, xticks, yticks, xlabel, ylabel, xfmt=None, yfmt=None, zero_y=None):
        xfmt = xfmt or (lambda t: fnum(t, 0 if float(t).is_integer() else 1))
        yfmt = yfmt or (lambda t: fnum(t, 0 if float(t).is_integer() else 1))
        p = self.parts
        for t in yticks:
            p.append(f'<line class="gl" x1="{self.ml}" x2="{self.w - self.mr}" y1="{self.y(t):.1f}" y2="{self.y(t):.1f}"/>')
            p.append(f'<text class="tk" x="{self.ml - 6}" y="{self.y(t) + 4:.1f}" text-anchor="end">{esc(yfmt(t))}</text>')
        for t in xticks:
            p.append(f'<text class="tk" x="{self.x(t):.1f}" y="{self.h - self.mb + 16}" text-anchor="middle">{esc(xfmt(t))}</text>')
        if zero_y is not None and self.yd[0] <= zero_y <= self.yd[1]:
            p.append(f'<line class="zl" x1="{self.ml}" x2="{self.w - self.mr}" y1="{self.y(zero_y):.1f}" y2="{self.y(zero_y):.1f}"/>')
        p.append(f'<line class="ax" x1="{self.ml}" x2="{self.w - self.mr}" y1="{self.h - self.mb}" y2="{self.h - self.mb}"/>')
        p.append(f'<text class="al" x="{(self.ml + self.w - self.mr) / 2:.1f}" y="{self.h - 6}" text-anchor="middle">{esc(xlabel)}</text>')
        p.append(f'<text class="al" x="12" y="{(self.mt + self.h - self.mb) / 2:.1f}" text-anchor="middle" '
                 f'transform="rotate(-90 12 {(self.mt + self.h - self.mb) / 2:.1f})">{esc(ylabel)}</text>')

    def dot(self, xv, yv, cls, tip, r=4, diamond=False):
        if diamond:
            s = r * 1.25
            pts = f'{self.x(xv):.1f},{self.y(yv) - s:.1f} {self.x(xv) + s:.1f},{self.y(yv):.1f} {self.x(xv):.1f},{self.y(yv) + s:.1f} {self.x(xv) - s:.1f},{self.y(yv):.1f}'
            self.parts.append(f'<polygon class="{cls}" points="{pts}" tabindex="0" data-tip="{esc(tip)}" aria-label="{esc(tip)}"/>')
        else:
            self.parts.append(f'<circle class="{cls}" cx="{self.x(xv):.1f}" cy="{self.y(yv):.1f}" r="{r}" tabindex="0" '
                              f'data-tip="{esc(tip)}" aria-label="{esc(tip)}"/>')

    def line(self, xs, ys, cls):
        pts = ' '.join(f'{self.x(a):.1f},{self.y(b):.1f}' for a, b in zip(xs, ys) if b is not None and not math.isnan(b))
        self.parts.append(f'<polyline class="{cls}" points="{pts}"/>')

    def band(self, xs, los, his, cls):
        ok = [(a, l, h) for a, l, h in zip(xs, los, his) if l is not None and not math.isnan(l)]
        if len(ok) < 2:
            return
        top = ' '.join(f'{self.x(a):.1f},{self.y(h):.1f}' for a, l, h in ok)
        bot = ' '.join(f'{self.x(a):.1f},{self.y(l):.1f}' for a, l, h in reversed(ok))
        self.parts.append(f'<polygon class="{cls}" points="{top} {bot}"/>')

    def label(self, xv, yv, txt, anchor='start', dx=6, dy=4, cls='dl'):
        self.parts.append(f'<text class="{cls}" x="{self.x(xv) + dx:.1f}" y="{self.y(yv) + dy:.1f}" text-anchor="{anchor}">{esc(txt)}</text>')

    def svg(self, aria):
        return (f'<svg class="panel" viewBox="0 0 {self.w} {self.h}" role="img" aria-label="{esc(aria)}">'
                + (f'<text class="pt" x="{self.ml}" y="12">{esc(self.title)}</text>' if self.title else '')
                + ''.join(self.parts) + '</svg>')


def table(headers, rows, cls='', caption=None, numeric_from=1):
    th = ''.join(f'<th>{esc(h)}</th>' for h in headers)
    trs = []
    for r in rows:
        tds = []
        for j, c in enumerate(r):
            tag = 'th scope="row"' if j == 0 else 'td'
            end = 'th' if j == 0 else 'td'
            num = ' class="num"' if j >= numeric_from else ''
            tds.append(f'<{tag}{num if j else ""}>{c}</{end}>')
        trs.append('<tr>' + ''.join(tds) + '</tr>')
    cap = f'<caption>{esc(caption)}</caption>' if caption else ''
    return f'<div class="tw {cls}"><table>{cap}<thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'
