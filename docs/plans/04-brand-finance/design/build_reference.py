# Builds docs/plans/04-brand-finance/design/reference.html from the plan 03 reference.
import base64, re, sys, html
ROOT = '/Users/ashfar/Development/squaremagent/docs/plans/'
OLD = open(ROOT + '03-web-redesign/design/reference.html').read().split('\n')
DES = ROOT + '04-brand-finance/design/'
BIG = OLD[337]

def b64(p):
    return 'data:image/webp;base64,' + base64.b64encode(open(DES + p, 'rb').read()).decode()

# ---------------------------------------------------------------- palette
LIGHT = dict(bg='#f4f4f4', surface='#ffffff', **{'surface-2': '#ededed'}, border='#8a8a8a', **{'border-soft': '#e0e0e0'},
             text='#0a0a0a', **{'text-muted': '#595959'}, accent='#0a0a0a', **{'accent-soft': '#ededed', 'accent-text': '#ffffff'},
             **{'chart-2': '#8f8f8f'}, ok='#17703f', **{'ok-soft': '#e3f1e8'}, warn='#8a5300', **{'warn-soft': '#f9edd8'},
             danger='#b3261e', **{'danger-soft': '#fbe5e2'})
DARK = dict(bg='#0d0d0d', surface='#161616', **{'surface-2': '#222222'}, border='#707070', **{'border-soft': '#2b2b2b'},
            text='#ededed', **{'text-muted': '#a1a1a1'}, accent='#fafafa', **{'accent-soft': '#222222', 'accent-text': '#0a0a0a'},
            **{'chart-2': '#6e6e6e'}, ok='#62cf92', **{'ok-soft': '#15301f'}, warn='#efb456', **{'warn-soft': '#372912'},
            danger='#ff8d83', **{'danger-soft': '#3e1b19'})
ROLES = {'bg': 'page background', 'surface': 'cards, sidebar, inputs', 'surface-2': 'table head, hover, active nav',
         'border': 'control border (≥ 3:1)', 'border-soft': 'hairlines, card edges', 'text': 'body text, ink',
         'text-muted': 'labels, secondary', 'accent': 'ink: primary button, focus, active nav bar, chart cost',
         'accent-soft': '= surface-2 (grey, no tint)', 'accent-text': 'label on primary button',
         'chart-2': 'second chart series (invoiced)', 'ok': 'status: ok, paid, profit ≥ 0', 'ok-soft': 'ok tint',
         'warn': 'status: warn, partial, ≥ 80 % budget', 'warn-soft': 'warn tint', 'danger': 'status: danger, overdue, loss',
         'danger-soft': 'danger tint'}

def tokset(p, dark):
    s = ';'.join(f'--{k}:{v}' for k, v in p.items())
    if dark:
        s += ';--shadow-1:0 1px 2px rgba(0,0,0,.5);--shadow-2:0 10px 28px rgba(0,0,0,.6), 0 2px 6px rgba(0,0,0,.4);--show-l:none;--show-d:block;color-scheme:dark'
    else:
        s += ';--shadow-1:0 1px 2px rgba(0,0,0,.06), 0 1px 1px rgba(0,0,0,.04);--shadow-2:0 8px 24px rgba(0,0,0,.12), 0 2px 6px rgba(0,0,0,.08);--show-l:block;--show-d:none;color-scheme:light'
    return s

def lum(h):
    h = h.lstrip('#'); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
def cr(a, b):
    x, y = sorted([lum(a), lum(b)], reverse=True); return (x + .05) / (y + .05)

PAIRS = [  # (pair, used for, fg, bg, target) ; fg/bg are token names or literal hex
    ('text / bg', 'body text', 'text', 'bg', 4.5), ('text / surface', 'table cells, cards', 'text', 'surface', 4.5),
    ('text-muted / surface', 'secondary text', 'text-muted', 'surface', 4.5), ('text-muted / surface-2', 'table head, neutral & void pill', 'text-muted', 'surface-2', 4.5),
    ('text-muted / bg', 'page subtitles', 'text-muted', 'bg', 4.5), ('accent-text / accent', 'primary button label', 'accent-text', 'accent', 4.5),
    ('accent / surface-2', 'active nav, selected segment', 'accent', 'surface-2', 4.5), ('text / surface (outlined)', 'sent (info) pill', 'text', 'surface', 4.5),
    ('ok / ok-soft', 'paid pill, ok pill', 'ok', 'ok-soft', 4.5), ('warn / warn-soft', 'partial pill, warn banner', 'warn', 'warn-soft', 4.5),
    ('danger / danger-soft', 'overdue pill, danger banner', 'danger', 'danger-soft', 4.5), ('ok / surface', 'profit amount', 'ok', 'surface', 4.5),
    ('danger / surface', 'loss amount, error text', 'danger', 'surface', 4.5), ('warn / surface', 'warn trend text', 'warn', 'surface', 4.5),
    ('text / warn-soft', 'banner body text', 'text', 'warn-soft', 4.5), ('danger label', 'danger button label', '@dangerlabel', 'danger', 4.5),
    ('border / surface', 'input border (UI)', 'border', 'surface', 3), ('border / bg', 'input border on page (UI)', 'border', 'bg', 3),
    ('accent / bg', 'focus ring (UI)', 'accent', 'bg', 3), ('accent / surface', 'chart cost bar (UI)', 'accent', 'surface', 3),
    ('chart-2 / surface', 'chart invoiced bar (UI)', 'chart-2', 'surface', 3), ('warn / surface-2', 'meter warn fill on track (UI)', 'warn', 'surface-2', 3),
    ('danger / surface-2', 'meter danger fill (UI)', 'danger', 'surface-2', 3), ('ok / surface-2', 'meter ok fill (UI)', 'ok', 'surface-2', 3),
]
def resolve(t, p, dark):
    if t == '@dangerlabel':
        return p['bg'] if dark else '#ffffff'
    return p[t]
CONTRAST = []
for name, used, f, b, tgt in PAIRS:
    l = cr(resolve(f, LIGHT, False), resolve(b, LIGHT, False)); d = cr(resolve(f, DARK, True), resolve(b, DARK, True))
    CONTRAST.append((name, used, l, d, tgt))
    if l < tgt or d < tgt:
        print('CONTRAST FAIL', name, l, d); sys.exit(1)

# ---------------------------------------------------------------- CSS
css_old = '\n'.join(OLD[11:310]) + '\n' + OLD[310][:OLD[310].find('</style>')]  # lines 12..311 (component + screen css)
rep = [
    ('.ic.logo{width:22px;height:22px;color:var(--accent);stroke:none}\n.ic.logo.lg{width:36px;height:36px}\n', ''),
    ('.btn-primary:hover,.btn-primary.is-hover{background:color-mix(in srgb,var(--accent) 86%,var(--text))}',
     '.btn-primary:hover,.btn-primary.is-hover{background:color-mix(in srgb,var(--accent) 80%,var(--bg))}'),
    ('.pill-info{background:var(--accent-soft);color:var(--accent)}', '.pill-info{background:var(--surface);color:var(--text);box-shadow:inset 0 0 0 1px var(--border)}'),
    ('.sb-label{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.07em;', '.sb-label{font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:.14em;'),
    ('.ph-title{font-size:var(--fs-2xl);font-weight:650;letter-spacing:-.015em}', '.ph-title{font-size:var(--fs-2xl);font-weight:650;letter-spacing:.02em}'),
    ('.frame{transform-origin:0 0;', '.frame{position:relative;color:var(--text);transform-origin:0 0;'),
    ('.sw-a{background:var(--accent)} .sw-o{background:var(--warn)}', '.sw-a{background:var(--accent)} .sw-o{background:var(--warn)} .sw-g{background:var(--chart-2)}'),
    ('.chart .b-a{fill:var(--accent)} .chart .b-o{fill:var(--warn)}', '.chart .b-a{fill:var(--accent)} .chart .b-o{fill:var(--warn)} .chart .b-g{fill:var(--chart-2)}'),
    ('.count{margin-left:auto;font-size:11px;font-weight:700;min-width:20px;height:20px;padding:0 6px;border-radius:10px;background:var(--danger-soft);color:var(--danger);',
     '.count{margin-left:auto;font-size:11px;font-weight:700;min-width:20px;height:20px;padding:0 6px;border-radius:10px;background:var(--danger-soft);color:var(--danger);'),
    ('.sb-brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:15px;letter-spacing:-.01em;padding:6px 10px 10px;min-height:44px}',
     '.sb-brand{display:flex;align-items:center;gap:10px;padding:8px 10px 14px;min-height:44px;border-bottom:1px solid var(--border-soft);margin-bottom:4px}'),
    ('.tb-brand{display:flex;align-items:center;gap:8px;font-weight:700}', '.tb-brand{display:flex;align-items:center;gap:8px;font-weight:600;letter-spacing:.22em;font-size:13px}'),
]
for a, b in rep:
    if a not in css_old:
        print('CSS replace miss:', a[:60]); sys.exit(1)
    css_old = css_old.replace(a, b)

