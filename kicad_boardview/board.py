"""Load a .kicad_pcb into plain data (needs KiCad's pcbnew module) and derive nets for unassigned pads."""
import base64, json, math, os, re
import pcbnew

from . import readings

MM = 1e6
TOL = 0.25
_r = lambda v: round(v / MM, 3)
SHAPES = {pcbnew.PAD_SHAPE_CIRCLE: 'circle', pcbnew.PAD_SHAPE_OVAL: 'oval'}
STD_FIELDS = {'Reference', 'Value', 'Footprint', 'Datasheet', 'Description'}
# Working fields that are not board facts: KiCad generator/simulator data and reverse-engineering provenance
HIDDEN_FIELDS = {'KiLib_Generator', 'Evidence', 'Ref Source'}


def _shown(name, text):
    """Fields for the viewer: the non-standard ones, and Datasheet when it's a web link (not a local file)."""
    if name == 'Datasheet':
        return text.lower().startswith(('http://', 'https://'))
    return bool(text) and name not in STD_FIELDS and name not in HIDDEN_FIELDS and not name.startswith('Sim.')


def load(pcb, derive=True):
    """Plain data in mm, KiCad orientation (Y down):
      parts    [{ref, val, fp, x, y, rot, side, bbox, fields, pads: [[num, shape, x, y, w, h, angle, net, smd|tht(, poly)]]}]
               custom pads have shape 'poly' and their copper outline [[x, y], ...] appended; x, y stay the pad anchor
      tracks   [[x1, y1, x2, y2, width, net, side]]       vias  [[x, y, dia, net]]
      zones    [{net, sides, poly}]                        outline [[[x, y], ...], ...]
      images   {'F'|'B': {png, x, y, w, h}}                 readings readings.load()"""
    board = pcbnew.LoadBoard(pcb)
    parts = []
    for fp in board.GetFootprints():
        side = 'B' if fp.IsFlipped() else 'F'
        pads = []
        for pad in fp.Pads():
            smd = pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
            lay = pcbnew.B_Cu if side == 'B' and smd else pcbnew.F_Cu
            sz, pos = pad.GetSize(lay), pad.GetPosition()
            q = [pad.GetNumber(), SHAPES.get(pad.GetShape(lay), 'rect'), _r(pos.x), _r(pos.y), _r(sz.x), _r(sz.y),
                 round(pad.GetOrientationDegrees(), 2), pad.GetNetname() or None, 'smd' if smd else 'tht']
            if pad.GetShape(lay) == pcbnew.PAD_SHAPE_CUSTOM:   # irregular copper: keep its outline (absolute mm)
                ps = pad.GetEffectivePolygon(lay, pcbnew.ERROR_INSIDE)
                if ps.OutlineCount():
                    o = ps.Outline(0)
                    q[1] = 'poly'
                    q.append([[_r(o.CPoint(i).x), _r(o.CPoint(i).y)] for i in range(o.PointCount())])
            pads.append(q)
        # pad-less footprints (outline-only placeholders, e.g. a BGA whose ballout isn't mapped) are kept
        bb, pos = fp.GetBoundingBox(False), fp.GetPosition()
        parts.append({'ref': fp.GetReference(), 'val': fp.GetValue(), 'fp': str(fp.GetFPID().GetUniStringLibItemName()),
                      'x': _r(pos.x), 'y': _r(pos.y), 'rot': round(fp.GetOrientationDegrees(), 2), 'side': side,
                      'bbox': [_r(bb.GetLeft()), _r(bb.GetTop()), _r(bb.GetRight()), _r(bb.GetBottom())],
                      'fields': {f.GetName(): f.GetText() for f in fp.GetFields() if _shown(f.GetName(), f.GetText())},
                      'pads': pads})
    parts.sort(key=lambda p: p['ref'])

    tracks, vias = [], []
    for t in board.GetTracks():
        if t.GetClass() == 'PCB_VIA':
            p = t.GetPosition()
            vias.append([_r(p.x), _r(p.y), _r(t.GetWidth(pcbnew.F_Cu)), t.GetNetname() or None])
        else:  # segments and arcs (arcs as chords)
            s, e = t.GetStart(), t.GetEnd()
            tracks.append([_r(s.x), _r(s.y), _r(e.x), _r(e.y), _r(t.GetWidth()), t.GetNetname() or None,
                           'B' if t.GetLayer() == pcbnew.B_Cu else 'F'])

    zones = []
    for z in board.Zones():
        if z.GetIsRuleArea() or z.Outline().OutlineCount() == 0:
            continue
        ol = z.Outline().Outline(0)   # outline, not the (possibly stale) fill
        sides = ''.join(s for s, l in (('F', pcbnew.F_Cu), ('B', pcbnew.B_Cu)) if z.IsOnLayer(l))
        zones.append({'net': z.GetNetname() or None, 'sides': sides or 'FB',
                      'poly': [[_r(ol.CPoint(i).x), _r(ol.CPoint(i).y)] for i in range(ol.PointCount())]})

    images = _images(pcb, board)
    override = os.path.join(os.path.dirname(os.path.abspath(pcb)), 'boardview', 'outline.json')
    if os.path.exists(override):
        outline = [json.load(open(override))]
    else:
        polys = pcbnew.SHAPE_POLY_SET()
        if board.GetBoardPolygonOutlines(polys, True):
            outline = [[[_r(o.CPoint(k).x), _r(o.CPoint(k).y)] for k in range(o.PointCount())]
                       for o in (polys.Outline(i) for i in range(polys.OutlineCount()))]
        else:   # no closed Edge.Cuts: KiCad's fallback box depends on layer visibility (.kicad_prl), so use the parts'
            boxes = [p['bbox'] for p in parts] + \
                    [[i['x'], i['y'], i['x'] + i['w'], i['y'] + i['h']] for i in images.values()]
            if boxes:
                x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
                x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
                outline = [[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]
            else:
                outline = []

    if derive:
        _derive(parts, tracks, vias, zones)
    known, warnings = readings.load(pcb, parts)
    for w in warnings:
        print('warning: ' + w)
    return {'title': os.path.splitext(os.path.basename(pcb))[0], 'parts': parts, 'tracks': tracks, 'vias': vias,
            'zones': zones, 'outline': outline, 'images': images, 'readings': known}


def _images(pcb, board):
    """Reference images: pixel data from the file text, placement from pcbnew, matched up by layer."""
    text = open(pcb, encoding='utf-8').read()
    blobs = {}
    for m in re.finditer(r'\n\t\(image\n.*?\(layer "([^"]+)"\).*?\(data((?:\s*"[^"]*")+)\s*\)', text, re.S):
        blobs.setdefault(m.group(1), ''.join(re.findall(r'"([^"]*)"', m.group(2))))
    out = {}
    for d in board.GetDrawings():
        if d.GetClass() != 'PCB_REFERENCE_IMAGE':
            continue
        name = d.GetLayerName()                       # e.g. "User.Eco1"; the file says "Eco1.User"
        side = 'F' if 'Eco1' in name or name.startswith('F.') else 'B' if 'Eco2' in name or name.startswith('B.') else None
        blob = next((b for l, b in blobs.items() if set(re.split(r'\.', l)) == set(re.split(r'\.', name))), None)
        if side and blob and side not in out:
            bb = d.GetBoundingBox()
            out[side] = {'png': base64.b64decode(blob), 'x': _r(bb.GetLeft()), 'y': _r(bb.GetTop()),
                         'w': _r(bb.GetWidth()), 'h': _r(bb.GetHeight())}
    return out


def _in_pad(x, y, p, tol=TOL):
    if len(p) > 9:      # custom pad outline: inside it, or within tol of one of its corners
        return _in_poly(x, y, p[9]) or any(math.hypot(x - a, y - b) <= tol for a, b in p[9])
    dx, dy = x - p[2], y - p[3]
    t = math.radians(p[6])
    u, v = dx*math.cos(t) - dy*math.sin(t), dx*math.sin(t) + dy*math.cos(t)
    return abs(u) <= p[4]/2 + tol and abs(v) <= p[5]/2 + tol


def _seg_dist(x, y, s):
    dx, dy = s[2] - s[0], s[3] - s[1]
    L = dx*dx + dy*dy
    t = 0 if L == 0 else max(0, min(1, ((x - s[0])*dx + (y - s[1])*dy) / L))
    return math.hypot(x - (s[0] + t*dx), y - (s[1] + t*dy))


def _in_poly(x, y, poly):
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[(i+1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1) + x1:
            c = not c
    return c


def _derive(parts, tracks, vias, zones):
    """Fill in nets for unassigned pads from copper connectivity (union-find). Sets track[5]/via[3]/zone['net'] too."""
    pads = [q for p in parts for q in p['pads']]
    pad_sides = [p['side'] if q[8] == 'smd' else 'FB' for p in parts for q in p['pads']]   # SMD copper is one side only
    N, nt, nv = len(pads), len(tracks), len(vias)
    T, V, Z = (lambda i: N + i), (lambda i: N + nt + i), (lambda i: N + nt + nv + i)
    netof = [q[7] for q in pads] + [t[5] for t in tracks] + [v[3] for v in vias] + [z['net'] for z in zones]
    par = list(range(len(netof)))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i

    def union(a, b):   # never join two different KiCad nets
        if netof[a] and netof[b] and netof[a] != netof[b]:
            return
        par[find(a)] = find(b)

    for i, t in enumerate(tracks):
        for x, y in ((t[0], t[1]), (t[2], t[3])):
            for k, q in enumerate(pads):
                if t[6] in pad_sides[k] and _in_pad(x, y, q):
                    union(T(i), k)
            for k, v in enumerate(vias):
                if math.hypot(x - v[0], y - v[1]) <= v[2]/2 + 0.05:
                    union(T(i), V(k))
            for k, o in enumerate(tracks):
                if k != i and _seg_dist(x, y, o) <= (t[4] + o[4])/2 + 0.02:
                    union(T(i), T(k))
    for zi, z in enumerate(zones):
        for k, q in enumerate(pads):
            if set(z['sides']) & set(pad_sides[k]) and _in_poly(q[2], q[3], z['poly']):
                union(Z(zi), k)
        for i, t in enumerate(tracks):
            if t[6] in z['sides'] and (_in_poly(t[0], t[1], z['poly']) or _in_poly(t[2], t[3], z['poly'])):
                union(Z(zi), T(i))
    for i, n in enumerate(netof):   # same KiCad net name = same net
        if n:
            union(i, netof.index(n))

    names, members = {}, {}
    for i, n in enumerate(netof):
        if n:
            names.setdefault(find(i), n)
    for k in range(N):
        members.setdefault(find(k), []).append(k)
    cnt, root_net = 0, {}
    for root, ks in sorted(members.items(), key=lambda kv: min(kv[1])):
        nm = names.get(root)
        if not nm and len(ks) >= 2:
            cnt += 1
            nm = 'NET_%d' % cnt
        root_net[root] = nm
        for k in ks:
            pads[k][7] = nm
    for i, t in enumerate(tracks):
        t[5] = root_net.get(find(T(i)), t[5])
    for i, v in enumerate(vias):
        v[3] = root_net.get(find(V(i)), v[3])
    for zi, z in enumerate(zones):
        z['net'] = root_net.get(find(Z(zi)), z['net'])
