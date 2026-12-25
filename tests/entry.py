"""统一入口回归：选身份 → 选团 → 游玩界面 / ＋新团进入备团工作。

运行：C:\\py\\python.exe tests\\entry.py
在临时副本起真实服务（非排演），不触碰 campaigns/ 正式团。
"""
from pathlib import Path
import json, os, re, shutil, subprocess, sys, tempfile, time, urllib.request

sys.stdout.reconfigure(encoding='utf-8')
root = Path(__file__).resolve().parents[1]

temp = Path(tempfile.mkdtemp(prefix='entry-', dir='<DRIVE>/Cache/Temp'))
patterns = ['server.mjs', 'rules.mjs', 'qq.mjs', 'index.html', 'entry.html', 'example.json',
            'coc-01/coc.js', 'design-01/crypt.png',
            'play/rulebooks.mjs', 'play/module-doc.mjs', 'play/engine.mjs', 'play/continuity.mjs', 'play/atlas.mjs', 'play/clock.mjs',
            'play/inventory.mjs', 'play/library.mjs', 'play/schedules.mjs',
            'play/director23.html', 'play/screen.html', 'play/abbey.map.json',
            'play/keeper.png']
for rel in patterns:
    src = root / rel
    if src.exists():
        dst = temp / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)

log_path = temp / 'server.log'
logf = open(log_path, 'wb')
proc = subprocess.Popen(['node', 'server.mjs'], cwd=temp, stdout=logf, stderr=subprocess.STDOUT)
try:
    host = temp / 'host.html'
    url = None
    deadline = time.time() + 25
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        if host.exists():
            txt = host.read_text(encoding='utf-8')
            m = re.search(r'(http://127\.0\.0\.1:\d+/entry#[0-9a-f]+)', txt)
            if m:
                url = m.group(1)
                break
        time.sleep(0.2)
    if not url:
        print(log_path.read_text(encoding='utf-8', errors='replace')[-2000:])
        raise SystemExit('服务未生成统一入口 host.html')
    origin = re.match(r'(http://127\.0\.0\.1:\d+)/', url).group(1)
    print('entry url:', url.split('#')[0])

    with urllib.request.urlopen(origin + '/entryUnits', timeout=5) as r:
        units = json.loads(r.read().decode('utf-8'))
    assert any(u['id'] == 'default' and u['open'] for u in units['units']), units
    assert 'rulebooks' in units and any(x['id'] == 'dnd' and x.get('diceMethods') and x.get('checkRules') for x in units['rulebooks']), units.get('rulebooks')
    print('PASS /entryUnits lists default open + rulebooks metadata')

    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel='chrome', headless=True)
        errors = []
        # ---- GM 流程：身份 → 选团 → ＋新团进入备团工作 → 选默认团进入游玩界面 ----
        ctx = br.new_context(viewport={'width': 1360, 'height': 900})
        pg = ctx.new_page()
        pg.set_default_timeout(15000)
        pg.on('pageerror', lambda e: errors.append(e.message[:200]))
        pg.goto(url, wait_until='commit')
        pg.wait_for_function("()=>!document.getElementById('identity').hidden")
        assert '主持人' in pg.inner_text('#identity') and '玩家' in pg.inner_text('#identity')
        pg.click('#asGM')
        pg.wait_for_function("()=>!document.getElementById('gm').hidden&&document.querySelectorAll('#unitRows .unit').length>=1")
        assert '默认团' in pg.inner_text('#unitRows'), pg.inner_text('#unitRows')
        print('PASS entry identity -> GM unit picker lists default')

        # ＋新团 → 备团工作
        pg.click('#newBtn')
        pg.fill('#newName', '入口测试新团')
        pg.click('#newCreate')
        pg.wait_for_function("()=>!document.getElementById('notice').hidden&&document.getElementById('notice').textContent.includes('选择开团规则')")
        pg.select_option('#newSystem', 'daggerheart')
        pg.click('#newCreate')
        pg.wait_for_function("()=>document.body.dataset.mode==='prep'&&!document.getElementById('prepSummary').hidden&&document.getElementById('unitName')?.textContent.includes('入口测试新团')", timeout=20000)
        assert pg.evaluate("()=>desk.system") == 'daggerheart', pg.evaluate("()=>desk.system")
        print('PASS +新团 requires rule and enters prep mode with system')

        # 返回入口选默认团 → 进入游玩界面
        pg.goto(url, wait_until='commit')
        pg.wait_for_function("()=>!document.getElementById('identity').hidden")
        pg.click('#asGM')
        pg.wait_for_function("()=>document.querySelectorAll('#unitRows .unit').length>=2")
        assert '入口测试新团' in pg.inner_text('#unitRows')
        pg.locator('#unitRows .unit').filter(has_text='默认团').locator('button').first.click()
        pg.wait_for_function("()=>document.body.dataset.mode==='play'&&typeof desk==='object'&&desk&&!document.getElementById('app').hidden", timeout=20000)
        assert pg.evaluate("()=>me&&me.admin===true")
        print('PASS select unit enters play mode (host desk)')
        ctx.close()

        # ---- PL 流程：身份 → 已开放团列表 → 加入页显示所选团 ----
        ctx2 = br.new_context(viewport={'width': 1360, 'height': 900})
        pl = ctx2.new_page()
        pl.set_default_timeout(15000)
        pl.on('pageerror', lambda e: errors.append('PL: ' + e.message[:200]))
        pl.goto(url, wait_until='commit')
        pl.wait_for_function("()=>!document.getElementById('identity').hidden")
        pl.click('#asPL')
        pl.wait_for_function("()=>!document.getElementById('pl').hidden&&document.querySelectorAll('#plRows .unit').length>=1")
        assert '默认团' in pl.inner_text('#plRows'), pl.inner_text('#plRows')
        pl.locator('#plRows .unit').filter(has_text='默认团').locator('button').first.click()
        pl.wait_for_function("()=>location.pathname==='/'&&!!document.getElementById('unitHint9')", timeout=10000)
        pl.wait_for_function("()=>{const e=document.getElementById('unitHint9');return !!e&&!e.hidden&&e.textContent.includes('默认团')}", timeout=10000)
        print('PASS player identity lists open units + join page hint')
        ctx2.close()
        assert not errors, errors
        print('ALL ENTRY TESTS PASS', flush=True)
        br.close()
finally:
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()
    logf.close()
    shutil.rmtree(temp, ignore_errors=True)