LOGO_CSS = f'''
/* ---------- brand (data URIs defined once; markup swaps by theme tokens) ---------- */
.logo{{display:inline-block;position:relative;flex:none}}
.logo i{{position:absolute;inset:0;background:center/contain no-repeat}}
.logo i.l{{display:var(--show-l)}} .logo i.d{{display:var(--show-d)}}
.logo.full i.l{{background-image:url({b64('logo-black.webp')})}}
.logo.full i.d{{background-image:url({b64('logo-white.webp')})}}
.logo.mark i.l{{background-image:url({b64('mark-black.webp')})}}
.logo.mark i.d{{background-image:url({b64('mark-white.webp')})}}
.logo.full{{width:88px;height:60px}} .logo.full.lg{{width:160px;height:110px}} .logo.full.xl{{width:220px;height:151px}}
.logo.mark{{width:28px;height:28px}} .logo.mark.sm{{width:24px;height:24px}} .logo.mark.md{{width:40px;height:40px}}
.collapsed .logo.full{{display:none}} .sb .logo.mark{{display:none}} .collapsed .logo.mark{{display:inline-block}}
.doc-title .logo.mark{{width:24px;height:24px}}
.brand-sub{{font-size:11px;color:var(--text-muted);letter-spacing:.14em;text-transform:uppercase;align-self:flex-end;margin-bottom:6px}}
'''
FIN_CSS = '''
/* ---------- finance additions (04) ---------- */
.money{font-variant-numeric:tabular-nums;white-space:nowrap}
.money.neg{color:var(--danger)} .money.pos{color:var(--ok)} .money.zero{color:var(--text-muted)}
.kpis{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));border:1px solid var(--border-soft);border-radius:var(--r-lg);background:var(--surface);box-shadow:var(--shadow-1);overflow:hidden}
.kpi{padding:14px var(--sp-4);display:flex;flex-direction:column;gap:2px;border-left:1px solid var(--border-soft);min-width:0}
.kpi:first-child{border-left:0}
.kpi-l{font-size:var(--fs-xs);font-weight:600;color:var(--text-muted);text-transform:uppercase;letter-spacing:.1em}
.kpi-v{font-size:18px;font-weight:650;letter-spacing:-.01em;font-variant-numeric:tabular-nums;line-height:1.25;white-space:nowrap}
.kpi-s{font-size:var(--fs-xs);color:var(--text-muted);white-space:nowrap}
.kpis.k4{grid-template-columns:repeat(4,minmax(0,1fr))}
.mob .kpis,.mob .kpis.k4{grid-template-columns:1fr 1fr}
.mob .kpi{border-left:0;border-top:1px solid var(--border-soft);padding:var(--sp-3) var(--sp-4)} .mob .kpi:nth-child(-n+2){border-top:0} .mob .kpi:nth-child(2n){border-left:1px solid var(--border-soft)}
.mob .kpi-v{font-size:17px}
.meter-ink i{background:var(--chart-2)}
.meter-cell .meter-meta{font-size:var(--fs-xs);font-variant-numeric:tabular-nums;color:var(--text-muted)}
.pill-void{background:transparent;color:var(--text-muted);border:1px dashed var(--border);text-decoration:line-through;text-decoration-thickness:1px}
.pill-void i{display:none}
.overlay{position:absolute;inset:0;background:rgba(10,10,10,.5);display:grid;place-items:center;z-index:8;padding:var(--sp-5)}
.overlay.sheet{place-items:end stretch;padding:0}
.overlay .modal{max-width:540px}
.overlay.sheet .modal{max-width:none;border-radius:var(--r-lg) var(--r-lg) 0 0}
.drop{display:flex;align-items:center;gap:var(--sp-3);border:1px dashed var(--border);border-radius:var(--r-md);padding:var(--sp-3) var(--sp-4);background:var(--surface-2);font-size:var(--fs-sm)}
.drop .ic{color:var(--text-muted)} .drop b{font-weight:600}
.file-chip{display:flex;align-items:center;gap:var(--sp-3);border:1px solid var(--border-soft);border-radius:var(--r-md);padding:8px 10px;font-size:var(--fs-sm);background:var(--surface)}
.file-chip .grow{flex:1;min-width:0;display:flex;flex-direction:column;line-height:1.3}
.amount{position:relative} .amount .input{padding-left:26px;text-align:right;font-variant-numeric:tabular-nums}
.amount::before{content:"₹";position:absolute;left:10px;top:50%;transform:translateY(-50%);color:var(--text-muted);font-size:var(--fs-md)}
.cat-list{display:flex;flex-direction:column}
.cat-row{display:grid;grid-template-columns:1fr auto;gap:4px var(--sp-3);padding:10px 0;border-bottom:1px solid var(--border-soft)}
.cat-row:last-child{border-bottom:0}
.cat-row .meter{grid-column:1/-1;height:4px}
.cat-row .money{font-weight:600}
.rate-layout{display:grid;grid-template-columns:320px 1fr;gap:var(--sp-5);align-items:start}
.mob .rate-layout{grid-template-columns:1fr}
.wlist{display:flex;flex-direction:column}
.wlist button{display:grid;grid-template-columns:1fr auto;gap:2px var(--sp-3);text-align:left;border:0;border-bottom:1px solid var(--border-soft);background:none;color:var(--text);font:inherit;padding:12px var(--sp-5);cursor:pointer;align-items:center}
.wlist button:last-child{border-bottom:0}
.wlist button:hover{background:var(--surface-2)}
.wlist button[aria-current="true"]{background:var(--surface-2);box-shadow:inset 3px 0 0 var(--accent)}
.wlist small{color:var(--text-muted);font-size:var(--fs-xs)}
.admin-tag{display:inline-flex;align-items:center;gap:4px;font-size:11px;font-weight:600;letter-spacing:.08em;text-transform:uppercase;color:var(--text-muted);border:1px solid var(--border-soft);border-radius:var(--r-sm);padding:2px 6px}
.admin-tag .ic{width:12px;height:12px}
.t .sub-in{display:flex;flex-direction:column;gap:var(--sp-2);padding:var(--sp-2) 0}
.t .sub-head{display:flex;justify-content:space-between;align-items:center;gap:var(--sp-3);flex-wrap:wrap;font-size:var(--fs-sm)}
.t .sub-head strong{font-weight:600}
.t .xbtn{width:28px;height:28px;margin-left:-6px;color:var(--text-muted)}
.t .xbtn.open .ic{transform:rotate(90deg)}
.t td.wrap{white-space:normal;min-width:180px}
.dim{color:var(--text-muted)}
.inline-pay{display:grid;grid-template-columns:150px 140px 1fr 1.2fr auto;gap:var(--sp-2);align-items:end}
.row-flag{display:inline-flex;vertical-align:-3px;color:var(--warn);margin-left:6px}
.row-flag .ic{width:15px;height:15px}
.tabs-wrap{margin-bottom:calc(var(--sp-1) * -1)}
.split{display:grid;grid-template-columns:1fr 1fr;gap:var(--sp-5);align-items:start}
.mob .split{grid-template-columns:1fr}
.mob .inline-pay{grid-template-columns:1fr 1fr} .mob .inline-pay .full{grid-column:1/-1}
@media (max-width:700px){.doc .kpis,.doc .kpis.k4{grid-template-columns:1fr 1fr}.doc .kpi{border-left:0;border-top:1px solid var(--border-soft)}.doc .kpi:nth-child(-n+2){border-top:0}.doc .kpi:nth-child(2n){border-left:1px solid var(--border-soft)}}
.ct-table{width:100%}
.palette-roles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:var(--sp-3)}
.role-card{display:flex;gap:var(--sp-3);align-items:center;padding:var(--sp-3) var(--sp-4)}
.role-card .chip{grid-row:auto;flex:none}
.brand-row{display:flex;flex-wrap:wrap;gap:var(--sp-4)}
.brand-tile{flex:1 1 220px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:var(--sp-3);padding:var(--sp-5);border-radius:var(--r-lg);border:1px solid var(--border-soft);background:var(--surface);color:var(--text);min-height:200px}
.brand-tile small{color:var(--text-muted);font-size:var(--fs-xs);font-family:var(--mono)}
'''

# ---------------------------------------------------------------- helpers
def ic(n, cls='ic'):
    return f'<svg class="{cls}" aria-hidden="true"><use href="#i-{n}"/></svg>'
def inr(p):
    neg = p < 0; p = abs(p); r, ps = divmod(p, 100); s = str(r)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head: parts.insert(0, head)
        s = ','.join(parts) + ',' + tail
    return ('−' if neg else '') + '₹' + s + '.' + f'{ps:02d}'
def R(rupees):  # rupees (may be float with 2 decimals) -> paise int
    return int(round(rupees * 100))
def money(p, sign=False):
    cls = 'money'
    if sign:
        cls += ' neg' if p < 0 else (' pos' if p > 0 else ' zero')
    return f'<span class="{cls}">{inr(p)}</span>'
def pill(tone, text, dot=True):
    return f'<span class="pill pill-{tone}">{"<i></i>" if dot else ""}{text}</span>'
STATUS_TONE = {'draft': 'neutral', 'sent': 'info', 'partial': 'warn', 'overdue': 'danger', 'paid': 'ok', 'void': 'void'}
def spill(s):
    return pill(STATUS_TONE[s], s)
def sp(x):
    return ('−' if x < 0 else '') + f'{abs(x):.1f} %'
def pct(x):
    return f'{x:.1f} %'
def meter_cell(cost, budget, head=None):
    if budget == 0:
        return '<span class="muted small">No budget</span>'
    u = cost / budget * 100; tone = 'danger' if u >= 100 else 'warn' if u >= 80 else 'ok'
    extra = pill('danger', 'over budget') if u >= 100 else ''
    if head:
        return (f'<span class="meter-cell"><span>{head}</span><span class="meter-meta">{pct(u)}</span>'
                f'<span class="meter meter-{tone}" role="meter" aria-valuenow="{u:.1f}" aria-valuemin="0" aria-valuemax="100" aria-label="Budget used"><i style="width:{min(u,100):.1f}%"></i></span>{extra}</span>')
    return (f'<span class="meter-cell"><span class="meter-meta">{pct(u)} used</span>{extra or "<span></span>"}'
            f'<span class="meter meter-{tone}" role="meter" aria-valuenow="{u:.1f}" aria-valuemin="0" aria-valuemax="100" aria-label="Budget used"><i style="width:{min(u,100):.1f}%"></i></span></span>')
