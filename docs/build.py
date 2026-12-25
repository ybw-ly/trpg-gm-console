"""从本项目手册使用的 Markdown 子集生成离线页面。运行 python docs/build.py。"""
import re
from html import escape
from pathlib import Path

DOCS = Path(__file__).resolve().parent
CSS = """
*{box-sizing:border-box}
html{background:#f6f3eb;color:#203631;font:17px/1.8 system-ui,"Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
body{display:grid;grid-template-columns:260px minmax(0,1fr);gap:4vw;margin:0 auto;max-width:1210px;padding:0 3vw}
nav{align-self:start;position:sticky;top:0;max-height:100vh;overflow:auto;background:#173c36;color:#ffefcb;padding:22px 19px;font-size:15px}
nav a{display:block;color:#daebe4;text-decoration:none;padding:4px}
nav a:hover,nav a:focus{background:#316055;color:white}
nav .book{color:#f3c477;font-weight:bold;margin-top:1em;font-size:17px}
main{padding-bottom:15vh}article{margin:2.4em 0}
h1,h2,h3{line-height:1.45;scroll-margin-top:1em;color:#134940}
h1{font-size:2em;border-bottom:4px double #ab8242;padding-bottom:.4em}
h2{margin-top:1.8em;font-size:1.37em;border-left:5px solid #b88b43;padding-left:.55em}
h3{font-size:1.1em}strong{color:#87441c}
table{width:100%;border-collapse:collapse;font-size:.94em;margin:1em 0}
th,td{border:1px solid #c0cfc4;text-align:left;vertical-align:top;padding:.55em .8em}
th{color:#fff;background:#285349}tr:nth-child(odd){background:#fffdf8}
ol,ul{padding-left:1.65em}li{margin-bottom:.55em}li::marker{color:#875519;font-weight:bold}
a{color:#185348}.back{font-size:.85em}
@media(max-width:850px){body{display:block;padding:0 4vw}nav{position:static;max-height:none}nav a:not(.book){display:inline-block;font-size:14px;padding:5px}h1{font-size:1.65em}td,th{padding:.36em}table{font-size:15px}}
@media(max-width:560px){table,tbody,tr,td{display:block}thead{display:none}tr{margin:.7em 0;border:1px solid #c0cfc4}td{border:none}td:before{content:attr(data-key);display:block;font-weight:bold;color:#80511c}}
@media print{body{display:block;padding:0}nav,.back{display:none}html{font-size:10.5pt;background:white}article+article{break-before:page}h1,h2,h3{break-after:avoid}tr,li{break-inside:avoid}th{color:black;background:white}main{padding:0}}
"""


def inline(s):
    return re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', escape(s))


def render(name, nav):
    lines = (DOCS.parent / (name+'.md')).read_text(encoding='utf-8').splitlines()
    out = ['<article>']
    mode = ''

    def close():
        if mode:
            out.append('</tbody></table>' if mode == 'table' else f'</{mode}>')

    for line in lines:
        tag = ('table' if line.startswith('|') else 'ul' if line.startswith('- ')
               else 'ol' if re.match(r'^\d+\. ', line) else '')
        first = tag != mode
        if first:
            close()
            mode = tag
            if mode:
                out.append(f'<{mode}>')
        if not line:
            continue
        if tag == 'table':
            fields = [f.strip() for f in line.strip('|').split('|')]
            if first:
                keys = fields
                out.append('<thead><tr>'+''.join(f'<th>{escape(k)}</th>' for k in keys)+'</tr></thead><tbody>')
            elif set(fields) != {'---'}:
                assert len(fields) == len(keys)
                out.append('<tr>'+''.join(f'<td data-key="{escape(k)}">{inline(v)}</td>'
                                          for k, v in zip(keys, fields))+'</tr>')
        elif tag:
            out.append('<li>'+inline(line.split(' ', 1)[1])+'</li>')
        elif line.startswith('#'):
            marks, label = line.split(' ', 1)
            level = len(marks)
            anchor = f's{len(nav)}'
            if level <= 2:
                cls = 'book' if level == 1 else 'section'
                nav.append(f'<a class="{cls}" href="#{anchor}">{escape(label)}</a>')
                ident = f' id="{anchor}"'
            else:
                ident = ''
            out.append(f'<h{level}{ident}>{escape(label)}</h{level}>')
        else:
            out.append('<p>'+inline(line)+'</p>')
    close()
    out.append('<a class="back" href="#top">↑ 回目录</a></article>')
    return '\n'.join(out)


def build(title, books):
    nav = []
    body = '\n'.join(render(b, nav) for b in books)
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{CSS}</style></head>
<body id="top"><nav aria-label="目录">幻梦境　/　v0.31.0
{''.join(nav)}</nav><main>{body}</main></body></html>
"""
    (DOCS / (title+'.html')).write_text(html, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    build('幻梦境手册', ['使用手册', '备团指南'])
    build('玩家速查', ['玩家速查'])
