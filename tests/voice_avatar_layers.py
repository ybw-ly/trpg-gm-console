"""语音发言、玩家头像变量与遮挡层回归测试。

运行：C:\\py\\python.exe tests\\voice_avatar_layers.py
使用 --rehearse 隔离演示库和临时目录，不触碰 campaigns/ 正式团。
"""
from pathlib import Path
from playwright.sync_api import sync_playwright
import shutil, subprocess, tempfile, re, time, sys

sys.stdout.reconfigure(encoding='utf-8')
root = Path(__file__).resolve().parents[1]
temp = Path(tempfile.mkdtemp(prefix='voice-', dir='<DRIVE>/Cache/Temp'))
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
    with sync_playwright() as pw:
        br = pw.chromium.launch(channel='chrome', headless=True,
                                args=['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream',
                                      '--autoplay-policy=no-user-gesture-required'])
        errors = []
        def enter(role):
            ctx = br.new_context(viewport={'width': 1400, 'height': 900})
            try:
                ctx.grant_permissions(['microphone'], origin=f'http://127.0.0.1:{port}')
            except Exception as e:
                print('grant_permissions warn:', e)
            p = ctx.new_page()
            p.set_default_timeout(12000)
            p.on('pageerror', lambda e: errors.append(f'{role}: {e.message[:160]}'))
            p.goto((temp / 'work' / 'bell' / f'{role}.html').as_uri(), wait_until='commit')
            p.wait_for_function("()=>typeof desk==='object'&&desk&&desk.scene&&!document.getElementById('app').hidden&&document.getElementById('status').textContent.includes('已连接')")
            p.wait_for_function("()=>el('bg').naturalWidth>0&&!el('plane').inert&&el('loading23').hidden")
            return ctx, p
        dm_ctx, dm = enter('DM')
        pl_ctx, pl = enter('PL')
        time.sleep(0.8)

        # ---------- 1. 纯文字发言也弹入玩家头像卡 ----------
        pl.fill('#sendtext', '我先说一句')
        pl.locator('#send button:last-child').click()
        pl.wait_for_function("()=>document.querySelectorAll('#layers .avatarCard').length===1", timeout=12000)
        dm.wait_for_function("()=>document.querySelectorAll('#layers .avatarCard').length===1", timeout=12000)
        assert '林岚' in pl.inner_text('#feed') and '我先说一句' in pl.inner_text('#feed')
        assert '头像 · 林岚' in dm.inner_text('#objs'), dm.inner_text('#objs')
        av = pl.evaluate("desk.scene.objects.find(o=>o.kind==='avatar')")
        assert av and av['player'] == '林岚' and av['on'] is True, av
        bb = pl.locator('#layers .avatarCard').bounding_box()
        assert bb and bb['width'] > 20 and bb['height'] > 40, bb
        print('PASS text speech pops avatar card:', av['id'], flush=True)

        # ---------- 2. 语音录制、发送、回放、头像弹入 ----------
        voices = []
        pl.on('response', lambda r: voices.append(r.status) if '/voiceFile' in r.url else None)
        pl.click('#recBtn')
        pl.wait_for_function("()=>document.getElementById('recState').textContent.includes('录音中')", timeout=8000)
        time.sleep(1.2)
        pl.click('#recBtn')
        pl.wait_for_function("()=>document.getElementById('feed').innerText.includes('语音发言')", timeout=12000)
        dm.wait_for_function("()=>document.getElementById('feed').innerText.includes('语音发言')", timeout=12000)
        pl.wait_for_function("()=>document.getElementById('recState').textContent.includes('语音已发送')||document.getElementById('recState').textContent===''", timeout=12000)
        # 播放按钮
        pl.locator('#feed button', has_text='播放语音').first.click()
        pl.wait_for_function("()=>[...document.querySelectorAll('#feed button')].some(b=>b.textContent.includes('停止'))", timeout=6000)
        assert voices and voices[-1] == 200, voices
        assert '语音发言' in dm.inner_text('#feed')
        assert dm.locator('#feed button', has_text='播放语音').count() >= 1
        # 语音事件字段
        ev = pl.evaluate("desk.events.find(e=>e.voice)")
        assert ev and ev['kind'] == '语音' and ev['voice']['id'] and ev['voice']['duration'] >= 1, ev
        print('PASS voice record/upload/play:', ev['voice'], 'voiceFile status', voices[-1], flush=True)

        # ---------- 3. 遮挡层：幕布盖住线索时不可选，隐藏/移层后可选 ----------
        dm.evaluate("""async ()=>{
          const v=await api('desk')
          const scene={...v.scene,title:'遮挡测试',text:'幕布后藏着东西',objects:[
            {id:'keeper',name:'线索',x:50,y:50,h:30,on:true},
            {id:'crypt',name:'幕布',x:50,y:50,h:60,on:true,occlude:true}
          ]}
          await api('broadcast',{scene,at:v.at,rev:v.rev,audience:''})
        }""")
        pl.wait_for_function("()=>document.getElementById('desc').textContent==='幕布后藏着东西' && document.getElementById('sceneLabel').textContent==='遮挡测试' && !el('plane').inert && el('loading23').hidden", timeout=12000)
        targets = pl.inner_text('#targets')
        assert '幕布' in targets and '线索' not in targets, targets
        st = pl.evaluate("[...document.querySelectorAll('#layers img')].map(i=>[i.alt,i.classList.contains('occluded')])")
        assert ['线索', True] in st and ['幕布', False] in st, st
        assert dm.locator('#objs .row').count() == 2, dm.inner_text('#objs')
        print('PASS occlusion hides clue from targets:', st, flush=True)

        # DM 选中“幕布”并隐藏，再放映
        dm.locator('#objs button', has_text='幕布').first.click()
        row = dm.locator('#objs .row').filter(has_text='幕布').first
        row.locator('button', has_text='隐藏').click()
        dm.click('#publish')
        pl.wait_for_function("()=>document.getElementById('targets').innerText.includes('线索') && !document.getElementById('targets').innerText.includes('幕布')", timeout=12000)
        print('PASS hiding occluder reveals clue:', pl.inner_text('#targets').replace('\n', ' | '), flush=True)

        # 重新显示幕布并置顶，再用图层上移把线索移到幕布之上
        dm.evaluate("""async ()=>{
          const v=await api('desk')
          const scene={...v.scene,title:'遮挡测试2',text:'幕布后藏着东西2',objects:[
            {id:'keeper',name:'线索',x:50,y:50,h:30,on:true},
            {id:'crypt',name:'幕布',x:50,y:50,h:60,on:true,occlude:true}
          ]}
          await api('broadcast',{scene,at:v.at,rev:v.rev,audience:''})
        }""")
        pl.wait_for_function("()=>document.getElementById('desc').textContent==='幕布后藏着东西2' && !el('plane').inert && el('loading23').hidden", timeout=12000)
        dm.wait_for_function("()=>desk.scene.title==='遮挡测试2' && draft.title==='遮挡测试2'", timeout=12000)
        assert '线索' not in pl.inner_text('#targets')
        dm.wait_for_function("()=>document.querySelectorAll('#objs .row').length===2")
        dm.locator('#objs .row').filter(has_text='线索').first.locator('button').first.click()
        dm.locator('#toolbar button', has_text='上移').click()
        order = dm.evaluate("draft.objects.map(o=>o.name)")
        assert order == ['幕布', '线索'], order
        dm.click('#publish')
        pl.wait_for_function("()=>document.getElementById('targets').innerText.includes('线索') && document.getElementById('targets').innerText.includes('幕布')", timeout=12000)
        print('PASS layer lift exposes clue:', order, flush=True)

        # ---------- 4. 遮挡开关按钮存在且可切换 ----------
        dm.wait_for_function("()=>document.querySelector('#objs .row')!==null")
        occ_row = dm.locator('#objs .row').filter(has_text='幕布').first
        assert occ_row.locator('button', has_text='取消遮挡').count() == 1
        occ_row.locator('button', has_text='取消遮挡').click()
        assert dm.evaluate("draft.objects.find(o=>o.name==='幕布').occlude") is False
        print('PASS occlude toggle in layer list', flush=True)

        assert not errors, errors
        print('ALL FEATURE TESTS PASS', flush=True)
        br.close()
finally:
    proc.terminate()
    try: proc.wait(timeout=5)
    except Exception: proc.kill()
    shutil.rmtree(temp, ignore_errors=True)