def btn(label, v='secondary', icon=None, sm=False, extra=''):
    return f'<button type="button" class="btn btn-{v}{" btn-sm" if sm else ""}{extra}">{ic(icon) if icon else ""}<span>{label}</span></button>'
def field(label, ctrl, hint='', cls=''):
    return f'<label class="field {cls}"><span class="lbl">{label}</span>{ctrl}{f"<span class=hint>{hint}</span>" if hint else ""}</label>'
def sel(v, cls=''):
    return f'<span class="select {cls}"><select><option>{v}</option></select>{ic("chev-down")}</span>'
def inp(v, t='text', cls=''):
    return f'<input class="input {cls}" type="{t}" value="{html.escape(v)}">'
def amt(v):
    return f'<span class="amount"><input class="input" type="text" inputmode="decimal" value="{v}"></span>'
def table(caption, heads, rows, foot=None, cls='', bare=False):
    th = ''.join(f'<th scope="col"{" class=num" if n else ""}>{h}</th>' for h, n in heads)
    body = ''.join(rows)
    tf = f'<tfoot>{foot}</tfoot>' if foot else ''
    return f'<div class="tbl-card {"bare" if bare else ""} {cls}"><table class="t"><caption class="sr">{caption}</caption><thead><tr>{th}</tr></thead><tbody>{body}</tbody>{tf}</table></div>'
def tr(cells, cls=''):
    out = ''
    for c in cells:
        if isinstance(c, tuple):
            v, k = c; out += f'<td class="{k}">{v}</td>'
        else:
            out += f'<td>{c}</td>'
    return f'<tr class="{cls}">{out}</tr>'
def ph(title, sub, actions=''):
    return f'<header class="ph"><div><h1 class="ph-title">{title}</h1><p class="ph-sub">{sub}</p></div><div class="ph-actions">{actions}</div></header>'
def kpis(items, cls=''):
    return '<div class="kpis ' + cls + '">' + ''.join(
        f'<div class="kpi"><span class="kpi-l">{l}</span><span class="kpi-v{(" " + vc) if vc else ""}">{v}</span><span class="kpi-s">{s}</span></div>' for l, v, s, vc in items) + '</div>'

NAV = [('Monitor', [('live', 'Live board', 'live'), ('hours', 'Hours', 'clock'), ('alerts', 'Alerts', 'bell')]),
       ('Work', [('projects', 'Projects', 'folder'), ('files', 'Files', 'file'), ('reports', 'Daily reports', 'report'), ('sessions', 'Sessions', 'sessions')]),
       ('Finance', [('fin', 'Overview', 'finance'), ('exp', 'Expenses', 'receipt'), ('inv', 'Invoices', 'invoice')]),
       ('Admin', [('workers', 'Workers', 'users'), ('devices', 'Devices', 'device'), ('rates', 'Cost rates', 'rate')])]
def sidebar(active, role='admin', collapsed=False, drawer=False, tip=None):
    groups = ''
    for g, items in NAV:
        if g == 'Admin' and role != 'admin':
            continue
        links = ''
        for k, label, icon in items:
            a = k == active
            extra = '<span class="count">3</span>' if k == 'alerts' else ''
            t = f'<span class="tip">{label}</span>' if tip == k else ''
            links += f'<a href="#" class="sb-link{" active" if a else ""}{" is-hover" if tip == k else ""}"{" aria-current=page" if a else ""}>{ic(icon)}<span class="sb-text">{label}</span>{extra}{t}</a>'
        groups += f'<div class="sb-group"><div class="sb-label">{g}</div>{links}</div>'
    name, ini = ('Admin', 'A') if role == 'admin' else ('Manager One', 'M')
    brand = '<span class="logo full" role="img" aria-label="SQUAREM"><i class="l"></i><i class="d"></i></span><span class="logo mark" role="img" aria-label="SQUAREM"><i class="l"></i><i class="d"></i></span><span class="sb-text brand-sub">Console</span>'
    if drawer:
        brand += '<button type="button" class="icon-btn" aria-label="Close menu">' + ic('close') + '</button>'
    coll = '' if drawer else f'<button type="button" class="sb-collapse" aria-label="{"Expand" if collapsed else "Collapse"} sidebar">{ic("chev-right" if collapsed else "chev-left")}</button>'
    cls = 'sb' + (' collapsed' if collapsed else '') + (' drawer' if drawer else '')
    return (f'<aside class="{cls}"><div class="sb-brand">{brand}</div><nav class="sb-nav" aria-label="Main">{groups}</nav><div class="sb-foot">{coll}'
            f'<button type="button" class="sb-user" aria-haspopup="menu" aria-expanded="false"><span class="avatar">{ini}</span><span class="sb-text who"><strong>{name}</strong>{pill("info", role)}</span><span class="sb-text">{ic("chev-down", "ic ic-xs")}</span></button></div></aside>')
def theme_attr(theme):
    return f' data-theme="{theme}"' if theme else ''
def desk(caption, active, main, theme=None, role='admin', collapsed=False, overlay='', tip=None):
    return (f'<figure class="shot"><figcaption>{caption}</figcaption><div class="fit" data-w="1280"><div class="frame desk"{theme_attr(theme)}>'
            f'<div class="app{" is-collapsed" if collapsed else ""}">{sidebar(active, role, collapsed, tip=tip)}<main class="main">{main}</main></div>{overlay}</div></div></figure>')
def topbar(ini='A'):
    return (f'<header class="topbar"><button type="button" class="icon-btn" aria-label="Open menu" aria-expanded="false">{ic("menu")}</button>'
            f'<span class="tb-brand"><span class="logo mark sm" role="img" aria-label="SQUAREM"><i class="l"></i><i class="d"></i></span>SQUAREM</span><span class="avatar sm">{ini}</span></header>')
def mob(caption, main, theme=None, ini='A', overlay='', drawer=None):
    d = ''
    if drawer:
        d = '<div class="scrim"></div>' + sidebar(drawer[0], drawer[1], drawer=True)
    return (f'<figure class="shot"><figcaption>{caption}</figcaption><div class="fit" data-w="390"><div class="frame mob"{theme_attr(theme)}>'
            f'<div class="app-m">{topbar(ini)}<main class="main">{main}</main>{d}</div>{overlay}</div></div></figure>')
def screen(id_, title, desc, desks, phones):
    return (f'<section class="screen" id="{id_}"><div class="sec-head"><h3>{title}</h3><p>{desc}</p></div>{"".join(desks)}'
            f'<div class="phones">{"".join(phones)}</div></section>')

# ---------------------------------------------------------------- data
TODAY = '2026-10-18'
PROJ = [  # code, name, client, budget, labour, expenses, invoiced, received, overdue, incomplete, mgr1
    ('P-001', 'Demo Villa', 'Acme', R(1200000), R(316275), R(83730), R(730000), R(400000), 0, True, True),
    ('P-002', 'Office Tower', 'Globex', R(2000000), R(405350), R(107339), R(520000), 0, R(400000), False, False),
    ('P-003', 'Riverside Offices', 'Initech', R(800000), R(590400), R(82000), R(750000), R(600000), 0, False, False),
    ('P-004', 'Hillside School', 'Umbrella Trust', R(500000), R(461200), R(77700), R(450000), R(450000), 0, False, False),
]
def pcalc(p):
    code, name, client, bud, lab, exp, inv, rec, ovd, inc, m = p
    cost = lab + exp; prof = inv - cost; out = inv - rec
    marg = prof / inv * 100 if inv else None; used = cost / bud * 100 if bud else None
    return dict(code=code, name=name, client=client, budget=bud, labour=lab, expenses=exp, cost=cost, invoiced=inv, received=rec,
                outstanding=out, overdue=ovd, profit=prof, margin=marg, used=used, inc=inc, mgr=m)
PC = [pcalc(p) for p in PROJ]
EXP = [  # date, project, category, desc, vendor, amount, receipt, by
    ('2026-10-14', 'P-001', 'software', 'AutoCAD licence (annual, 1 seat)', 'Autodesk India', R(28320), True, 'Admin'),
    ('2026-10-12', 'P-001', 'travel', 'Site travel, Pune site visit', 'Ola Cabs', R(3460), False, 'Manager One'),
    ('2026-10-09', 'P-001', 'printing', 'Printing A1, 24 sheets', 'Print Hub, FC Road', R(4800), True, 'Manager One'),
    ('2026-10-06', 'P-002', 'subcontractor', 'Structural consultant, stage 1', 'Rao &amp; Associates', R(85000), True, 'Admin'),
    ('2026-10-03', 'P-002', 'equipment', 'Laser distance meter', 'Bosch Store', R(12499), False, 'Admin'),
    ('2026-09-28', 'P-001', 'fees', 'Municipal plan scrutiny fee', 'Pune Municipal Corp.', R(45000), True, 'Admin'),
    ('2026-09-22', 'P-002', 'travel', 'Site travel, Mumbai return flight', 'IndiGo', R(9840), False, 'Admin'),
    ('2026-09-18', 'P-001', 'other', 'Model making materials', 'Hobby Ideas', R(2150), False, 'Manager One'),
]
assert sum(e[5] for e in EXP if e[1] == 'P-001') == PC[0]['expenses']
assert sum(e[5] for e in EXP if e[1] == 'P-002') == PC[1]['expenses']
INV = [  # number, project, issue, due, amount, stored, payments[(date, amount, method, ref)], notes
    ('SQ-2026-0001', 'P-001', '2026-08-20', '2026-09-19', R(300000), 'sent', [('2026-09-05', R(300000), 'bank', 'NEFT N248260031177')], 'Concept design stage'),
    ('SQ-2026-0002', 'P-001', '2026-09-25', '2026-10-25', R(250000), 'sent', [('2026-10-08', R(100000), 'upi', 'UPI 628104455120')], 'Working drawings, part 1'),
    ('SQ-2026-0003', 'P-002', '2026-08-30', '2026-09-29', R(400000), 'sent', [], 'Schematic design'),
    ('SQ-2026-0004', 'P-001', '2026-10-15', '2026-11-14', R(180000), 'draft', [], 'Working drawings, part 2'),
    ('SQ-2026-0005', 'P-002', '2026-09-10', '2026-10-10', R(75000), 'void', [], 'Issued with wrong amount; replaced by SQ-2026-0006'),
    ('SQ-2026-0006', 'P-002', '2026-09-12', '2026-10-27', R(120000), 'sent', [], 'Site survey and measured drawings'),
]
def eff(i):
    num, pr, iss, due, a, st, pays, n = i; rec = sum(p[1] for p in pays)
    if st == 'void': return 'void', rec
    if rec >= a: return 'paid', rec
    if rec > 0: return 'partial', rec
    if st == 'sent' and due < TODAY: return 'overdue', rec
    return st, rec
