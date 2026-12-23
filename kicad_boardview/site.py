"""Project config (boardview.toml) and the site build: one viewer per board plus, for several boards, a landing page."""
import glob, html, os, re, shutil, sys, tomllib

from . import board as bv
from .brd import build_brd
from .html import add_analytics, add_brd_link, build_html, notice_html, repo_link, sources_text  # noqa: F401  (notice_html: used by cli)
from .preview import build_preview

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = 'boardview.toml'
REV = re.compile(r'\d+(\.\d+)*')
GA_ID = re.compile(r'G-[A-Z0-9]+')


def load_config(root, discover=True):
    """boardview.toml in root (all keys optional; see README), with the boards resolved to absolute paths. Without
    [[board]] entries the boards are discovered (see _discover) unless discover is False."""
    path = os.path.join(root, CONFIG)
    cfg = {}
    if os.path.exists(path):
        with open(path, 'rb') as f:
            cfg = tomllib.load(f)
    boards = cfg.get('board') or (_discover(root) if discover else [])
    for b in boards:
        b['pcb'] = os.path.normpath(os.path.join(root, b['pcb']))
        if not os.path.exists(b['pcb']):
            sys.exit('%s: board not found: %s' % (path, b['pcb']))
    if len(boards) > 1:
        for b in boards:
            if not b.get('id'):
                sys.exit('%s: with several boards, each [[board]] needs an id (its folder on the site)' % path)
            b.setdefault('label', 'Rev ' + b['id'] if REV.fullmatch(b['id']) else b['id'])
    cfg['board'] = boards
    return cfg


def _discover(root):
    """No [[board]] in the config: the one .kicad_pcb in root, else one per revision folder (1.4/, 1.5/, ...)."""
    pcbs = glob.glob(os.path.join(root, '*.kicad_pcb'))
    if len(pcbs) == 1:
        return [{'pcb': pcbs[0]}]
    if pcbs:
        sys.exit('%s: %d .kicad_pcb files; list the boards in %s' % (root, len(pcbs), CONFIG))
    revs = sorted((d for d in os.listdir(root) if REV.fullmatch(d) and os.path.isdir(os.path.join(root, d))),
                  key=lambda n: [int(x) for x in n.split('.')])
    out = []
    for d in revs:
        found = glob.glob(os.path.join(root, d, '*.kicad_pcb'))
        if len(found) != 1:
            sys.exit('%s: expected one .kicad_pcb, found %d' % (os.path.join(root, d), len(found)))
        out.append({'pcb': found[0], 'id': d})
    if not out:
        sys.exit('no .kicad_pcb found in %s or its revision folders' % root)
    return out


def board_name(cfg, b):
    if b.get('name'):
        return b['name']
    if cfg.get('title'):
        return cfg['title'] + (' ' + b['label'] if b.get('label') else '')
    return None   # the viewer falls back to the board file name


def export(d, targets, photo=True, notice='', repo=''):
    """Write the viewer and the .brd. targets: directories (both files, default names) or *.html / *.brd paths."""
    stem = d['title']
    done = {}
    for t in targets:
        for kind, name in (('html', stem + '-boardview.html'), ('brd', stem + '.brd')):
            ext = os.path.splitext(t)[1].lower()
            if ext in ('.html', '.brd'):
                if ext != '.' + kind:
                    continue
                path = t
            else:
                path = os.path.join(t, name)
            if kind not in done:
                done[kind] = build_html(d, photo=photo, notice=notice, repo=repo) if kind == 'html' else build_brd(d)
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            write(path, done[kind][0])
            print('%s: %s' % (path, done[kind][1]))
    return {k: v[1] for k, v in done.items()}


