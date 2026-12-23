"""Self-contained HTML viewer: template.html filled in with the board data, the reference photos and the disclaimer."""
import base64, html, io, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
PHOTO_WIDTH = 1800

NOTICE = '''<div id="notice" role="dialog" aria-modal="true" aria-labelledby="ntitle"><div>
<h2 id="ntitle">⚠ Unofficial, incomplete and possibly wrong</h2>
<p><b>Not official.</b> This boardview is not made, endorsed or checked by {maker}{sources}{trademark}</p>
<p><b>Made by a hobbyist.</b> It was reverse engineered by an untrained hobbyist from photos and multimeter probing,
not by an electronics professional.</p>
<p><b>Incomplete and possibly wrong.</b> Many parts are unidentified and most nets are untraced. Positions, values,
part numbers and connections may be wrong, and your board revision may differ.</p>
<p><b>Use at your own risk.</b> Board-level repair can destroy hardware and can be dangerous. Check everything against
your own board, your own measurements and the manufacturers' datasheets before you solder or apply power. Provided
"as is" with no warranty of any kind; the authors and contributors accept no liability for any damage or injury.</p>{repo}
<button id="ack">I understand</button>
</div></div>'''
NOTICE_BUTTON = '<button id="warn" title="Read the disclaimer">⚠ Unofficial · incomplete</button>'

# No analytics or ad cookies in the EEA, the UK and Switzerland: the site doesn't ask for consent
CONSENT_REGIONS = ('AT BE BG HR CY CZ DK EE FI FR DE GR HU IS IE IT LV LI LT LU MT NL NO PL PT RO SK SI ES SE GB CH').split()
GA_TAG = '''<script async src="https://www.googletagmanager.com/gtag/js?id=%s"></script>
<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}
gtag('consent','default',{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'denied',region:%s});
gtag('js',new Date());gtag('config','%s');
addEventListener('click',e=>{const a=e.target.closest&&e.target.closest('a[download]');if(!a)return;const f=decodeURIComponent(a.pathname.split('/').pop());
gtag('event','file_download',{file_name:f,file_extension:f.split('.').pop(),link_url:a.href,link_text:a.textContent});});</script>
'''


def repo_link(url):
    e = html.escape
    return '<a href="%s" target="_blank" rel="noopener">%s</a>' % (e(url), e(url.split('://', 1)[-1].rstrip('/')))


def add_brd_link(page, name):
    """A viewer page with a toolbar link to download name, the .brd beside it on the site."""
    link = '<a id="brd" href="%s" download title="Download the board for OpenBoardView">Download .brd</a>' % html.escape(name)
    return page.replace('<!--SITE_LINKS-->', link, 1)


def add_analytics(page, ga_id, privacy_url=''):
    """page with the Google Analytics tag for ga_id in its <head> (it also counts clicks on download links) and a link to
    the privacy policy, if there is one; unchanged without an ID."""
    if not ga_id:
        return page
    if privacy_url:
        page = page.replace('<!--PRIVACY-->', ' <a id="privacy" href="%s">Privacy</a>' % html.escape(privacy_url), 1)
    return page.replace('</head>', GA_TAG % (ga_id, json.dumps(CONSENT_REGIONS), ga_id) + '</head>', 1)


def sources_text(n):
    """The rest of the "not made, endorsed or checked by <maker>" sentence: what the board is based on."""
    return '. ' + n['sources'].strip() if n.get('sources') else ', and is not based on\nofficial schematics or layout files.'


def notice_html(cfg):
    """The disclaimer dialog for a project config ({'notice': {'maker', 'trademark'}, 'repo'}), or '' for none."""
    n = cfg.get('notice')
    if not n:
        return ''
    e = html.escape
    tm = (' "%s" is a trademark of %s; this project is not affiliated\nwith it.' % (e(n['trademark']), e(n['maker']))
          if n.get('trademark') else '')
    repo = ('\n<p>Found a mistake? Corrections are welcome at\n%s.</p>' % repo_link(cfg['repo'])) if cfg.get('repo') else ''
    return NOTICE.format(maker=e(n['maker']), sources=sources_text(n), trademark=tm, repo=repo)