for code in ('P-001', 'P-002'):
    pc = next(p for p in PC if p['code'] == code)
    nonvoid = [i for i in INV if i[1] == code and i[5] != 'void']
    assert sum(i[4] for i in nonvoid) == pc['invoiced'], code
    assert sum(eff(i)[1] for i in nonvoid) == pc['received'], code
    assert sum(i[4] - eff(i)[1] for i in nonvoid if eff(i)[0] == 'overdue') == pc['overdue'], code
assert sorted({eff(i)[0] for i in INV}) == sorted(STATUS_TONE)
LAB = [  # name, emp, active h:mm, overtime h:mm, labour, rate note
    ('Demo Worker', 'EMP001', '202:30', '4:00', R(182075), '₹850.00 → ₹950.00 / h'),
    ('Second Worker', 'EMP002', '118:15', '2:30', R(134200), '₹1,100.00 / h'),
    ('Lena Fischer', 'EMP003', '11:40', '0:00', 0, None),
]
assert sum(l[4] for l in LAB) == PC[0]['labour']
# Demo Worker: Jul–Sep 160 h × 850 + Oct 42.5 h × 950 + 4 h OT × 950 × 1.5
assert R(160 * 850 + 42.5 * 950 + 4 * 950 * 1.5) == LAB[0][4]
assert R(118.25 * 1100 + 2.5 * 1100 * 1.5) == LAB[1][4]
MONTHS = [('Jul', R(52700), 0, 0), ('Aug', R(96250), 0, R(300000)), ('Sep', R(102450), R(47150), R(250000)), ('Oct', R(64875), R(36580), R(180000))]
assert sum(m[1] for m in MONTHS) == PC[0]['labour'] and sum(m[2] for m in MONTHS) == PC[0]['expenses'] and sum(m[3] for m in MONTHS) == PC[0]['invoiced']
CATS = {}
for e in EXP:
    if e[1] == 'P-001': CATS[e[2]] = CATS.get(e[2], 0) + e[5]

# ---------------------------------------------------------------- chart
def money_chart(months, title_id, W=900):
    H, left, right, top, bottom = 260, 56, W - 8, 16, 222
    vmax = 400000_00; step = 100000_00
    def y(v): return bottom - (bottom - top) * v / vmax
    out = [f'<svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-labelledby="{title_id}"><title id="{title_id}">Cost and invoiced per month, P-001</title>']
    for k in range(0, 5):
        v = k * step; yy = y(v)
        lab = '₹0' if k == 0 else f'₹{k}L'
        out.append(f'<line class="grid" x1="{left}" x2="{right}" y1="{yy:.1f}" y2="{yy:.1f}"/><text class="axis" x="{left-8}" y="{yy+4:.1f}" text-anchor="end">{lab}</text>')
    n = len(months); slot = (right - left) / n; bw = 52 if W > 600 else 30
    for i, (m, lab, ex, inv) in enumerate(months):
        cx = left + slot * i + slot / 2; cost = lab + ex
        for j, (v, cls, nm) in enumerate(((cost, 'b-a', 'cost'), (inv, 'b-g', 'invoiced'))):
            x = cx - bw - 3 if j == 0 else cx + 3; yy = y(v); h = bottom - yy
            if v:
                out.append(f'<rect class="{cls}" x="{x:.1f}" y="{yy:.1f}" width="{bw}" height="{h:.1f}" rx="2"><title>{m} 2026: {inr(v)} {nm}</title></rect>')
                out.append(f'<text class="val" x="{x+bw/2:.1f}" y="{yy-6:.1f}" text-anchor="middle">{v/100/100000:.2f}L</text>' if W > 600 else '')
            else:
                out.append(f'<text class="val" x="{x+bw/2:.1f}" y="{bottom-6:.1f}" text-anchor="middle">0</text>')
        out.append(f'<text class="axis" x="{cx:.1f}" y="{bottom+22}" text-anchor="middle">{m}{" 2026" if W > 600 else ""}</text>')
    out.append('</svg>')
    return ''.join(out)
LEGEND = '<div class="legend"><span><i class="sw sw-a"></i>Cost (labour + expenses)</span><span><i class="sw sw-g"></i>Invoiced</span><span class="muted">Rupees, lakhs (L = ₹1,00,000)</span></div>'

# ================================================================ SCREENS
def logo_full(cls=''):
    return f'<span class="logo full {cls}" role="img" aria-label="SQUAREM"><i class="l"></i><i class="d"></i></span>'
def logo_mark(cls=''):
    return f'<span class="logo mark {cls}" role="img" aria-label="SQUAREM"><i class="l"></i><i class="d"></i></span>'

def login_card(m=False, err=False):
    pw_cls = 'pw is-error' if err else 'pw'
    b = f'<div class="banner banner-danger" role="alert">{ic("alert")}<span>Invalid username or password</span></div>' if err else ''
    return (f'<div class="login{" m" if m else ""}"><form class="card login-card"><div class="login-brand">{logo_full("lg")}<p class="muted">Console sign in</p></div>'
            f'{field("Username", inp("manager1"))}{field("Password", inp("••••••••••", cls=pw_cls))}{b}'
            f'<button type="button" class="btn btn-primary block"><span>Sign in</span></button><p class="login-foot muted">Trouble signing in? Ask your administrator.</p></form></div>')
def login_desk(caption, theme=None):
    return f'<figure class="shot"><figcaption>{caption}</figcaption><div class="fit" data-w="1280"><div class="frame desk"{theme_attr(theme)}><main>{login_card()}</main></div></div></figure>'
def login_mob(caption, theme=None, err=False):
    return f'<figure class="shot"><figcaption>{caption}</figcaption><div class="fit" data-w="390"><div class="frame mob"{theme_attr(theme)}><div class="app-m"><main>{login_card(True, err)}</main></div></div></div></figure>'
S_LOGIN = screen('s-login', 'Login', 'Logo centred above the form on the dot grid; no wordmark text is repeated because the logo carries it. The black logo shows in light, the white logo in dark. Error state on phone uses the ErrorBanner pattern.',
                 [login_desk('Desktop 1280 · follows page theme'), login_desk('Desktop 1280 · forced dark (white logo)', 'dark')],
                 [login_mob('Phone 390 · forced light · error', 'light', True), login_mob('Phone 390 · forced dark', 'dark')])

# ---- Live board: reuse plan 03 main content
LIVE = BIG[27562:47090]
def grab_main(chunk):
    a = chunk.find('<main class="main">') + len('<main class="main">'); b = chunk.find('</main>', a); return chunk[a:b]
LIVE_MAIN = grab_main(LIVE[369:5637]); LIVE_MAIN_M = grab_main(LIVE[11772:14596])
S_LIVE = screen('s-live', 'Live board with sidebar', 'The sidebar carries the full logo (88 px) with a small spaced "Console" label; collapsed it shows the square-M mark only. Groups: Monitor, Work, Finance (new: Overview, Expenses, Invoices) and Admin (Workers, Devices, Cost rates). Active link is ink on grey with a 3 px ink bar. The phone top bar uses the mark plus a spaced SQUAREM wordmark.',
                [desk('Desktop 1280 · admin · follows page theme', 'live', LIVE_MAIN),
                 desk('Desktop 1280 · forced dark · sidebar collapsed · tooltip on Overview', 'live', LIVE_MAIN, 'dark', collapsed=True, tip='fin')],
                [mob('Phone 390 · follows page theme', LIVE_MAIN_M), mob('Phone 390 · forced dark · drawer open (manager: no Admin group)', LIVE_MAIN_M, 'dark', 'M', drawer=('live', 'manager'))])

