"""P2 团务台回归：老库降级文案、条件链展示、备团/开团模式、快捷键、新事件来源。

运行：C:\\py\\python.exe tests\\p2_console.py
使用 --rehearse 隔离演示库和临时目录，不触碰 campaigns/ 正式团。
"""
from pathlib import Path
import sqlite3, json, shutil, subprocess, tempfile, re, time, sys

sys.stdout.reconfigure(encoding='utf-8')
root = Path(__file__).resolve().parents[1]


def data_checks():
    # 1) 事件来源：41 个预置团都能生成模组事件
    sys.path.insert(0, str(root / 'packaging'))
    import seed_codex_units as seed
    counts = {}
    for sp in seed.unit_specs():
        ev = seed.build_events(sp['mod_dir'])
        counts[sp['name']] = len(ev)
        assert ev, '无事件: ' + sp['name']
        for it in ev:
            assert it['kind'] in ('natural', 'trigger') and it['id'].startswith('EV-'), it
            assert it.get('src'), '缺少事件来源: ' + sp['name']
    assert counts['02 宇普西龙14号疑云'] == 13, counts['02 宇普西龙14号疑云']
    assert counts['07C 死寂行星 · 卫星与殖民地'] >= 7, counts['07C 死寂行星 · 卫星与殖民地']
    assert counts['10 神怒'] >= 4, counts['10 神怒']
    assert counts['龙金之劫 · 火球 · 北区哨所'] >= 4, counts['龙金之劫 · 火球 · 北区哨所']
    print('PASS data: 41 units have events; 02=13, 07C=%d, 10=%d, DND哨所=%d' % (
        counts['07C 死寂行星 · 卫星与殖民地'], counts['10 神怒'], counts['龙金之劫 · 火球 · 北区哨所']), flush=True)

    # 缩略图生成：大图→WebP 缩小，小图跳过
    try:
        from PIL import Image
        import io, os as _os
        im = Image.frombytes('RGB', (500, 500), _os.urandom(500 * 500 * 3))
        bio = io.BytesIO(); im.save(bio, 'PNG')
        big = bio.getvalue()
        small_im = Image.new('RGB', (32, 32), (10, 20, 30))
        sb = io.BytesIO(); small_im.save(sb, 'PNG')
        conn = sqlite3.connect(':memory:')
        conn.execute('CREATE TABLE assets(id TEXT PRIMARY KEY,mime TEXT,body BLOB)')
        conn.execute('INSERT INTO assets VALUES(?,?,?)', ('BIG', 'image/png', big))
        conn.execute('INSERT INTO assets VALUES(?,?,?)', ('SMALL', 'image/png', sb.getvalue()))
        n = seed.build_thumbs(conn)
        t = conn.execute('SELECT body FROM thumbs WHERE id=?', ('BIG',)).fetchone()
        assert n == 1 and t and t[0][:4] == b'RIFF' and len(t[0]) < len(big), (n, len(t[0]) if t else 0, len(big))
        assert not conn.execute('SELECT 1 FROM thumbs WHERE id=?', ('SMALL',)).fetchone()
        print('PASS data: build_thumbs big->webp %d -> %d bytes, small skipped' % (len(big), len(t[0])), flush=True)
    except ImportError:
        print('SKIP thumbs unit (no Pillow)', flush=True)


data_checks()

temp = Path(tempfile.mkdtemp(prefix='p2-', dir='<DRIVE>/Cache/Temp'))
patterns = ['server.mjs', 'index.html', 'entry.html', 'rules.mjs', 'qq.mjs', 'example.json', 'coc-01/coc.js',
            'play/rulebooks.mjs', 'play/module-doc.mjs', 'play/engine.mjs', 'play/continuity.mjs', 'play/atlas.mjs', 'play/clock.mjs',
            'play/inventory.mjs', 'play/library.mjs', 'play/schedules.mjs', 'play/director23.html',
            'play/abbey.map.json', 'play/keeper.png', 'play/DM.png', 'play/PL.png',
            'design-01/crypt.png']
for rel in patterns:
    src = root / rel
    if src.exists():
        dst = temp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