def build_site(root, out, photo=None, derive=None, ga_id='', privacy_url=''):
    """ga_id: Google Analytics ID for the site's pages (every index.html). The downloadable viewers never get it.
    privacy_url: linked from the same pages."""
    if ga_id and not GA_ID.fullmatch(ga_id):
        sys.exit('not a Google Analytics measurement ID (G-XXXXXXXXXX): %r' % ga_id)
    if privacy_url and not re.match(r'https?://', privacy_url):
        sys.exit('not a web address: %r' % privacy_url)
    cfg = load_config(root)
    photo = cfg.get('photo', True) if photo is None else photo
    derive = not cfg.get('kicad_nets_only', False) if derive is None else derive
    notice = notice_html(cfg)
    boards = cfg['board']
    if len(boards) == 1:            # <site>/ is the viewer itself
        b = boards[0]
        d = bv.load(b['pcb'], derive=derive)
        if board_name(cfg, b):
            d['name'] = board_name(cfg, b)
        export(d, [out], photo=photo, notice=notice, repo=cfg.get('repo', ''))
        write_index(out, d, ga_id, privacy_url)
        write_preview(d, out)
        return
    nav = [{'id': b['id'], 'label': b['label'], 'href': '../%s/' % b['id']} for b in boards]
    cards, root_preview = [], None
    for b in boards:                # <site>/<id>/ per board, <site>/ lists them
        d = bv.load(b['pcb'], derive=derive)
        d.update(rev=b['id'], revs=nav)
        if board_name(cfg, b):
            d['name'] = board_name(cfg, b)
        sub = os.path.join(out, b['id'])
        export(d, [sub], photo=photo, notice=notice, repo=cfg.get('repo', ''))
        write_index(sub, d, ga_id, privacy_url)
        if write_preview(d, sub) and not root_preview:   # <site>/preview.svg: the first board's
            root_preview = shutil.copyfile(os.path.join(sub, 'preview.svg'), os.path.join(out, 'preview.svg'))
        cards.append(_card(b, d))
    write(os.path.join(out, 'index.html'), add_analytics(_landing(cfg, cards), ga_id, privacy_url))
    print('%s: %d boards (%s)' % (os.path.join(out, 'index.html'), len(boards), ', '.join(b['id'] for b in boards)))


def write_index(out, d, ga_id, privacy_url):
    """<out>/index.html: the exported viewer, plus a .brd download link and the analytics tag if there is an ID."""
    with open(os.path.join(out, d['title'] + '-boardview.html'), encoding='utf-8', newline='') as f:
        write(os.path.join(out, 'index.html'), add_analytics(add_brd_link(f.read(), d['title'] + '.brd'), ga_id, privacy_url))


def write_preview(d, out):
    """<out>/preview.svg, a line drawing of the board for link cards. False if there is nothing to draw."""
    svg = build_preview(d)
    if not svg:
        return False
    path = os.path.join(out, 'preview.svg')
    write(path, svg)
    print('%s: %d KB' % (path, (len(svg) + 1023) // 1024))
    return True


def _card(b, d):
    # No part or net counts: they look like progress but don't say what's missing
    note = '' if d['parts'] else 'Photos only: no parts placed yet'
    e, i, t = html.escape, b['id'], d['title']
    return ('<li><a class="open" href="%s/"><b>%s</b>%s</a>'
            '<span class="dl">Download: <a href="%s/%s-boardview.html" download>HTML</a> · <a href="%s/%s.brd" download>.brd</a></span></li>'
            % (e(i), e(b['label']), '<span>%s</span>' % e(note) if note else '', e(i), e(t), e(i), e(t)))


def _landing(cfg, cards):
    e = html.escape
    title = cfg.get('title') or 'Board'
    n = cfg.get('notice')
    warn = ''
    if n:
        tm = (' "%s" is a trademark of %s; this project\nis not affiliated with it.' % (e(n['trademark']), e(n['maker']))
              if n.get('trademark') else '')
        warn = ('<div class="warn"><p><b>⚠ Unofficial, incomplete and possibly wrong.</b> Not made, endorsed or checked by %s%s%s Reverse engineered by an untrained hobbyist from photos and\n'
                'multimeter probing. Many parts are unidentified and most nets are untraced; positions, values, part numbers and\n'
                'connections may be wrong, and your board may differ. Board-level repair can destroy hardware and can be dangerous:\n'
                'check everything against your own board, your own measurements and the manufacturers\' datasheets. Provided "as is"\n'
                'with no warranty of any kind.</p></div>' % (e(n['maker']), sources_text(n).replace('and is not', 'and not'), tm))
    page = open(os.path.join(HERE, 'index.html'), encoding='utf-8').read()
    for k, v in (('TITLE', e(title)), ('INTRO', '<p class="m">%s</p>' % cfg['intro'].strip() if cfg.get('intro') else ''),
                 ('BOARDS', '\n'.join(cards)), ('WARN', warn),
                 ('REPO', '\nSource and corrections: %s.' % repo_link(cfg['repo']) if cfg.get('repo') else '')):
        page = page.replace('<!--%s-->' % k, v)
    return page


def write(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