# ---- Finance overview
def ov_main(rows, mobile=False, manager=False):
    tot = {k: sum(p[k] for p in rows) for k in ('budget', 'cost', 'invoiced', 'received', 'outstanding', 'overdue', 'profit', 'labour', 'expenses')}
    marg = tot['profit'] / tot['invoiced'] * 100
    used = tot['cost'] / tot['budget'] * 100
    k = kpis([('Budget', inr(tot['budget']), f'{pct(used)} used', ''),
              ('Cost', inr(tot['cost']), 'labour + expenses', ''),
              ('Invoiced', inr(tot['invoiced']), 'void excluded', ''),
              ('Received', inr(tot['received']), f'{tot["received"]/tot["invoiced"]*100:.1f} % of invoiced', ''),
              ('Outstanding', inr(tot['outstanding']), (f'<span class="trend-danger">{inr(tot["overdue"])} overdue</span>' if tot['overdue'] else 'nothing overdue'), ''),
              ('Profit', f'<span class="money {"pos" if tot["profit"] >= 0 else "neg"}">{inr(tot["profit"])}</span>', f'{marg:.1f} % margin', '')])
    filt = (f'<div class="card filters">{field("From", inp("2026-04-01", "date"))}{field("To", inp(TODAY, "date"))}'
            f'{field("Client", sel("All clients"))}<div class="filters-end">{btn("Download CSV", "secondary", "download")}</div></div>')
    trs = ''
    for p in rows:
        flag = f'<span class="row-flag" title="Labour cost incomplete">{ic("alert")}</span>' if p['inc'] else ''
        m = '—' if p['margin'] is None else f'<span class="money {"pos" if p["margin"] >= 0 else "neg"}">{sp(p["margin"])}</span>'
        bud = meter_cell(p['cost'], p['budget'], money(p['budget']))
        trs += tr([f'<a href="#" class="code">{p["code"]}</a> {p["name"]}{flag}', bud, (money(p['cost']), 'num'), (money(p['invoiced']), 'num'),
                   (money(p['received']), 'num'), (money(p['outstanding']) + (f'<br><span class="small trend-danger">{inr(p["overdue"])} overdue</span>' if p['overdue'] else ''), 'num'), (m, 'num')])
    foot = tr([f'{len(rows)} project{"s" if len(rows) > 1 else ""}', money(tot['budget']), (money(tot['cost']), 'num'), (money(tot['invoiced']), 'num'),
               (money(tot['received']), 'num'), (money(tot['outstanding']), 'num'), (f'<span class="money {"pos" if marg >= 0 else "neg"}">{sp(marg)}</span>', 'num')], 'total')
    t = table('Project finance', [('Project', 0), ('Budget · used', 0), ('Cost', 1), ('Invoiced', 1), ('Received', 1), ('Outstanding', 1), ('Margin', 1)], [trs], foot, 'compact-wrap')
    hint = f'<p class="scroll-hint">{ic("chev-right", "ic ic-xs")}Swipe the table sideways for all columns</p>' if mobile else ''
    sub = 'Your projects · 1 Apr – 18 Oct 2026' if manager else 'All projects · 1 Apr – 18 Oct 2026'
    ban = ''
    if any(p['inc'] for p in rows):
        ban = (f'<div class="banner banner-warn">{ic("alert")}<div><strong>Labour cost is incomplete on 1 project</strong><span>Some hours have no cost rate, so they cost ₹0.00. '
               + ('An admin needs to add the rate.' if manager else 'Add the missing rate under Cost rates.') + '</span></div>'
               + ('' if manager else btn('Open Cost rates', 'secondary', sm=True)) + '</div>')
    return ph('Finance overview', sub) + k + filt + ban + t + hint
S_OVERVIEW = screen('s-overview', 'Finance overview', 'KPI strip on top (sums of the rows below), then date filters with Download CSV, then the portfolio table. Budget and its meter share one cell: ok below 80 %, warn from 80 %, danger plus an "over budget" pill from 100 %. Negative margin and amounts are red with a true minus sign. Rows open the project Finance tab. The warn triangle marks <code>labour_incomplete</code>.',
                    [desk('Desktop 1280 · admin · all projects · follows page theme', 'fin', ov_main(PC)),
                     desk('Desktop 1280 · forced dark · manager1 (only P-001, no Admin group)', 'fin', ov_main(PC[:1], manager=True), 'dark', 'manager')],
                    [mob('Phone 390 · admin · follows page theme', ov_main(PC, True)), mob('Phone 390 · forced dark · manager1', ov_main(PC[:1], True, True), 'dark', 'M')])

# ---- Expenses
CATL = {'travel': 'Travel', 'software': 'Software', 'printing': 'Printing', 'subcontractor': 'Subcontractor', 'equipment': 'Equipment', 'fees': 'Fees', 'other': 'Other'}
def d(s):  # 2026-10-14 -> 14 Oct 2026
    y, m, dd = s.split('-'); return f'{int(dd)} {["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"][int(m)-1]} {y}'
def exp_main(mobile=False, rows=EXP):
    filt = (f'<div class="card filters">{field("Project", sel("All projects"))}{field("Category", sel("All categories"))}'
            f'{field("From", inp("2026-09-01", "date"))}{field("To", inp(TODAY, "date"))}</div>')
    trs = ''
    for e in rows:
        rc = f'<a href="#" class="small">{ic("receipt", "ic ic-xs")} Receipt</a>' if e[6] else '<span class="muted">—</span>'
        trs += tr([d(e[0]), f'<a href="#" class="code">{e[1]}</a>', CATL[e[2]], (f'{e[3]}<br><span class="small muted">{e[4]}</span>', 'wrap'), (money(e[5]), 'num'), rc, f'<span class="muted">{e[7]}</span>',
                   (f'<button type="button" class="icon-btn sm" aria-label="Edit expense">{ic("edit")}</button><button type="button" class="icon-btn sm" aria-label="Delete expense">{ic("trash")}</button>', 'actions')])
    foot = tr([f'{len(rows)} expenses', '', '', 'Total', (money(sum(e[5] for e in rows)), 'num'), '', '', ''], 'total')
    t = table('Expenses', [('Date', 0), ('Project', 0), ('Category', 0), ('Description · vendor', 0), ('Amount', 1), ('Receipt', 0), ('Added by', 0), ('', 0)], [trs], foot, 'compact-wrap')
    hint = f'<p class="scroll-hint">{ic("chev-right", "ic ic-xs")}Swipe the table sideways for all columns</p>' if mobile else ''
    act = btn('Download CSV', 'secondary', 'download') + btn('Add expense', 'primary', 'plus')
    return ph('Expenses', 'Project costs with receipts', act) + filt + t + hint
def exp_modal(sheet=False):
    body = (f'<div class="form-grid">{field("Project", sel("P-001 · Demo Villa"))}{field("Date", inp(TODAY, "date"))}'
            f'{field("Category", sel("Printing"))}{field("Amount", amt("6,240.00"), "Rupees, up to 2 decimals")}'
            f'{field("Vendor", inp("Print Hub, FC Road"))}{field("Description", inp("Printing A1, revised set, 31 sheets"))}</div>'
            f'<div class="field mt"><span class="lbl">Receipt <span class="muted" style="font-weight:400">(optional)</span></span>'
            f'<div class="file-chip">{ic("file")}<span class="grow"><strong>printhub-inv-5531.pdf</strong><span class="small muted">412 KB · PDF</span></span><button type="button" class="icon-btn sm" aria-label="Remove file">{ic("close")}</button></div>'
            f'<div class="drop">{ic("upload")}<span><b>Choose a file</b> or drop it here to replace<br><span class="muted">PDF, PNG, JPG or WebP, up to 10 MB</span></span></div></div>')
    return (f'<div class="overlay{" sheet" if sheet else ""}"><div class="modal" role="dialog" aria-modal="true" aria-labelledby="m-exp"><div class="modal-head"><h2 id="m-exp">Add expense</h2>'
            f'<button type="button" class="icon-btn" aria-label="Close">{ic("close")}</button></div><div class="modal-body">{body}</div>'
            f'<div class="modal-foot">{btn("Cancel", "secondary")}{btn("Save expense", "primary")}</div></div></div>')
S_EXPENSES = screen('s-expenses', 'Expenses', 'Filters (Project, Category, From, To), then the table with a total row; description wraps with the vendor below it. Receipts open through the authenticated endpoint. Add / edit uses a Modal with the receipt upload (current file chip plus drop zone, PDF/PNG/JPG/WebP up to 10 MB); on phone the Modal is a bottom sheet. Delete asks with ConfirmDialog.',
                    [desk('Desktop 1280 · Add expense Modal open · follows page theme', 'exp', exp_main(), overlay=exp_modal()),
                     desk('Desktop 1280 · forced dark · list', 'exp', exp_main(), 'dark')],
                    [mob('Phone 390 · forced dark · list', exp_main(True), 'dark'), mob('Phone 390 · Add expense sheet · forced light', exp_main(True), 'light', overlay=exp_modal(True))])