def to_jpeg(png):
    """Flatten transparency onto white, scale to PHOTO_WIDTH and re-encode as JPEG (Pillow, else wx); PNG if neither."""
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(png))
        bg = Image.new('RGB', img.size, 'white')
        bg.paste(img, mask=img.convert('RGBA').getchannel('A'))
        if bg.width > PHOTO_WIDTH:
            bg = bg.resize((PHOTO_WIDTH, round(bg.height * PHOTO_WIDTH / bg.width)), Image.LANCZOS)
        buf = io.BytesIO()
        bg.save(buf, 'JPEG', quality=82, optimize=True)
        return 'image/jpeg', buf.getvalue()
    except ImportError:
        pass
    try:
        import wx
        _app = wx.App(False)
        img = wx.Image(io.BytesIO(png), wx.BITMAP_TYPE_PNG)
        if img.HasAlpha():
            bg = wx.Image(img.GetWidth(), img.GetHeight(), clear=False)
            bg.SetRGB(wx.Rect(0, 0, img.GetWidth(), img.GetHeight()), 255, 255, 255)
            bg.Paste(img, 0, 0, wx.IMAGE_ALPHA_BLEND_COMPOSE)
            img = bg
        if img.GetWidth() > PHOTO_WIDTH:
            img = img.Scale(PHOTO_WIDTH, round(img.GetHeight() * PHOTO_WIDTH / img.GetWidth()), wx.IMAGE_QUALITY_HIGH)
        img.SetOption(wx.IMAGE_OPTION_QUALITY, '82')
        buf = io.BytesIO()
        if img.SaveFile(buf, wx.BITMAP_TYPE_JPEG):
            return 'image/jpeg', buf.getvalue()
    except Exception as e:
        print('JPEG re-encode unavailable (%s); embedding PNG' % e)
    return 'image/png', png


def build_html(d, photo=True, notice='', repo=''):
    """d: board.load() output, plus optional name / rev / revs. notice: notice_html(). repo: project repo URL for a toolbar link. Returns (html, summary)."""
    photos = {}
    for side, im in (d['images'].items() if photo else ()):
        mime, data = to_jpeg(im['png'])
        photos[side] = {'src': 'data:%s;base64,%s' % (mime, base64.b64encode(data).decode()),
                        'x': im['x'], 'y': im['y'], 'w': im['w'], 'h': im['h']}
    data = {k: v for k, v in d.items() if k != 'images'}
    data['photos'] = photos
    tpl = open(os.path.join(HERE, 'template.html'), encoding='utf-8').read()
    link = ('<a id="repo" href="%s" target="_blank" rel="noopener" title="Source, corrections and contributions on GitHub">GitHub ↗</a>'
            % html.escape(repo)) if repo else ''
    out = (tpl.replace('<!--TITLE-->', html.escape(d.get('name') or d['title']))
              .replace('<!--NOTICE_BUTTON-->', (NOTICE_BUTTON if notice else '') + link)
              .replace('<!--NOTICE-->', notice)
              .replace('/*DATA*/', 'const BV=' + json.dumps(data, separators=(',', ':')) + ';'))
    parts = d['parts']
    known = d.get('readings', [])
    summary = 'parts %d (top %d, bottom %d), pads %d, tracks %d, vias %d, zones %d, nets %d, readings %d (%d needed), photos %s, %d KB' % (
        len(parts), sum(p['side'] == 'F' for p in parts), sum(p['side'] == 'B' for p in parts),
        sum(len(p['pads']) for p in parts), len(d['tracks']), len(d['vias']), len(d['zones']),
        len({q[7] for p in parts for q in p['pads'] if q[7]}),
        sum(bool(r['value']) for r in known), sum(not r['value'] for r in known), ','.join(sorted(photos)) or 'none', len(out) // 1024)
    return out, summary