(temp / 'work' / 'bell').mkdir(parents=True, exist_ok=True)
proc = subprocess.Popen(['node', 'server.mjs', '--rehearse'], cwd=temp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
line = proc.stdout.readline()
print('server:', line.decode('utf-8', 'replace').strip(), flush=True)
m = re.search(rb'127\.0\.0\.1:(\d+)/', line)
if not m:
    print(proc.stdout.read().decode('utf-8', 'replace'))
    raise SystemExit(1)
port = int(m[1])
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel='chrome', headless=True)
        errors = []
        ctx = br.new_context(viewport={'width': 1400, 'height': 900})
        dm = ctx.new_page()
        dm.set_default_timeout(12000)
        dm.on('pageerror', lambda e: errors.append(e.message[:200]))
        dm.on('dialog', lambda d: d.accept())
        dm.goto((temp / 'work' / 'bell' / 'DM.html').as_uri(), wait_until='commit')
        dm.wait_for_function("()=>typeof desk==='object'&&desk&&desk.scene&&!document.getElementById('app').hidden&&document.getElementById('status').textContent.includes('已连接')")
        dm.wait_for_function("()=>el('bg').naturalWidth>0&&!el('plane').inert&&el('loading23').hidden")
        pl_ctx = br.new_context(viewport={'width': 1280, 'height': 900})
        pl = pl_ctx.new_page()
        pl.set_default_timeout(12000)
        pl.on('pageerror', lambda e: errors.append('PL: ' + e.message[:200]))
        pl.goto((temp / 'work' / 'bell' / 'PL.html').as_uri(), wait_until='commit')
        pl.wait_for_function("()=>typeof desk==='object'&&desk&&desk.scene&&!document.getElementById('app').hidden&&document.getElementById('status').textContent.includes('已连接')")
        pl.wait_for_function("()=>el('bg').naturalWidth>0&&!el('plane').inert&&el('loading23').hidden", timeout=15000)

        # ---------- 0. IndexedDB 持久缓存：清内存后不重新请求 /asset ----------
        dm.wait_for_function("()=>idbGet('crypt').then(b=>!!b)", timeout=8000)
        asset_reqs = []
        dm.on('request', lambda r: asset_reqs.append(r.url) if r.method == 'POST' and r.url.endswith('/asset') else None)
        hit = dm.evaluate("()=>{cache.delete('crypt');return asset('crypt').then(u=>u.startsWith('blob:'))}")
        assert hit is True
        dm.wait_for_timeout(300)
        assert not asset_reqs, asset_reqs
        print('PASS asset IndexedDB cache hit without network', flush=True)

        # ---------- 0b. 左栏素材网格改用缩略图接口 ----------
        asset_payloads = []
        dm.on('request', lambda r: asset_payloads.append(r.post_data or '') if r.method == 'POST' and r.url.endswith('/asset') else None)
        dm.evaluate("()=>navGo('assets')")
        dm.wait_for_function("()=>document.querySelectorAll('#navAssetGrid .navAssetThumb img').length>0", timeout=10000)
        assert any('"thumb":true' in p for p in asset_payloads), asset_payloads[:3]
        print('PASS nav assets load thumbnails via thumb:true', flush=True)
        # 素材网格超过 120 个时给出计数提示
        trunc = dm.evaluate("""()=>{const bak=navLib;navLib={items:Array.from({length:130},(_,i)=>({id:'t'+i,name:'测试素材'+i,mime:'text/plain',kind:'线索',tags:'',archived:false})),kinds:['线索']};navLibKind='全部';el('navAssetSearch').value='';renderNavAssets();const t=el('navAssetGrid').innerText;const g=el('navAssetGrid');const obsZero=assetObs.length;g.scrollTop=300;const before=g.scrollTop;renderNavAssets();const after=g.scrollTop;navLib=bak;renderNavAssets();return [t,before,after,obsZero]}""")
        assert '显示前 120 / 共 130 个' in trunc[0], trunc[0][-80:]
        assert trunc[1] > 0 and trunc[2] == trunc[1] and trunc[3] == 0, trunc[1:]
        print('PASS nav assets truncation hint + scroll kept + observers cleaned', flush=True)
        dm.evaluate("()=>navGo('scenes')")
        # 团素材库弹窗网格也用缩略图
        asset_payloads.clear()
        dm.evaluate("()=>{thumbCache.clear();openLibrary()}")
        dm.wait_for_function("()=>document.querySelectorAll('#tiles .thumb img').length>0", timeout=10000)
        assert any('"thumb":true' in p for p in asset_payloads), asset_payloads[:3]
        dm.evaluate("()=>el('library').close()")
        print('PASS library modal tiles use thumbnails', flush=True)
        # 素材工坊：导入素材后可直接拼素材并保存为新素材
        dm.evaluate("()=>openWorkshop()")
        dm.wait_for_function("()=>el('workshop').open&&document.querySelectorAll('#wsAssets .wsAsset').length>=2", timeout=10000)
        dm.locator('#wsAssets .wsAsset').nth(0).click()
        dm.locator('#wsAssets .wsAsset').nth(1).click()
        dm.wait_for_function("()=>wsLayers.length===2&&wsLayers.every(L=>wsImgs.get(L.assetId)?.im)", timeout=10000)
        dm.evaluate("()=>wsAdjust('w',0.5)")
        assert abs(dm.evaluate("()=>wsLayers[1].w") - 0.5) < 1e-6
        bx = dm.locator('#wsCanvas').bounding_box()
        cx, cy = bx['x'] + bx['width']/2, bx['y'] + bx['height']/2
        dm.mouse.move(cx, cy); dm.mouse.down(); dm.mouse.move(cx+36, cy+18); dm.mouse.up()
        moved = dm.evaluate("()=>[wsLayers[1].x,wsLayers[1].y]")
        assert moved[0] > 0.5 and moved[1] > 0.5, moved
        dm.fill('#wsSaveName', '工坊拼图测试')
        dm.click('#workshop button:has-text("保存组合与新素材")')
        dm.wait_for_function("()=>{const t=document.getElementById('wsSaveMsg').textContent;return t.includes('已保存组合并加入素材库')||t.includes('已有相同图片')}", timeout=10000)
        ws_lib = dm.evaluate("()=>api('library')")
        assert any(x['name'] == '工坊拼图测试.png' for x in ws_lib['items']), [x['name'] for x in ws_lib['items'][:5]]
        comps = dm.evaluate("()=>api('compositions',{op:'list'})")
        assert len(comps['items']) == 1 and len(comps['items'][0]['layers']) == 2 and comps['items'][0].get('renderedAssetId'), comps
        assert dm.evaluate("async()=>{const r=await api('compositions',{op:'list'});return wsCompId===r.items[0].id}") is True
        assert '引用' in dm.inner_text('#wsAssets'), dm.inner_text('#wsAssets')
        dm.evaluate("()=>wsNewComp()")
        dm.wait_for_function("()=>wsLayers.length===0&&wsCompId===null")
        dm.locator('#wsCompList .wsLayer').first.click()
        dm.wait_for_function("()=>wsLayers.length===2&&wsCompId!==null", timeout=8000)
        dm.evaluate("()=>el('workshop').close()")
        print('PASS asset workshop: composition layers/drag/resize/save + reload editable composition', flush=True)

        # ---------- 1. 老库降级文案：没有 events-list / 条件链 ----------
        assert dm.evaluate("()=>!desk.moduleEvents"), dm.evaluate("()=>desk.moduleEvents")
        dm.evaluate("()=>navGo('events')")
        txt = dm.inner_text('#navEventList')
        assert '暂无模组事件列表' in txt and '旧团' in txt, txt
        dm.evaluate("()=>ctxGo('mon')")
        txt = dm.inner_text('#ctxMonEvents')
        assert '暂无模组事件列表' in txt and '旧团' in txt, txt
        dm.evaluate("()=>renderModEvents18(desk)")
        txt = dm.inner_text('#modEvents18')
        assert '暂无模组事件列表' in txt, txt
        print('PASS degraded events copy in nav/ctx/monitor:', txt[:40], flush=True)

        # 接口层：/moduleEvent 已注册且会校验事件存在
        msg = dm.evaluate("()=>api('moduleEvent',{id:'NOPE',op:'toggle'}).then(()=>'OK').catch(e=>e.message)")
        assert '没有此模组事件' in msg, msg
        print('PASS /moduleEvent route validation:', msg, flush=True)

        # ---------- 2. 变量条件链与未标注降级 ----------
        dm.evaluate("()=>ctxGo('scene')")
        dm.evaluate("""async ()=>{
          const v=await api('desk')
          const scene={...v.scene,title:'02-0001 条件测试',text:'旁白',note:'',objects:[
            {id:'keeper',name:'蓝带',x:50,y:50,h:30,on:true,when:'玩家触碰蓝带',hideWhen:'离场或换镜头',keep:'按机位保存',layer:'底图',reach:'放映后全团'},
            {id:'keeper',name:'旧物件',x:30,y:40,h:20,on:true}
          ]}
          await api('broadcast',{scene,at:v.at,rev:v.rev,audience:''})
        }""")
        dm.wait_for_function("()=>draft.title==='02-0001 条件测试'&&document.querySelectorAll('#objs .row').length===2", timeout=12000)
        assert dm.inner_text('#sceneLabel') == '条件测试', dm.inner_text('#sceneLabel')
        rows = dm.evaluate("()=>[...document.querySelectorAll('#objs .row')].map(r=>r.innerText)")
        assert any('触发：玩家触碰蓝带' in r for r in rows), rows
        assert any('未标注' in r and '旧团' in r for r in rows), rows
        dm.locator('#objs .row').filter(has_text='蓝带').locator('button').first.click()
        cond = dm.inner_text('#objCond')
        assert '触发：玩家触碰蓝带' in cond and '显示：放映后全团' in cond and '撤下：离场或换镜头' in cond and '保持：按机位保存' in cond and '层次：底图' in cond, cond
        dm.locator('#objs .row').filter(has_text='旧物件').locator('button').first.click()
        cond2 = dm.inner_text('#objCond')
        assert '未标注发现条件' in cond2, cond2
        # 在 UI 里为老变量补写发现条件链
        dm.evaluate("()=>el('condEdit').open=true")
        dm.fill('#condWhen', '玩家打开抽屉')
        dm.fill('#condReach', '放映后全团')
        dm.fill('#condHideWhen', '离场或换镜头')
        dm.click('#condApply')
        patched = dm.evaluate("()=>draft.objects[1]")
        assert patched.get('when') == '玩家打开抽屉' and patched.get('reach') == '放映后全团' and patched.get('hideWhen') == '离场或换镜头', patched
        rows2 = dm.evaluate("()=>[...document.querySelectorAll('#objs .row')].map(r=>r.innerText)")
        assert any('触发：玩家打开抽屉' in r for r in rows2), rows2
        assert '触发：玩家打开抽屉' in dm.inner_text('#objCond'), dm.inner_text('#objCond')
        r_cond = dm.evaluate("()=>desk.rev")
        dm.click('#prepare')
        dm.wait_for_function("(r)=>desk.rev>r&&desk.scenes[0].objects[1].when==='玩家打开抽屉'&&!dirty", arg=r_cond, timeout=12000)
        # 变量层全显 / 全隐
        dm.locator('#ctxScene button', has_text='全隐').click()
        assert dm.evaluate("()=>draft.objects.every(o=>!o.on)") is True
        dm.locator('#ctxScene button', has_text='全显').click()
        assert dm.evaluate("()=>draft.objects.every(o=>o.on)") is True
        r_cond2 = dm.evaluate("()=>desk.rev")
        dm.click('#prepare')
        dm.wait_for_function("(r)=>desk.rev>r&&!dirty", arg=r_cond2, timeout=12000)
        print('PASS show all / hide all variables', flush=True)
        # 选中变量可改名（只改草稿，需保存/放映生效）
        dm.locator('#objs .row').filter(has_text='蓝带').locator('button').first.click()
        assert dm.evaluate("()=>!el('objName').hidden&&el('objName').value==='蓝带'")
        dm.fill('#objName', '蓝丝带')
        rn = dm.evaluate("()=>[draft.objects[0].name,dirty,[...document.querySelectorAll('#objs .row button')][0].textContent]")
        assert rn == ['蓝丝带', True, '蓝丝带'], rn
        dm.evaluate("()=>{revertScene();selected=0;list()}")
        assert dm.evaluate("()=>draft.objects[0].name==='蓝带'&&!dirty")
        print('PASS variable rename in draft (reverted without save)', flush=True)
        print('PASS condition chain + degrade chip + UI edit:', cond[:36], '|', cond2[:30], flush=True)

        # ---------- 3. 模组事件增 / 改 / 立即触发 / 删（真实接口） ----------
        add = dm.evaluate("""async ()=>{
          const a=await api('moduleEvent',{op:'add',kind:'natural',title:'遭遇检查',when:'每10分钟',text:'掷 1D10'})
          const b=await api('moduleEvent',{op:'add',kind:'trigger',title:'触碰蓝带',when:'查看终端后',text:'播放插曲'})
          desk.moduleEvents=b;renderNav();renderModEvents18(desk);ctxGo('mon');return b
        }""")
        assert [x['id'] for x in add['items']] == ['EV-1', 'EV-2'], add
        nev = dm.inner_text('#navEventList')
        assert '自然发生' in nev and '触发' in nev and '遭遇检查' in nev and '触碰蓝带' in nev and '触发' in nev, nev
        mev = dm.text_content('#modEvents18')
        assert '遭遇检查' in mev and '○ 待触发' in mev and '立即触发' in mev and '＋ 添加事件' in mev, mev
        cmv = dm.inner_text('#ctxMonEvents')
        assert '待办' in cmv and '遭遇检查' in cmv, cmv
        # 未完成优先排序（同类别内）
        dm.evaluate("()=>api('moduleEvent',{op:'add',kind:'natural',title:'另一自然',when:'第2日',text:''}).then(r=>{desk.moduleEvents=r;renderNav();renderModEvents18(desk)})")
        dm.evaluate("()=>api('moduleEvent',{id:'EV-1',op:'done'}).then(r=>{desk.moduleEvents=r;renderNav();renderModEvents18(desk)})")
        order = dm.inner_text('#navEventList')
        assert order.index('另一自然') < order.index('遭遇检查'), order
        dm.evaluate("()=>api('moduleEvent',{id:'EV-1',op:'undone'}).then(r=>{desk.moduleEvents=r;renderNav();renderModEvents18(desk)})")
        print('PASS undone events sort before done', flush=True)
        # toggle 完成态
        t = dm.evaluate("()=>api('moduleEvent',{id:'EV-2',op:'toggle'})")
        assert t['items'][1]['done'] is True, t
        # 编辑（面板 ✎ → 保存修改）
        dm.evaluate("""()=>{
          ;[...document.querySelectorAll('#modEvents18 button')].find(b=>b.title==='编辑这条模组事件').click()
          el('meAddTitle').value='遭遇检查（改）'
          el('meAddWhen').value='每10分钟'
          el('meAddText').value='掷 1D10，≥7 遭遇'
          el('meAddBtn').click()
        }""")
        dm.wait_for_function("()=>desk.moduleEvents?.items?.[0]?.title==='遭遇检查（改）'&&el('meAddBtn')?.textContent==='＋ 添加事件'&&!el('meAddBtn').dataset.edit", timeout=12000)
        assert dm.evaluate("()=>desk.moduleEvents.items[0].text") == '掷 1D10，≥7 遭遇'
        assert dm.evaluate("()=>[el('meAddTitle').value,el('meAddWhen').value,el('meAddText').value]") == ['','',''], 'edit form not reset after save'
        print('PASS event edit + form reset:', dm.evaluate("()=>desk.moduleEvents.items[0].title"), flush=True)
        # 事件来源标签显示（有 src 时）
        srcview = dm.evaluate("()=>{const it=desk.moduleEvents.items[0];const bak=it.src;it.src='事件索引';renderNav();renderModEvents18(desk);const a=document.getElementById('navEventList').innerText;const b=document.getElementById('modEvents18').innerText;el('navEventSearch').value='事件索引';renderNav();const f=document.getElementById('navEventList').innerText;el('navEventSearch').value='';it.src=bak;renderNav();renderModEvents18(desk);return [a,b,f]}")
        assert '来源：事件索引' in srcview[0] and '来源：事件索引' in srcview[1], [x[:120] for x in srcview]
        assert '遭遇检查' in srcview[2] and '触碰蓝带' not in srcview[2], srcview[2]
        print('PASS event source label displayed + nav search matches source', flush=True)
        # 监控室事件搜索（重绘后保留关键词与焦点）
        dm.evaluate("()=>open18()")
        dm.wait_for_function("()=>el('room18').open&&document.getElementById('modEvents18')?.textContent.includes('模组事件列表')", timeout=10000)
        srch = dm.evaluate("""()=>{
          const s=el('meEvSearch');s.focus();s.value='蓝带';s.dispatchEvent(new Event('input',{bubbles:true}))
          const same=s===el('meEvSearch')
          const a=el('modEvents18').innerText
          renderModEvents18(desk)
          const b=[el('meEvSearch').value,document.activeElement.id,el('modEvents18').innerText]
          const s2=el('meEvSearch');s2.value='';s2.dispatchEvent(new Event('input',{bubbles:true}))
          const c=el('modEvents18').innerText
          el('room18').close()
          return [a,b,c,same]
        }""")
        assert '触碰蓝带' in srch[0] and '另一自然' not in srch[0], srch[0]
        assert srch[1][0] == '蓝带' and srch[1][1] == 'meEvSearch' and '另一自然' not in srch[1][2], srch[1]
        assert '另一自然' in srch[2] and '触碰蓝带' in srch[2], srch[2]
        assert srch[3] is True, 'search input recreated on input'
        print('PASS monitor event search survives re-render + focus', flush=True)
        # 重开监控室清空上次未提交的事件表单/编辑态/搜索词
        reopen = dm.evaluate("""()=>{el('meAddTitle').value='残留标题';el('meAddWhen').value='残留条件';el('meAddText').value='残留正文';el('meAddKind').value='natural';el('meAddBtn').dataset.edit='EV-1';el('meAddBtn').textContent='保存修改';meEvQuery='残留';open18();return 1}""")
        dm.wait_for_function("()=>el('room18').open&&el('meAddTitle')&&el('meAddTitle').value===''&&el('meAddBtn').textContent==='＋ 添加事件'", timeout=10000)
        assert dm.evaluate("()=>[el('meAddWhen').value,el('meAddText').value,el('meAddKind').value,el('meAddBtn').dataset.edit||'',el('meEvSearch')?.value||'']") == ['','','trigger','',''], 'reopen form not reset'
        dm.evaluate("()=>el('room18').close()")
        print('PASS reopen monitor resets stale event form/edit/search', flush=True)
        # 右栏监控模组事件滚动保持
        scr2 = dm.evaluate("""()=>{const bak=desk.moduleEvents;desk.moduleEvents={items:Array.from({length:40},(_,i)=>({id:'EV-T'+i,kind:'natural',title:'测试事件'+i,when:'',text:'',done:false}))};ctxGo('mon');const b=el('ctxMonEvents');b.scrollTop=80;const before=b.scrollTop;renderCtxMon();const after=b.scrollTop;desk.moduleEvents=bak;ctxGo('mon');return [before,after]}""")
        assert scr2[0] > 0 and scr2[1] == scr2[0], scr2
        print('PASS ctx monitor events scroll preserved across re-render', flush=True)
        # 左栏事件搜索
        dm.fill('#navEventSearch', '蓝带')
        assert '触碰蓝带' in dm.inner_text('#navEventList') and '遭遇检查' not in dm.inner_text('#navEventList')
        dm.fill('#navEventSearch', '不存在事件xyz')
        assert '无匹配事件' in dm.inner_text('#navEventList')
        dm.fill('#navEventSearch', '')
        print('PASS nav event search filter', flush=True)
        # 立即触发：写入实录并标完成
        dm.evaluate("()=>api('moduleEvent',{id:'EV-1',op:'fire'}).then(r=>{desk.moduleEvents=r;renderNav();renderModEvents18(desk);return sync()})")
        fired = dm.evaluate("()=>desk.moduleEvents.items.find(x=>x.id==='EV-1').done")
        assert fired is True
        evtext = dm.inner_text('#feed')
        assert '遭遇检查（改）' in evtext and '掷 1D10，≥7 遭遇' in evtext, evtext[:200]
        # 玩家端也收到事件记录与提示条
        pl.wait_for_function("()=>document.getElementById('notice').textContent.includes('遭遇检查（改）')", timeout=8000)
        assert '掷 1D10，≥7 遭遇' in pl.inner_text('#feed')
        assert dm.evaluate("()=>[...document.querySelectorAll('#navEventList .navEv')].find(d=>d.textContent.includes('遭遇检查'))?.innerText.includes('再次触发')") is True
        print('PASS fired event reaches player feed + notice toast + re-fire label', flush=True)
        mev = dm.text_content('#modEvents18')
        assert mev.count('✓ 已完成') == 2, mev
        # 右栏记录筛选与搜索
        dm.evaluate("()=>ctxGo('log')")
        assert '遭遇检查（改）' in dm.inner_text('#ctxLogList')
        dm.click('#ctxLogFilter button[data-log="发言"]')
        assert '没有符合筛选的记录' in dm.inner_text('#ctxLogList')
        dm.click('#ctxLogFilter button[data-log="事件"]')
        assert '遭遇检查（改）' in dm.inner_text('#ctxLogList')
        dm.fill('#ctxLogSearch', '不存在的词')
        assert '没有符合筛选的记录' in dm.inner_text('#ctxLogList')
        dm.fill('#ctxLogSearch', '')
        assert '遭遇检查（改）' in dm.inner_text('#ctxLogList')
        dm.click('#ctxLogFilter button[data-log="all"]')
        print('PASS ctx log filter/search', flush=True)
        # 记录列表重绘保留滚动位置；无新记录时同步不重绘
        scr = dm.evaluate("""()=>{const bak=desk.events;desk.events=Array.from({length:60},(_,i)=>({time:'12:'+String(i).padStart(2,'0'),kind:'发言',name:'测试',text:'记录'+i}));ctxGo('log');const b=el('ctxLogList');b.scrollTop=120;const before=b.scrollTop;renderCtxLog();const after=b.scrollTop;desk.events=bak;renderCtxLog();return [before,after]}""")
        assert scr[0] > 0 and scr[1] == scr[0], scr
        print('PASS ctx log scroll preserved across re-render', flush=True)
        # 排入时钟：打开时钟对话框并预填文本
        dm.evaluate("()=>{const row=[...document.querySelectorAll('#modEvents18 .me18row')].find(r=>r.textContent.includes('遭遇检查（改）'));[...row.querySelectorAll('button')].find(b=>b.textContent==='填入排程').click()}")
        assert dm.evaluate("()=>el('time9').open===true")
        assert '遭遇检查（改）' in dm.input_value('#text9'), dm.input_value('#text9')
        dm.evaluate("()=>el('time9').close()")
        print('PASS schedule prefill opens clock dialog:', dm.evaluate("()=>1"), flush=True)
        # 删除
        rm = dm.evaluate("()=>api('moduleEvent',{id:'EV-2',op:'remove'})")
        assert [x['id'] for x in rm['items']] == ['EV-1', 'EV-3'], rm
        print('PASS events add/toggle/fire/remove:', nev.replace('\n', ' | ')[:60], flush=True)

        # ---------- 4. 追加第二幕，测试模式与快捷键 ----------
        dm.evaluate("""async ()=>{
          const v=await api('desk')
          const s={...v.scene,title:'03-0002 第二幕',text:'',note:'',objects:[{id:'keeper',name:'空条件物件',x:30,y:40,h:20,on:true}]}
          await api('broadcast',{scene:s,at:v.scenes.length,rev:v.rev,audience:''})
        }""")
        dm.wait_for_function("()=>desk.scenes.length===2&&document.querySelectorAll('#navSceneList .navScene').length===2", timeout=12000)

        dm.click('#modePrep')
        assert dm.evaluate("()=>document.body.dataset.mode==='prep'&&navCur==='scenes'&&ctxCur==='scene'")
        ps = dm.locator('#prepSummary')
        assert ps.is_visible() and '备团清单' in ps.inner_text() and '全部 2' in ps.inner_text(), ps.inner_text()
        assert '缺旁白 1' in ps.inner_text() and '未关联地点 2' in ps.inner_text() and '事件待办' in ps.inner_text()
        assert '缺条件变量 1' in ps.inner_text(), ps.inner_text()
        # 备团清单可点筛选
        ps.locator('button', has_text='缺条件变量 1').click()
        assert dm.locator('#navSceneList .navScene').count() == 1 and '第二幕' in dm.inner_text('#navSceneList')
        ps.locator('button', has_text='缺旁白 1').click()
        assert dm.locator('#navSceneList .navScene').count() == 1, dm.inner_text('#navSceneList')
        assert '第二幕' in dm.inner_text('#navSceneList')
        ps.locator('button', has_text='未关联地点 2').click()
        assert dm.locator('#navSceneList .navScene').count() == 2
        ps.locator('button', has_text='全部 2').click()
        assert dm.locator('#navSceneList .navScene').count() == 2
        # 场景搜索也匹配公开旁白/备注
        dm.fill('#navSearch', '旁白')
        assert dm.locator('#navSceneList .navScene').count() == 1 and '条件测试' in dm.inner_text('#navSceneList'), dm.inner_text('#navSceneList')
        dm.fill('#navSearch', '')
        # 场景搜索也匹配关联地点名
        nname = dm.evaluate("()=>atlasData.nodes[0].name")
        dm.evaluate("()=>{const s=el('nodeLink');s.value=atlasData.nodes[0].id;s.dispatchEvent(new Event('change'))}")
        dm.fill('#navSearch', nname)
        assert dm.locator('#navSceneList .navScene').count() == 1 and '第二幕' in dm.inner_text('#navSceneList'), dm.inner_text('#navSceneList')
        dm.fill('#navSearch', '')
        dm.evaluate("()=>revertScene()")
        # 为第二幕的空条件变量补写条件，备团清单实时降为 0
        dm.locator('#navSceneList .navScene').filter(has_text='第二幕').click()
        dm.wait_for_function("()=>draft.title==='03-0002 第二幕'", timeout=8000)
        dm.locator('#objs .row').filter(has_text='空条件物件').locator('button').first.click()
        dm.evaluate("()=>el('condEdit').open=true")
        dm.fill('#condWhen', '打开箱子')
        dm.click('#condApply')
        assert '缺条件变量 0' in ps.inner_text(), ps.inner_text()
        dm.evaluate("()=>discard()")
        print('PASS prep mode + clickable filters + text search + live condition count:', ps.inner_text().replace('\n', ' | '), flush=True)

        dm.click('#modePlay')
        assert dm.evaluate("()=>document.body.dataset.mode==='play'&&navCur==='events'&&ctxCur==='mon'")
        assert not dm.locator('#prepSummary').is_visible()
        assert dm.evaluate("()=>localStorage.getItem('ltMode')") == 'play'
        quick = dm.inner_text('#ctxMonQuick')
        assert '待投检定' in quick and '物品待办' in quick, quick
        assert '当前幕' in dm.inner_text('#ctxMonStats'), dm.inner_text('#ctxMonStats')
        row = dm.locator('#ctxMonEvents .ctxEv').filter(has_text='另一自然')
        assert row.locator('button', has_text='触发').count() == 1, dm.inner_text('#ctxMonEvents')
        row.locator('button', has_text='触发').click()
        dm.wait_for_function("()=>desk.moduleEvents?.items?.find(x=>x.id==='EV-3')?.done===true", timeout=8000)
        print('PASS play mode switches nav=events ctx=mon + quick buttons + ctx fire:', quick.replace('\n', ' '), flush=True)

        # 快捷键：导航
        dm.keyboard.press('Alt+c'); assert dm.evaluate("()=>navCur==='scenes'")
        dm.keyboard.press('Alt+e'); assert dm.evaluate("()=>navCur==='events'")
        dm.keyboard.press('Alt+m'); assert dm.evaluate("()=>ctxCur==='mon'")
        dm.keyboard.press('Alt+l'); assert dm.evaluate("()=>ctxCur==='log'")
        dm.keyboard.press('Alt+b'); assert dm.evaluate("()=>document.body.dataset.mode==='prep'")
        dm.keyboard.press('Alt+b'); assert dm.evaluate("()=>document.body.dataset.mode==='play'")

        # Alt+↑ / Alt+↓ 切幕草稿但不放映（追加第二幕时广播把 desk.at 置为 1）
        assert dm.evaluate("()=>desk.at") == 1
        dm.keyboard.press('Alt+ArrowUp')
        assert dm.evaluate("()=>at===0&&desk.at===1"), dm.evaluate("()=>[at,desk.at]")
        assert '条件测试' in dm.input_value('#title')
        dm.keyboard.press('Alt+ArrowDown')
        assert dm.evaluate("()=>at===1&&desk.at===1"), dm.evaluate("()=>[at,desk.at]")
        assert '第二幕' in dm.input_value('#title')
        dm.keyboard.press('Alt+ArrowUp')
        curlive = dm.evaluate("()=>{const c=document.querySelector('#navSceneList .navScene.current');const l=document.querySelector('#navSceneList .navScene.live');return [c?.textContent||'', l?.textContent||'']}")
        assert '条件测试' in curlive[0] and '第二幕' in curlive[1], curlive
        print('PASS shortcuts nav + draft scene step (unpublished)', flush=True)
        print('PASS scene tree marks draft current and live scene separately:', curlive, flush=True)

        # Alt+S 仅保存
        dm.evaluate("()=>ctxGo('scene')")
        dm.fill('#title', '02-0001 条件测试A')
        r0 = dm.evaluate("()=>desk.rev")
        dm.keyboard.press('Alt+s')
        dm.wait_for_function("(r)=>desk.rev>r&&desk.scenes[0].title==='02-0001 条件测试A'&&!dirty", arg=r0, timeout=12000)
        assert dm.evaluate("()=>desk.at") == 1
        # 备团预览非放映幕时点「还原」：回到该幕已保存版本，不跳回放映幕
        dm.fill('#title', '临时改动未保存')
        dm.evaluate("()=>revertScene()")
        assert dm.evaluate("()=>at===0&&!dirty&&desk.scenes[0].title==='02-0001 条件测试A'"), dm.evaluate("()=>[at,dirty,draft.title]")
        print('PASS revert scene keeps draft scene position (not jump to live)', flush=True)
        # Alt+P 放映
        dm.fill('#title', '02-0001 条件测试B')
        r1 = dm.evaluate("()=>desk.rev")
        dm.keyboard.press('Alt+p')
        dm.wait_for_function("(r)=>desk.rev>r&&desk.scene.title==='02-0001 条件测试B'&&!dirty", arg=r1, timeout=12000)
        assert dm.inner_text('#sceneLabel') == '条件测试B', dm.inner_text('#sceneLabel')
        assert dm.evaluate("()=>desk.at") == 0
        print('PASS Alt+S save / Alt+P publish', flush=True)
        # 同步收到新 rev 时不把备团预览中的非放映幕踢回放映幕
        dm.keyboard.press('Alt+ArrowDown')
        assert dm.evaluate("()=>at===1&&desk.at===0&&!dirty")
        dm.evaluate("()=>{desk.rev=-1;return sync()}")
        assert dm.evaluate("()=>at===1&&!dirty&&draft.title.includes('第二幕')"), dm.evaluate("()=>[at,desk.at,draft.title]")
        dm.keyboard.press('Alt+ArrowUp')
        print('PASS sync rev bump keeps non-live draft scene', flush=True)

        # ? 帮助（焦点在输入框时不应误触）
        dm.keyboard.press('Shift+/')
        assert dm.evaluate("()=>el('helpKeys').open===false")
        dm.evaluate("()=>document.activeElement.blur()")
        dm.keyboard.press('Shift+/')
        assert dm.evaluate("()=>el('helpKeys').open===true")
        ht = dm.inner_text('#helpList')
        assert 'Ctrl+K' in ht and 'Alt+B' in ht and 'Alt+P' in ht, ht
        dm.keyboard.press('Escape')
        assert dm.evaluate("()=>el('helpKeys').open===false")
        print('PASS shortcut help dialog', flush=True)

        # Ctrl+K 调色板包含新模式命令
        dm.keyboard.press('Control+k')
        dm.wait_for_function("()=>el('palette').open===true")
        dm.fill('#paletteInput', '素材工坊')
        assert '切换 素材工坊 / 团务后台' in dm.inner_text('#paletteList'), dm.inner_text('#paletteList')
        # 全局搜索变量：跨幕定位到变量所在场景并选中
        dm.fill('#paletteInput', '蓝带')
        assert '变量' in dm.inner_text('#paletteList') and '蓝带' in dm.inner_text('#paletteList'), dm.inner_text('#paletteList')
        dm.keyboard.press('Enter')
        dm.wait_for_function("()=>!el('palette').open&&at===0&&selected===0&&draft.objects[0]?.name==='蓝带'", timeout=8000)
        print('PASS palette includes mode command + variable jump', flush=True)

        # Ctrl+K 事件条目改为定位高亮（不得切换完成态）
        dm.evaluate("()=>{navGo('scenes');el('navEventSearch').value='不存在旧搜索'}")
        before = dm.evaluate("()=>desk.moduleEvents.items.find(x=>x.id==='EV-3').done")
        dm.keyboard.press('Control+k')
        dm.wait_for_function("()=>el('palette').open===true")
        dm.fill('#paletteInput', '另一自然')
        assert '事件·自然' in dm.inner_text('#paletteList'), dm.inner_text('#paletteList')
        dm.keyboard.press('Enter')
        dm.wait_for_function("()=>!el('palette').open&&navCur==='events'&&!!document.querySelector('#navEventList [data-ev-id=\"EV-3\"]')", timeout=8000)
        assert dm.evaluate("()=>desk.moduleEvents.items.find(x=>x.id==='EV-3').done") is before
        hit = dm.evaluate("()=>{const r=document.querySelector('#navEventList [data-ev-id=\"EV-3\"]');return [r.style.outline,document.getElementById('navEventSearch').value]}")
        assert ('ffd384' in hit[0] or '255, 211, 132' in hit[0]) and hit[1] == '', hit
        print('PASS palette event jumps+highlights without toggling done', flush=True)

        # 复制当前幕：生成未放映草稿，不直接写库
        dm.evaluate("()=>dupScene()")
        assert dm.evaluate("()=>at===desk.scenes.length&&draft.title.endsWith(' 副本')"), dm.evaluate("()=>[at,desk.scenes.length,draft.title]")
        assert dm.evaluate("()=>dirty") is True
        dm.evaluate("()=>discard()")
        print('PASS duplicate scene as unpublished draft', flush=True)

        # 未保存草稿离开页面提醒（beforeunload）
        assert dm.evaluate("()=>{mark();const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented}") is True
        assert dm.evaluate("()=>{dirty=false;const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented}") is False
        print('PASS beforeunload guard only when dirty', flush=True)

        # 清空本机素材缓存命令
        dm.wait_for_function("()=>idbGet('crypt').then(b=>!!b)", timeout=8000)
        dm.keyboard.press('Control+k')
        dm.wait_for_function("()=>el('palette').open===true")
        dm.fill('#paletteInput', '清空本机素材缓存')
        assert '清空本机素材缓存' in dm.inner_text('#paletteList'), dm.inner_text('#paletteList')
        dm.keyboard.press('Enter')
        dm.wait_for_function("()=>idbGet('crypt').then(b=>!b)", timeout=8000)
        assert dm.evaluate("()=>thumbCache.size===0")
        print('PASS clear local asset cache command', flush=True)

        # 存档/读档包含模组事件完成态
        dm.wait_for_function("()=>desk.moduleEvents?.items?.[0]?.done===true", timeout=8000)
        saves = dm.evaluate("()=>api('checkpoint',{op:'save',label:'cp-ev',rev:desk.rev})")
        cp = [s for s in saves if s['label'] == 'cp-ev'][0]
        mut = dm.evaluate("()=>api('moduleEvent',{id:'EV-1',op:'toggle'}).then(r=>{desk.moduleEvents=r;return r})")
        assert mut['items'][0]['done'] is False
        dm.evaluate("""async ([id])=>{await api('checkpoint',{op:'restore',id,rev:desk.rev});await sync()}""", [cp['id']])
        dm.wait_for_function("()=>desk.moduleEvents?.items?.[0]?.done===true", timeout=8000)
        assert dm.evaluate("()=>desk.moduleEvents.items[0].done") is True
        dm.evaluate("()=>api('moduleEvent',{op:'reset'}).then(r=>{desk.moduleEvents=r;renderNav();renderModEvents18(desk);return r})")
        assert all(not x['done'] for x in dm.evaluate("()=>desk.moduleEvents.items"))
        assert '重置完成态' in dm.text_content('#modEvents18')
        print('PASS checkpoint save/restore keeps moduleEvents done state + reset', flush=True)

        # 监控室事件表单在同步重绘时保留未保存内容与编辑态/焦点
        frm = dm.evaluate("""()=>{
          open18();renderModEvents18(desk)
          const t=el('meAddTitle')
          t.value='未保存标题';el('meAddWhen').value='第3日';el('meAddText').value='正文未保存';t.focus();t.setSelectionRange(2,2)
          renderModEvents18(desk)
          const same=t===el('meAddTitle')
          const r1=[el('meAddTitle').value,el('meAddWhen').value,el('meAddText').value,document.activeElement.id,el('meAddTitle').selectionStart]
          edit18(desk.moduleEvents.items[0]);el('meAddText').value='改后正文'
          renderModEvents18(desk)
          const r2=[el('meAddBtn').textContent,el('meAddBtn').dataset.edit||'',el('meAddTitle').value,el('meAddText').value]
          el('meAddTitle').value='';el('meAddWhen').value='';el('meAddText').value='';delete el('meAddBtn').dataset.edit;el('meAddBtn').textContent='＋ 添加事件';el('room18').close()
          return [r1,r2,same]
        }""")
        assert frm[0][:4] == ['未保存标题','第3日','正文未保存','meAddTitle'] and frm[0][4] == 2, frm
        assert frm[1][0] == '保存修改' and frm[1][1] == 'EV-1' and frm[1][3] == '改后正文', frm
        assert frm[2] is True, 'event form inputs must not be rebuilt on sync'
        print('PASS monitor event form survives sync re-render (same nodes/values/edit/focus)', flush=True)

        # 骰盘右键撤一颗 + 开团规则系统/各规则掷骰方式
        rr = dm.evaluate("""()=>{const b=[...document.querySelectorAll('#dice button')].find(x=>x.textContent.startsWith('D6'));const before=pool.filter(x=>x===6).length;b.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true}));return [before,pool.filter(x=>x===6).length]}""")
        assert rr[0] == 2 and rr[1] == 1, rr
        assert all(dm.locator('#types button#'+k).count()==1 for k in ['free','coc','mother','daggerheart','dnd','insane'])
        dm.evaluate("()=>api('system',{system:'dnd'}).then(()=>sync())")
        dm.wait_for_function("()=>desk.system==='dnd'&&type==='dnd'&&!document.getElementById('dndBox').hidden", timeout=8000)
        assert dm.evaluate("()=>el('ruleSys').value") == 'dnd'
        rollout = dm.evaluate("""async()=>{const out=[];for(const sp of [{type:'dnd',mod:2,dc:15,edge:0},{type:'daggerheart',mod:0,dc:12},{type:'insane',mod:0,target:5}]){await api('toss',sp);const d=await api('desk',{knownRev:-1});out.push(d.events[0]?.text||'');await new Promise(r=>setTimeout(r,520))}return out}""")
        assert 'D&D' in rollout[0] and 'DC 15' in rollout[0], rollout
        assert '匕首之心' in rollout[1] and '希望' in rollout[1] and '恐惧' in rollout[1], rollout
        assert 'inSANe' in rollout[2] and '2D6' in rollout[2], rollout
        print('PASS dice right-click remove + rule systems (dnd/daggerheart/insane) toss:', [x[:26] for x in rollout], flush=True)
        md = dm.evaluate("()=>api('moduleDoc',{})")
        assert md['format'] == 'lantern-module.v1' and md['rulebookId'] == 'dnd', (md.get('format'), md.get('rulebookId'))
        assert isinstance(md.get('scenes'), list) and len(md['scenes']) >= 2 and len(md.get('events') or []) >= 1, list(md.keys())
        assert md.get('nodes') and 'nodes' in md['nodes'], list(md.keys())
        assert len(md.get('compositions') or []) >= 1 and any(a for a in md.get('assetRefs') or []), list(md.keys())
        rb = dm.evaluate("()=>desk.rulebook")
        assert rb and rb['id'] == 'dnd' and rb.get('diceMethods') and rb.get('checkRules'), rb
        print('PASS moduleDoc v1 + rulebook metadata injected in desk', flush=True)
        # 备团数据库：概览统计/横排分类标签/表格式浏览/搜索/详情/引用/JSON
        dm.evaluate("()=>openDataViz()")
        dm.wait_for_function("()=>el('dataViz').open&&dvData&&document.querySelectorAll('#dvCats .dvCat').length===8", timeout=12000)
        ov = dm.inner_text('#dvOverview')
        assert '场景（幕）' in ov and '素材' in ov and '组合' in ov and '备团待补' in ov, ov
        assert dm.locator('#dvList table.dvTable tbody tr.dvItem').count() >= 7
        dm.locator('#dvCats .dvCat').filter(has_text='素材').click()
        dm.wait_for_function("()=>dvCat==='asset'&&document.querySelectorAll('#dvList .dvItem').length>0")
        dm.fill('#dvSearch', '工坊拼图测试')
        dm.wait_for_function("()=>document.querySelectorAll('#dvList .dvItem').length>0&&document.querySelector('#dvList').innerText.includes('工坊拼图测试')", timeout=8000)
        dm.locator('#dvList .dvItem').filter(has_text='工坊拼图测试').first.click()
        dm.wait_for_function("()=>dvSel&&dvSel.startsWith('asset:')&&!document.getElementById('dvNormal').hidden", timeout=8000)
        det = dm.inner_text('#dvNormal')
        assert '分类' in det and '被以下对象引用' in det and '工坊拼图测试' in det, det[:300]
        dm.locator('#dvCats .dvCat').filter(has_text='场景').click()
        dm.wait_for_function("()=>dvCat==='scene'&&document.querySelectorAll('#dvList .dvItem').length>0")
        dm.locator('#dvList .dvItem').first.click()
        dm.wait_for_function("()=>dvSel&&dvSel.startsWith('scene:')&&!document.getElementById('dvNormal').hidden", timeout=8000)
        assert '关联地点' in dm.inner_text('#dvNormal') and '底图' in dm.inner_text('#dvNormal')
        dm.click('#dvJsonBtn')
        dm.wait_for_function("()=>!document.getElementById('dvRaw').hidden&&document.getElementById('dvRaw').textContent.includes('objects')")
        dm.click('#dvJsonBtn')
        dm.evaluate("()=>el('dataViz').close()")
        print('PASS prep database view: overview stats / category tabs / table rows / search / detail refs / JSON', flush=True)
        # 团务后台：素材依赖页显示素材 → 场景/组合引用关系
        dm.evaluate("()=>{setMode('play',true);ctxGo('deps')}")
        dm.wait_for_function("()=>document.querySelectorAll('#depList .depRow').length>0", timeout=12000)
        dep = dm.inner_text('#depList')
        assert '工坊拼图测试.png' in dep and '组合「工坊拼图测试」' in dep and '引用' in dep, dep[:400]
        assert dm.locator('#ctxTabs button[data-ctx=deps]').is_visible()
        print('PASS backend asset dependency view shows scene/composition refs', flush=True)

        # 素材名字去编号前缀（网格展示 + 加入变量层）
        dm.evaluate("""async ()=>{
          const src='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
          await api('upload',{src,name:'02-0001 测试素材.png',kind:'背景'})
          navLib=await api('library');navGo('assets')
        }""")
        dm.wait_for_function("()=>[...document.querySelectorAll('#navAssetGrid .navAsset span')].some(s=>s.textContent.includes('测试素材'))", timeout=8000)
        assert '02-0001' not in dm.inner_text('#navAssetGrid'), dm.inner_text('#navAssetGrid')
        dm.locator('#navAssetGrid .navAsset').filter(has_text='测试素材').first.click()
        assert dm.evaluate("()=>draft.objects[draft.objects.length-1].name") == '测试素材'
        print('PASS asset pretty names in grid and variable layer', flush=True)

        assert not errors, errors
        print('ALL P2 TESTS PASS', flush=True)
        br.close()
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    shutil.rmtree(temp, ignore_errors=True)