# ---- Invoices
def inv_main(mobile=False, open_='SQ-2026-0002'):
    filt = (f'<div class="card filters">{field("Project", sel("All projects"))}{field("Status", sel("All statuses"))}'
            f'{field("From", inp("2026-04-01", "date"))}{field("To", inp(TODAY, "date"))}</div>')
    trs = ''; tot_a = tot_o = 0
    for i in INV:
        st, rec = eff(i); num, pr, iss, due, a, _, pays, notes = i
        out = a - rec if st != 'void' else 0
        if st != 'void': tot_a += a; tot_o += out
        isopen = num == open_
        xb = f'<button type="button" class="icon-btn sm xbtn{" open" if isopen else ""}" aria-expanded="{"true" if isopen else "false"}" aria-label="Payments for {num}">{ic("chev-right")}</button>'
        dim = ' dim' if st == 'void' else ''
        due_c = f'<span class="trend-danger">{d(due)}</span>' if st == 'overdue' else d(due)
        trs += tr([xb, f'<span class="code{dim}">{num}</span>', f'<a href="#" class="code">{pr}</a>', d(iss), due_c, (f'<span class="money{dim}">{inr(a)}</span>', 'num'),
                   (money(out) if st != 'void' else '<span class="muted">—</span>', 'num'), spill(st),
                   (f'<button type="button" class="icon-btn sm" aria-label="Edit invoice">{ic("edit")}</button>', 'actions')], 'open' if isopen else '')
        if isopen:
            prow = ''.join(tr([d(p[0]), p[2].upper() if p[2] == 'upi' else p[2].capitalize(), f'<span class="mono">{p[3]}</span>', (money(p[1]), 'num'),
                               (f'<button type="button" class="icon-btn sm" aria-label="Delete payment">{ic("trash")}</button>', 'actions')]) for p in pays)
            nested = table(f'Payments for {num}', [('Date', 0), ('Method', 0), ('Reference', 0), ('Amount', 1), ('', 0)], [prow], cls='nested')
            form = (f'<div class="inline-pay">{field("Date", inp(TODAY, "date"))}{field("Amount", amt("1,50,000.00"))}{field("Method", sel("Bank transfer"))}'
                    f'{field("Reference", '<input class="input" type="text" placeholder="UTR or cheque no.">', cls="full")}<div class="full">{btn("Add payment", "primary", "plus")}</div></div>')
            sub = (f'<div class="sub-in"><div class="sub-head"><span><strong>Payments</strong> · {notes}</span><span>Received {money(rec)} of {money(a)} · '
                   f'<strong>{money(a-rec)} outstanding</strong></span></div>{nested}{form}<span class="hint">A payment cannot exceed the outstanding amount.</span></div>')
            trs += f'<tr class="sub"><td colspan="9">{sub}</td></tr>'
    foot = tr(['', f'{len(INV)} invoices', '', '', 'Total (void excluded)', (money(tot_a), 'num'), (money(tot_o), 'num'), '', ''], 'total')
    t = table('Invoices', [('', 0), ('Number', 0), ('Project', 0), ('Issued', 0), ('Due', 0), ('Amount', 1), ('Outstanding', 1), ('Status', 0), ('', 0)], [trs], foot, 'compact-wrap')
    hint = f'<p class="scroll-hint">{ic("chev-right", "ic ic-xs")}Swipe the table sideways for all columns</p>' if mobile else ''
    act = btn('Download CSV', 'secondary', 'download') + btn('New invoice', 'primary', 'plus')
    return ph('Invoices', 'Client invoices and payments received', act) + filt + t + hint
S_INVOICES = screen('s-invoices', 'Invoices', 'Filters (Project, Status, From, To). Status Pills: draft neutral, sent outlined ink (info), partial warn, overdue danger, paid ok, void neutral dashed and struck through. Overdue due dates are red. A row expands to its payments (nested table) with an inline Add payment form; the amount defaults to the outstanding.',
                    [desk('Desktop 1280 · SQ-2026-0002 expanded · follows page theme', 'inv', inv_main()),
                     desk('Desktop 1280 · forced dark · SQ-2026-0002 expanded', 'inv', inv_main(), 'dark')],
                    [mob('Phone 390 · forced dark · expanded', inv_main(True), 'dark'), mob('Phone 390 · follows page theme · collapsed', inv_main(True, None))])

# ---- Cost rates
WRK = [('Demo Worker', 'EMP001', '₹950.00 / h', 'since 1 Oct 2026', None), ('Second Worker', 'EMP002', '₹1,100.00 / h', 'since 1 Jan 2026', None),
       ('Lena Fischer', 'EMP003', None, '11:40 h without a rate', 'no rate')]
