"""OpenBoardView .brd writer ("BRDOUT:" variant)."""


def build_brd(d):
    """BRDOUT: variant; units mils, Y up. Per OpenBoardView BRD2File.cpp, a part's pin field is the index of its
    FIRST pin, and bottom-side parts, pins and nails store Y measured from the top edge (max_y - y)."""
    parts = [p for p in d['parts'] if p['pads']]   # pad-less placeholders can't be expressed
    pts = [p for o in d['outline'] for p in o] or [[p['bbox'][i], p['bbox'][j]] for p in parts for i, j in ((0, 1), (2, 3))]
    minx, maxx = min(p[0] for p in pts), max(p[0] for p in pts)
    maxy = max(p[1] for p in pts)
    mil = lambda mm: int(round(mm / 0.0254))
    X = lambda x: mil(x - minx)
    H = mil(maxy - min(p[1] for p in pts))

    def Y(y, side):   # Y up from the bottom edge; bottom-side items are stored flipped back (viewer re-flips them)
        yu = mil(maxy - y)
        return H - yu if side == 'B' else yu

    lines = ['0']
    ring = d['outline'][0] + d['outline'][0][:1] if d['outline'] else []
    lines.append('BRDOUT: %d %d %d' % (len(ring), X(maxx), H))
    lines += ['%d %d' % (X(x), Y(y, 'F')) for x, y in ring]
    lines.append('')

    names = sorted({q[7] for p in parts for q in p['pads'] if q[7]})
    code = {n: i + 1 for i, n in enumerate(names)}
    lines.append('NETS: %d' % len(names))
    lines += ['%d %s' % (code[n], n.replace(' ', '_')) for n in names]
    lines.append('')

    seen, pins, nails = {}, [], []
    lines.append('PARTS: %d' % len(parts))
    for p in parts:
        ref = p['ref'].replace(' ', '_') or '?'
        seen[ref] = seen.get(ref, 0) + 1          # part names must be unique (REF**, R? ...)
        name = ref if seen[ref] == 1 else '%s_%d' % (ref, seen[ref])
        s, b = p['side'], p['bbox']
        lines.append('%s %d %d %d %d %d %d' % (name, X(b[0]), Y(b[3], s), X(b[2]), Y(b[1], s), len(pins), 1 if s == 'F' else 2))
        for q in p['pads']:
            pins.append('%d %d %d %d' % (X(q[2]), Y(q[3], s), code.get(q[7], 0), 1 if s == 'F' else 2))
            if len(p['pads']) == 1 and q[7] and ref.upper().startswith('TP'):
                nails.append((X(q[2]), Y(q[3], s), code[q[7]], 1 if s == 'F' else 2))
    lines.append('')
    lines.append('PINS: %d' % len(pins))
    lines += pins
    lines.append('')
    lines.append('NAILS: %d' % len(nails))
    lines += ['%d %d %d %d %d' % (i, *n) for i, n in enumerate(nails, 1)]
    lines.append('')
    summary = 'outline pts %d, nets %d, parts %d, pins %d, nails %d' % (len(ring), len(names), len(parts), len(pins), len(nails))
    return '\n'.join(lines), summary
