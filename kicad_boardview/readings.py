"""Known readings: <board dir>/boardview/<board>-readings.csv, attached to pads for the viewer (see README)."""
import csv, math, os

COLUMNS = ('Point', 'Red', 'Black', 'Mode', 'State', 'Value', 'Type', 'Seen on', 'Meaning', 'Evidence')
TYPES = ('good', 'fault')
NEAR = 0.6   # mm: how far an @x/y probe may be from its pad's centre


def path_for(pcb):
    stem = os.path.splitext(os.path.basename(pcb))[0]
    return os.path.join(os.path.dirname(os.path.abspath(pcb)), 'boardview', stem + '-readings.csv')


def _probe(spec, parts):
    """'U3.5' or '@x/y' (nearest pad, for parts without a unique reference) -> probe dict. Raises ValueError."""
    if spec.startswith('@'):
        try:
            x, y = (float(v) for v in spec[1:].split('/'))
        except ValueError:
            raise ValueError('bad position %r (want @x/y in mm)' % spec)
        dist, p, q = min(((math.hypot(q[2] - x, q[3] - y), p, q) for p in parts for q in p['pads']),
                         key=lambda t: t[0], default=(1e9, None, None))
        if dist > NEAR:
            raise ValueError('no pad at %s' % spec)
    else:
        ref, _, num = spec.rpartition('.')
        found = [p for p in parts if p['ref'] == ref]
        if not found:
            raise ValueError('no part %s' % (ref or spec))
        if len(found) > 1:
            raise ValueError('%d parts are called %s; use @x/y' % (len(found), ref))
        p = found[0]
        q = next((q for q in p['pads'] if q[0] == num), None)
        if q is None:
            raise ValueError('%s has no pad %s' % (ref, num))
    return {'part': parts.index(p), 'ref': p['ref'], 'pad': q[0], 'x': q[2], 'y': q[3], 'side': p['side'],
            'tht': q[8] == 'tht'}


def load(pcb, parts):
    """Returns (readings, warnings). 'Seen on' is reduced to a count and 'Evidence' is dropped: neither is exported."""
    path = path_for(pcb)
    if not os.path.exists(path):
        return [], []
    out, warn = [], []
    with open(path, encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f)
        missing = [c for c in COLUMNS if c not in (rows.fieldnames or [])]
        if missing:
            return [], ['%s: missing column(s): %s' % (path, ', '.join(missing))]
        for row in rows:
            r = {k: (v or '').strip() for k, v in row.items() if k}
            if not any(r.values()):
                continue
            where = '%s:%d' % (os.path.basename(path), rows.line_num)
            kind = r['Type'].lower()
            if kind not in TYPES:
                warn.append('%s: Type must be good or fault, not %r; skipped' % (where, r['Type']))
                continue
            units = len({u.strip() for u in r['Seen on'].split(';') if u.strip()})
            if r['Value'] and not units:
                warn.append('%s: a value needs at least one unit in "Seen on"; skipped' % where)
                continue
            if kind == 'fault' and not r['Value']:
                warn.append('%s: a fault reading needs a value; skipped' % where)
                continue
            try:
                red = _probe(r['Red'], parts)
                black = _probe(r['Black'], parts) if r['Black'] else None
            except ValueError as e:
                warn.append('%s: %s; skipped' % (where, e))
                continue
            out.append({'point': r['Point'], 'red': red, 'black': black, 'mode': r['Mode'], 'state': r['State'],
                        'value': r['Value'], 'type': kind, 'units': units, 'meaning': r['Meaning']})
    return out, warn