HIST = [('2026-10-01', R(950), 'Admin', 'current'), ('2026-01-01', R(850), 'Admin', 'previous')]
def rates_main():
    wl = ''
    for i, (n, e, r, s, flag) in enumerate(WRK):
        right = pill('warn', flag) if flag else f'<span class="money strong">{r}</span>'
        wl += f'<button type="button"{" aria-current=true" if i == 0 else ""}><span><strong>{n}</strong> <span class="muted small">{e}</span></span>{right}<small>{s}</small><span></span></button>'
    left = f'<section class="card flush"><div class="card-head pad"><h2>Workers</h2><span class="muted small">3 workers</span></div><div class="wlist">{wl}</div></section>'
    hrows = ''.join(tr([d(h[0]), (money(h[1]), 'num'), (money(h[1] * 3 // 2), 'num'), f'<span class="muted">{h[2]}</span>', pill('ok' if h[3] == 'current' else 'neutral', h[3]),
                        (f'<button type="button" class="icon-btn sm" aria-label="Delete rate">{ic("trash")}</button>', 'actions')]) for h in HIST)
    ht = table('Rate history, Demo Worker', [('Effective from', 0), ('Hourly', 1), ('Overtime (150 %)', 1), ('Added by', 0), ('', 0), ('', 0)], [hrows], bare=True)
    hist = f'<section class="card flush"><div class="card-head pad"><h2>Demo Worker · rate history</h2><span class="muted small">EMP001</span></div>{ht}</section>'
    form = (f'<form class="card"><div class="card-head"><h2>Add rate for Demo Worker</h2></div><div class="add-grid rate-add">{field("Hourly rate", amt("1,050.00"))}'
            f'{field("Effective from", inp("2027-01-01", "date"))}<div class="add-end">{btn("Add rate", "primary", "plus")}</div></div>'
            f'<p class="hint mt">Hours from this date use the new rate; earlier hours keep theirs. Overtime is costed at 150 %. Managers never see rates.</p></form>')
    ban = (f'<div class="banner banner-warn">{ic("alert")}<div><strong>Lena Fischer has no cost rate</strong><span>11:40 h on P-001 currently cost ₹0.00, so P-001 labour is incomplete.</span></div>{btn("Add her rate", "secondary", sm=True)}</div>')
    return ph('Cost rates', 'Hourly cost per worker, used to compute labour cost', '<span class="admin-tag">' + ic('lock') + 'Admin only</span>') + ban + f'<div class="rate-layout">{left}<div class="stack">{hist}{form}</div></div>'
S_RATES = screen('s-rates', 'Cost rates (admin only)', 'Admin group, admin role only. Worker list on the left (current rate, or a warn "no rate" pill), rate history and the add-rate form for the selected worker on the right. Rates are stored per effective date; the overtime column is derived. The warn banner is the admin variant of <code>labour_incomplete</code>.',
                 [desk('Desktop 1280 · follows page theme', 'rates', rates_main())], [mob('Phone 390 · forced dark', rates_main(), 'dark'), mob('Phone 390 · follows page theme', rates_main())])

# ---- Project detail -> Finance tab
def fin_tab(manager=False, mobile=False):
    p = PC[0]
    crumbs = f'<nav class="crumbs" aria-label="Breadcrumb"><a href="#">Projects</a>{ic("chev-right", "ic ic-xs")}<span>P-001</span></nav>'
    act = btn('Download CSV', 'secondary', 'download') + btn('Edit budget', 'secondary', 'edit')
    head = crumbs + ph('P-001 · Demo Villa', 'Acme · managed by Manager One', act)
    tabs = '<div class="tabs" role="tablist"><button role="tab" aria-selected="false">Details</button><button role="tab" aria-selected="false">Tasks</button><button role="tab" aria-selected="false">Team</button><button role="tab" aria-selected="true">Finance</button></div>'
    if manager:
        ban = f'<div class="banner banner-warn">{ic("alert")}<div><strong>Labour cost is incomplete</strong><span>Some tracked hours have no cost rate yet, so labour is shown lower than it is. An admin needs to add the rate.</span></div></div>'
    else:
        ban = f'<div class="banner banner-warn">{ic("alert")}<div><strong>Labour cost is incomplete</strong><span>Lena Fischer has 11:40 h on this project without a cost rate; those hours cost ₹0.00.</span></div>{btn("Set cost rates", "secondary", sm=True)}</div>'
    k = kpis([('Budget', inr(p['budget']), f'{pct(p["used"])} used', ''), ('Cost', inr(p['cost']), f'labour {inr(p["labour"])}', ''),
              ('Invoiced', inr(p['invoiced']), '3 invoices', ''), ('Received', inr(p['received']), f'{p["received"]/p["invoiced"]*100:.1f} % of invoiced', ''),
              ('Profit', f'<span class="money pos">{inr(p["profit"])}</span>', f'{p["margin"]:.1f} % margin', ''), ('Outstanding', inr(p['outstanding']), 'nothing overdue', '')])
    meter = (f'<div class="card pad"><div class="card-head" style="margin-bottom:var(--sp-2)"><h2>Budget</h2><span class="muted small">{inr(p["budget"]-p["cost"])} left of {inr(p["budget"])}</span></div>'
             f'<span class="meter meter-ok big" style="margin-top:0;max-width:none" role="meter" aria-valuenow="{p["used"]:.1f}" aria-valuemin="0" aria-valuemax="100" aria-label="Budget used"><i style="width:{p["used"]:.1f}%"></i></span>'
             f'<p class="small muted" style="margin-top:6px">{pct(p["used"])} used · warn from 80 %, over budget from 100 %</p></div>')
    chart = f'<section class="card pad chart-card" style="padding:var(--sp-5)"><div class="card-head"><h2>Cost vs invoiced by month</h2><span class="muted small">Jul – Oct 2026</span></div>{LEGEND}{money_chart(MONTHS, "fc-" + ("m" if mobile else "d") + ("g" if manager else "a"), 360 if mobile else 900)}</section>'
    total = sum(CATS.values())
    order = sorted(CATS.items(), key=lambda kv: -kv[1])
    cl = ''.join(f'<div class="cat-row"><span>{CATL[c]}</span><span class="money">{inr(v)}</span><span class="meter meter-ink"><i style="width:{v/order[0][1]*100:.1f}%"></i></span></div>' for c, v in order)
    cats = f'<section class="card pad"><div class="card-head"><h2>Expenses by category</h2><span class="muted small">{inr(total)} · 5 expenses</span></div><div class="cat-list">{cl}</div></section>'
    lrows = ''.join(tr([f'<span class="strong">{l[0]}</span> <span class="muted small">{l[1]}</span>', (l[2], 'num'), (l[3], 'num'),
                        (l[5] if l[5] else pill('warn', 'no rate')), (money(l[4]) if l[4] else '<span class="money zero">₹0.00</span>', 'num')]) for l in LAB)
    lfoot = tr(['Total', ('332:25', 'num'), ('6:30', 'num'), '', (money(p['labour']), 'num')], 'total')
    lab = (f'<section class="card flush"><div class="card-head pad"><h2>Labour by worker</h2><span class="admin-tag">{ic("lock")}Admin only</span></div>'
           + table('Labour by worker', [('Worker', 0), ('Active', 1), ('Overtime', 1), ('Rate', 0), ('Labour', 1)], [lrows], lfoot, bare=True) + '</section>')
    if manager:
        lab = (f'<section class="card pad"><div class="card-head"><h2>Labour</h2><span class="muted small">project total</span></div>'
               f'<p class="kpi-v">{inr(p["labour"])}</p><p class="small muted">332:25 h active · 6:30 h overtime. Per-worker amounts are visible to admins only.</p></section>')
    recent = [i for i in INV if i[1] == 'P-001']
    rrows = ''.join(tr([f'<a href="#" class="code">{i[0]}</a>', (money(i[4]), 'num'), (money(i[4] - eff(i)[1]), 'num'), spill(eff(i)[0])]) for i in sorted(recent, key=lambda x: x[2], reverse=True))
    rec = (f'<section class="card flush"><div class="card-head pad"><h2>Recent invoices</h2><a href="#" class="small">All invoices</a></div>'
           + table('Recent invoices', [('Number', 0), ('Amount', 1), ('Outstanding', 1), ('Status', 0)], [rrows], cls='compact-wrap', bare=True) + '</section>')
    return head + tabs + ban + k + meter + chart + f'<div class="split">{cats}{rec}</div>' + lab
S_FINTAB = screen('s-fintab', 'Project detail → Finance tab', 'KPI strip (Budget, Cost, Invoiced, Received, Profit, Outstanding), budget meter, monthly bar chart with cost in ink and invoiced in grey (bar titles give exact rupees), expenses by category with grey share bars, labour by worker (admin only, marked), recent invoices. The warn banner is the <code>labour_incomplete</code> variant: admins get the worker and a link to Cost rates, managers get a neutral sentence and only the labour total.',
                   [desk('Desktop 1280 · admin · labour_incomplete · follows page theme', 'projects', fin_tab()),
                    desk('Desktop 1280 · forced dark · manager1 (no per-worker labour)', 'projects', fin_tab(True), 'dark', 'manager')],
                   [mob('Phone 390 · forced dark · admin', fin_tab(False, True), 'dark'), mob('Phone 390 · manager1 · follows page theme', fin_tab(True, True), ini='M')])

# ================================================================ COMPONENTS
comp = BIG[193:25294]
r2 = [
    ('<svg class="ic" aria-hidden="true"><use href="#i-logo"/></svg><small>logo</small>', logo_mark() + '<small>mark</small>'),
    ('<div><span class="row-l">role</span>', '<div><span class="row-l">invoice</span>' + ''.join(spill(s) for s in STATUS_TONE) + '</div><div><span class="row-l">role</span>'),
    ('Every F4 component, with hover / focus / disabled / loading / error drawn statically where they apply.',
     'Every plan 03 component re-skinned to ink and grey (states drawn statically), plus the new finance pieces: Brand, Money, KPI strip, Meter, invoice status Pills and the finance BarChart.'),
    ('tone: ok / warn / danger / neutral / info', 'tone: ok / warn / danger / neutral / info (info is now an outlined ink pill, no tint)'),
]
for a, b in r2:
    assert a in comp, a[:50]; comp = comp.replace(a, b)
assert comp.endswith('</section>')
def cblock(title, desc, body):
    return f'<div class="comp"><div class="comp-head"><h3>{title}</h3><p>{desc}</p></div><div class="comp-body">{body}</div></div>'
brand = cblock('Brand · logo', 'Full logo in Sidebar (88 px wide) and Login (160 px); square-M mark when collapsed, in the phone top bar and the favicon. Swap by theme; alt text SQUAREM.',
    '<div class="brand-row">'
    + f'<div class="brand-tile" data-theme="light">{logo_full("xl")}<small>logo-black · light</small></div>'
    + f'<div class="brand-tile" data-theme="dark">{logo_full("xl")}<small>logo-white · dark</small></div>'
    + f'<div class="brand-tile" data-theme="light"><span style="display:flex;gap:16px;align-items:end">{logo_mark("md")}{logo_mark()}{logo_mark("sm")}</span><small>mark 40 / 28 / 24 · light</small></div>'
    + f'<div class="brand-tile" data-theme="dark"><span style="display:flex;gap:16px;align-items:end">{logo_mark("md")}{logo_mark()}{logo_mark("sm")}</span><small>mark · dark</small></div></div>'
    + '<p class="hint mt">Clear space: at least the height of the "m" around the logo. Never tint, outline or put the logo on a coloured fill; only ink on paper or paper on ink.</p>')
mrows = (tr(['Budget', (money(R(1200000)), 'num'), 'plain amount, tabular numerals, right aligned']) + tr(['Profit', (money(R(329995), True), 'num'), 'sign colour only for profit / margin'])
         + tr(['Loss', (money(-R(88900), True), 'num'), 'true minus sign (−), danger colour']) + tr(['No labour rate', ('<span class="money zero">₹0.00</span>', 'num'), 'muted zero'])
         + tr(['Margin, nothing invoiced', ('<span class="muted">—</span>', 'num'), 'null shows an em dash']))
money_c = cblock('Money', '<code>formatPaise</code> = Intl en-IN INR: lakh/crore grouping, 2 decimals. Colour only for signed results.',
    table('Money cell examples', [('Case', 0), ('Value', 1), ('Rule', 0)], [mrows], tr(['Total row', (money(R(1919069)), 'num'), 'bold on surface-2']), )
    + '<p class="hint mt">Input: <span class="amount" style="display:inline-block;width:200px;vertical-align:middle"><input class="input" value="12,00,000.00"></span> ₹ prefix, right aligned; <code>parseRupees</code> accepts commas.</p>')
kpi_c = cblock('KPI strip', 'One bordered strip, cells split by hairlines; label uppercase 12 px with wide tracking, value 20 px tabular, sub line muted. 6 across on desktop, 2 across on phone.',
    kpis([('Cost', inr(R(400005)), 'labour + expenses', ''), ('Invoiced', inr(R(730000)), '3 invoices', ''), ('Profit', f'<span class="money pos">{inr(R(329995))}</span>', '45.2 % margin', ''),
          ('Outstanding', inr(R(520000)), f'<span class="trend-danger">{inr(R(400000))} overdue</span>', '')], 'k4'))
meter_c = cblock('Meter (budget)', 'ok below 80 %, warn from 80 %, danger from 100 % with an "over budget" Pill; track is surface-2. Grey variant for share bars.',
    '<div class="grid3">' + ''.join(f'<div class="card pad">{meter_cell(c, b, money(b))}</div>' for c, b in ((R(400005), R(1200000)), (R(672400), R(800000)), (R(538900), R(500000))))
    + '</div><div class="card pad mt"><span class="meter meter-ink" style="max-width:420px"><i style="width:54%"></i></span><p class="hint" style="margin-top:6px">meter-ink: share of a total (expenses by category), not a status</p></div>')
pill_c = cblock('Pill · invoice status', '<code>status_effective</code> → tone: draft neutral, sent info (outlined ink), partial warn, overdue danger, paid ok, void neutral dashed + struck.',
    '<div class="pill-grid"><div>' + ''.join(spill(s) for s in STATUS_TONE) + '</div></div>')
comp = comp[:-len('</section>')] + brand + money_c + kpi_c + meter_c + pill_c + '</section>'
comp = comp.replace('id="components"><h2>Component sheet</h2>', 'id="components"><h2>Component sheet</h2>')

# ================================================================ NOTES + TOKENS
def swatches(p, theme):
    out = ''
    for k, v in p.items():
        out += f'<div class="swatch"><span class="chip" style="background:var(--{k})"></span><span class="sw-name">--{k}</span><span class="sw-hex">{v}</span><span class="sw-role">{ROLES[k]}</span></div>'
    return f'<div class="theme-col" data-theme="{theme}"><h4>{theme.capitalize()}</h4><div class="swatches">{out}</div></div>'
ctrows = ''.join(tr([n, f'<span class="muted">{u}</span>', (f'{l:.2f}', 'num'), (f'{d_:.2f}', 'num'), f'{"text" if t == 4.5 else "UI"} ≥ {t:g}', pill('ok', 'pass')]) for n, u, l, d_, t in CONTRAST)
low_t = min(min(l, d_) for n, u, l, d_, t in CONTRAST if t == 4.5); low_u = min(min(l, d_) for n, u, l, d_, t in CONTRAST if t == 3)
contrast_tbl = table('Contrast ratios in both themes', [('Pair', 0), ('Used for', 0), ('Light', 1), ('Dark', 1), ('Target', 0), ('', 0)], [ctrows])
NOTES = f'''<section class="doc-sec" id="notes"><h2>Design notes</h2><p class="lead">SQUAREM look for every page in <code>web/src/routes.ts</code> plus the new Finance pages. Slices 04 and 05 build to this sheet. The toggle (top right) switches every frame that "follows page theme"; frames marked forced keep their theme.</p>
<div class="notes"><div class="card"><h3>Direction: ink on paper</h3><ul>
<li>Monochrome like the logo: <b>ink</b> #0a0a0a on <b>paper</b> #f4f4f4 / #ffffff; dark theme is paper #fafafa on near-black #0d0d0d. Neutrals are true greys (R = G = B), no warm or blue tint.</li>
<li><b>Ink</b> (<code>--accent</code>) marks the primary button, focus ring, active nav bar, selected tab, avatar and the "cost" chart series. In dark it flips to paper, so primary buttons are white with black labels.</li>
<li><code>--accent-soft</code> = <code>--surface-2</code>: active nav, selected segment and info banners are grey, never tinted.</li>
<li>Status colours stay for status and money signs only: ok green (paid, profit), warn amber (partial, ≥ 80 % budget), danger red (overdue, loss, over budget).</li></ul></div>
<div class="card"><h3>How the brand shows up</h3><ul>
<li><b>Logo</b> (square-M over the SQUAREM wordmark): Login 160 px, sidebar 88 px with a small spaced "CONSOLE" label. The black file shows in light, the white file in dark.</li>
<li><b>Mark</b> (square-M only): collapsed sidebar, phone top bar next to a spaced SQUAREM wordmark, favicon 32 px and apple-touch-icon 180 px.</li>
<li><b>Tracking</b> echoes the wide wordmark: page titles +0.02 em, sidebar group labels and KPI labels uppercase +0.10…0.14 em. Body text stays the system stack at normal tracking.</li>
<li>Page title is <code>SQUAREM Console</code>. Calm, commercial, no decoration: flat cards, hairlines, one shadow level.</li></ul></div>
<div class="card"><h3>Money and finance</h3><ul>
<li>Amounts are paise in the API and always render as <b>Indian rupees</b>: <code>₹12,00,000.00</code>, tabular numerals, right aligned. Loss is <span class="money neg">−₹88,900.00</span> with a true minus.</li>
<li>Chart: cost = ink, invoiced = grey (<code>--chart-2</code>). Axis in lakhs; bar titles give exact amounts.</li>
<li>Admin-only content carries a small "Admin only" tag so screenshots of manager views can be checked against it.</li>
<li>Contrast is computed by the build script: lowest text pair <b>{low_t:.2f}:1</b>, lowest UI pair <b>{low_u:.2f}:1</b>; every pair passes AA in both themes (<a href="#contrast">table</a>).</li></ul></div></div></section>'''
TYPE_SP = '\n'.join(OLD[330:334])  # tok-grid with type/spacing/radii/shadows
TOKENS = (f'<section class="doc-sec" id="tokens"><h2>Tokens</h2><p class="lead">Same names as plan 03 (<code>web/src/styles/tokens.css</code>); only colour values change, plus <code>--chart-2</code> for the second chart series. Shadows use pure black alpha.</p>'
          f'<div class="tok-block"><h3>Colour roles</h3><p class="muted">Each column forces its theme with <code>data-theme</code>.</p><div class="themes">{swatches(LIGHT, "light")}{swatches(DARK, "dark")}</div></div>'
          f'{TYPE_SP}<div class="tok-block"><h3 id="contrast">Contrast (WCAG 2.1, computed by script)</h3>{contrast_tbl}'
          '<p class="muted small mt">Danger button label is white in light and <code>--bg</code> in dark. "UI" rows are non-text (WCAG 1.4.11, 3:1).</p></div></section>')

# ================================================================ ICONS + ASSEMBLY
l311 = OLD[310]
defs = l311[l311.find('<svg width="0"'):l311.find('</defs></svg>')]
NEW_ICONS = ('<symbol id="i-finance" viewBox="0 0 24 24"><path d="M7 5h10M7 9h10M7 5h3a4 4 0 0 1 0 8H7l7 6" fill="none"/></symbol>'
             '<symbol id="i-receipt" viewBox="0 0 24 24"><path d="M6 3.5h12v17l-2-1.3-2 1.3-2-1.3-2 1.3-2-1.3-2 1.3z" fill="none"/><path d="M9 8h6M9 11.5h6M9 15h4" fill="none"/></symbol>'
             '<symbol id="i-invoice" viewBox="0 0 24 24"><path d="M6.5 3.5h11v17h-11z" fill="none"/><path d="M9 7.5h6M9 11h6M9 16.5h2.5M13.5 16.5H15" fill="none"/></symbol>'
             '<symbol id="i-rate" viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5" fill="none"/><path d="M9 8h6M9 10.5h6M9 8h1.5a2.5 2.5 0 0 1 0 5H9l4.5 3.5" fill="none"/></symbol>'
             '<symbol id="i-upload" viewBox="0 0 24 24"><path d="M12 15V4M7.5 8.5L12 4l4.5 4.5M5 19.5h14" fill="none"/></symbol>'
             '<symbol id="i-edit" viewBox="0 0 24 24"><path d="M4.5 19.5l1-4 10-10 3 3-10 10zM13.5 7.5l3 3" fill="none"/></symbol>'
             '<symbol id="i-lock" viewBox="0 0 24 24"><rect x="5" y="10.5" width="14" height="10" rx="1.5" fill="none"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5" fill="none"/></symbol>')
defs += NEW_ICONS + '</defs></svg>'
EXTRA_CSS = '''
.login-brand{flex-direction:column;align-items:center;text-align:center;gap:var(--sp-2)} .login-brand p{letter-spacing:.14em;text-transform:uppercase;font-size:var(--fs-xs)}
.pill-info.pill-break{box-shadow:none}
.t.compact td,.t.compact th,.compact-wrap .t td,.compact-wrap .t th{padding-left:10px;padding-right:10px}
.compact-wrap .t td{height:auto;padding-top:9px;padding-bottom:9px;line-height:1.35}
.t tfoot td{font-weight:650;background:var(--surface-2);border-top:1px solid var(--border-soft);border-bottom:0}
.rate-add{grid-template-columns:1fr 1fr auto}
.mob .rate-add{grid-template-columns:1fr 1fr}
.mob .overlay.sheet .form-grid{grid-template-columns:1fr 1fr}
.mob .overlay.sheet .modal-foot .btn{flex:1}
.mob .ph-actions .btn{flex:1}
.mob .two-col,.mob .split{grid-template-columns:1fr}
.mob .crumbs{margin-bottom:0}
.sb.drawer .logo.full{display:inline-block}
.rate-layout>*,.two-col>*,.split>*{min-width:0}
.mob .banner{flex-wrap:wrap} .mob .banner>div{flex:1 1 220px} .mob .banner .btn{margin-left:30px}
'''
CSS = (':root{' + tokset(LIGHT, False) + ';\n' + '\n'.join(OLD[2:7])[0:] + '\n'
       + '@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){' + tokset(DARK, True) + '}}\n'
       + ':root[data-theme="dark"],[data-theme="dark"]{' + tokset(DARK, True) + '}\n'
       + '[data-theme="light"]{' + tokset(LIGHT, False) + '}\n'
       + css_old + LOGO_CSS + FIN_CSS + EXTRA_CSS)
JS = '\n'.join(OLD[338:353]).replace('consultagent-reference-theme', 'squarem-reference-theme')
HEADER = (f'<header class="doc-top"><div class="doc-top-in"><span class="doc-title">{logo_mark()}SQUAREM console <small>design reference · plan 04</small></span>'
          '<nav class="doc-nav" aria-label="Sections"><a href="#notes">Notes</a><a href="#tokens">Tokens</a><a href="#components">Components</a><a href="#s-login">Login</a><a href="#s-live">Live</a>'
          '<a href="#s-overview">Overview</a><a href="#s-expenses">Expenses</a><a href="#s-invoices">Invoices</a><a href="#s-rates">Cost rates</a><a href="#s-fintab">Finance tab</a></nav>'
          f'<div class="seg" id="theme-toggle" role="group" aria-label="Theme"><button type="button" data-v="system" aria-pressed="true">{ic("system")}System</button>'
          f'<button type="button" data-v="light" aria-pressed="false">{ic("sun")}Light</button><button type="button" data-v="dark" aria-pressed="false">{ic("moon")}Dark</button></div></div></header>')
SCREENS = ('<section class="doc-sec" id="screens"><h2>Screens</h2><p class="lead">Desktop frames are 1280 px and phone frames 390 px, scaled to fit. Data follows <code>seed_demo</code> (M10): P-001 Demo Villa (budget ₹12,00,000.00), P-002 Office Tower, workers EMP001/EMP002, invoices SQ-2026-0001…0004, plus a few extra rows (P-003, P-004, Lena Fischer, SQ-2026-0005 void and -0006 sent) so every state appears. Today is 18 Oct 2026.</p>'
           + S_LOGIN + S_LIVE + S_OVERVIEW + S_EXPENSES + S_INVOICES + S_RATES + S_FINTAB + '</section>')
PAGE = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>SQUAREM Console Reference</title>'
        '<meta name="description" content="SQUAREM console design reference: monochrome brand re-skin and project finance screens in light and dark.">'
        f'<link rel="icon" href="{b64("mark-black.webp")}"><style>\n{CSS}</style></head><body>{defs}{HEADER}<div class="doc">{NOTES}{TOKENS}{comp}{SCREENS}</div><script>\n{JS}\n</script></body></html>')
assert 'http://' not in PAGE and 'https://' not in PAGE, 'external ref'
open(DES + 'reference.html', 'w').write(PAGE)
print('bytes', len(PAGE.encode()))
for n, u, l, d_, t in CONTRAST: print(f'{n:28s} {l:5.2f} {d_:5.2f}')
