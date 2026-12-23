"""kicad-boardview: turn KiCad boards into a self-contained HTML boardview and an OpenBoardView .brd.

  boardview.py site   [-C DIR] [-o OUT] [--photo | --no-photo] [--kicad-nets-only]
      Build the project's site as CI does (default OUT: DIR/_site). DIR holds boardview.toml (optional) and the boards.
      With the environment variable BOARDVIEW_GA_ID set, the site's pages get that Google Analytics tag,
      and a link to the privacy policy at BOARDVIEW_PRIVACY_URL.
  boardview.py export BOARD.kicad_pcb [-o DIR | FILE.html | FILE.brd]... [--name NAME] [--photo | --no-photo]
                      [--kicad-nets-only]
      Export one board (default: BOARD dir/boardview/). Settings come from a boardview.toml next to the board or in
      its parent folder, if there is one; the options override it.

Needs KiCad's pcbnew module: run it with the Python that comes with KiCad (or in the kicad/kicad Docker image)."""
import argparse, os, sys


def main(argv=None):
    ap = argparse.ArgumentParser(prog='boardview.py', description=__doc__.split('\n\n')[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split('\n\n', 1)[1])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('site', help="build the project's site (as CI does)")
    s.add_argument('-C', dest='root', default='.', help='project directory (default: current)')
    s.add_argument('-o', '--out', help='output directory (default: <project>/_site)')
    x = sub.add_parser('export', help='export one board')
    x.add_argument('pcb')
    x.add_argument('-o', '--out', action='append', help='output directory, or an .html / .brd file; repeatable')
    x.add_argument('--name', help='title shown in the viewer (default: from boardview.toml, else the file name)')
    for p in (s, x):
        g = p.add_mutually_exclusive_group()
        g.add_argument('--photo', dest='photo', action='store_true', default=None, help='embed the reference photos')
        g.add_argument('--no-photo', dest='photo', action='store_false', help='leave the reference photos out')
        p.add_argument('--kicad-nets-only', action='store_true', default=None, help="don't derive nets from copper")
    a = ap.parse_args(argv)

    from . import board as bv, site   # import pcbnew only once the arguments are fine
    derive = None if a.kicad_nets_only is None else False
    if a.cmd == 'site':
        root = os.path.abspath(a.root)
        site.build_site(root, a.out or os.path.join(root, '_site'), photo=a.photo, derive=derive,
                        ga_id=os.environ.get('BOARDVIEW_GA_ID', '').strip(),
                        privacy_url=os.environ.get('BOARDVIEW_PRIVACY_URL', '').strip())
        return
    pcb = os.path.abspath(a.pcb)
    here = os.path.dirname(pcb)
    root = next((d for d in (here, os.path.dirname(here)) if os.path.exists(os.path.join(d, site.CONFIG))), None)
    cfg = site.load_config(root, discover=False) if root else {}
    b = next((b for b in cfg.get('board', []) if os.path.samefile(b['pcb'], pcb)), {})
    photo = cfg.get('photo', True) if a.photo is None else a.photo
    derive = not cfg.get('kicad_nets_only', False) if derive is None else derive
    d = bv.load(pcb, derive=derive)
    name = a.name or (site.board_name(cfg, b) if b else None)
    if name:
        d['name'] = name
    site.export(d, a.out or [os.path.join(here, 'boardview')], photo=photo, notice=site.notice_html(cfg), repo=cfg.get('repo', ''))
