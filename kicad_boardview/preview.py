"""preview.svg: a small line drawing of a board (outline, part outlines, pads), seen from the top, for link cards and
landing pages. Bottom-side parts are drawn faintly, as if seen through the board. No photos."""
import math

BG, OUTLINE, PART, PAD = '#1d2227', '#8b96a0', '#3fb6ff', '#d4a73a'
PAD_MAX = 6000   # past this many pads, draw part outlines only (keeps the file small)


def _f(v):
    return ('%.1f' % v).rstrip('0').rstrip('.')


def _ring(pts):
    return 'M' + 'L'.join('%s %s' % (_f(x), _f(y)) for x, y in pts) + 'Z'


def _pad(q):
    if q[1] == 'poly' and len(q) > 9:
        return _ring(q[9])
    x, y, w, h, a = q[2], q[3], q[4] / 2, q[5] / 2, math.radians(q[6])
    c, s = math.cos(a), math.sin(a)
    return _ring([(x + u * c + v * s, y - u * s + v * c) for u, v in ((-w, -h), (w, -h), (w, h), (-w, h))])


def _box(b):
    x0, y0, x1, y1 = b
    return _ring([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def build_preview(d, width=480):
    """SVG text for board data d (see board.load). Returns None for a board with nothing to draw."""
    pts = [p for ring in d['outline'] for p in ring] or \
          [c for p in d['parts'] for c in ((p['bbox'][0], p['bbox'][1]), (p['bbox'][2], p['bbox'][3]))]
    if not pts:
        return None
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    x1, y1 = max(p[0] for p in pts), max(p[1] for p in pts)
    m = max(x1 - x0, y1 - y0) * 0.03
    x0, y0, w, h = x0 - m, y0 - m, x1 - x0 + 2 * m, y1 - y0 + 2 * m
    sw = max(w, h) / width   # one output pixel, in mm

    pads = sum(len(p['pads']) for p in d['parts'])
    layers = []
    for side, op in (('B', 0.3), ('F', 1)):
        parts = [p for p in d['parts'] if p['side'] == side]
        if not parts:
            continue
        boxes = ''.join(_box(p['bbox']) for p in parts)
        layers.append('<path d="%s" fill="none" stroke="%s" stroke-width="%s" opacity="%s"/>'
                      % (boxes, PART, '%.2f' % (sw * 1.2), op))
        if pads <= PAD_MAX:
            copper = ''.join(_pad(q) for p in parts for q in p['pads'] if side == 'F' or q[8] == 'smd')
            if copper:
                layers.append('<path d="%s" fill="%s" opacity="%s"/>' % (copper, PAD, op))
    outline = ''.join(_ring(r) for r in d['outline'])
    k = width / max(w, h)   # the longer side is `width` pixels
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s %s %s %s" width="%d" height="%d">\n'
            '<title>%s</title>\n'
            '<path d="%s" fill="%s" stroke="%s" stroke-width="%s" fill-rule="evenodd"/>\n%s\n</svg>\n'
            % (_f(x0), _f(y0), _f(w), _f(h), round(w * k), round(h * k), _esc(d.get('name') or d['title']),
               outline, BG, OUTLINE, '%.2f' % (sw * 2), '\n'.join(layers)))


def _esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
