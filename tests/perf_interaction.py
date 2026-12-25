"""交互性能测试。仓库根目录运行：C:\\py\\python.exe tests\\perf_interaction.py

使用 --rehearse 隔离排演服务（内存库）+ 无头 Chrome，不触碰 campaigns/ 正式团。
测量：首屏进入、切幕端到端、首次大图载入、玩家行动、掷骰、检定往返、
时钟推进、双玩家并发、网络延迟敏感度、HTTP 单请求与并发吞吐。
结果写入 work/perf_results.json。
"""
from pathlib import Path
from playwright.sync_api import sync_playwright
import http.client, json, math, os, re, shutil, statistics, subprocess, sys, tempfile, threading, time

sys.stdout.reconfigure(encoding='utf-8')
root = Path(__file__).resolve().parents[1]
out = root / 'work' / 'perf'
out.mkdir(parents=True, exist_ok=True)

INIT = """
performance.setResourceTimingBufferSize(8000);
window.__longtasks=[];
try{new PerformanceObserver(l=>{for(const e of l.getEntries()) window.__longtasks.push(e.duration)}).observe({entryTypes:['longtask']});}catch(e){}
"""

def stats(xs):
    xs = sorted(round(x, 1) for x in xs)
    n = len(xs)
    pct = lambda q: xs[min(n - 1, max(0, math.ceil(q * n) - 1))]
    return {'n': n, 'min': xs[0], 'p50': round(statistics.median(xs), 1), 'p95': pct(.95), 'max': xs[-1]}

def token_of(path):
    return re.search(r'/play#([0-9a-f]+)', path.read_text(encoding='utf-8'))[1]

def copy_tree(base):
    patterns = ['server.mjs', 'index.html', 'rules.mjs', 'qq.mjs', 'example.json', 'coc-01/coc.js',
                'play/engine.mjs', 'play/continuity.mjs', 'play/atlas.mjs', 'play/clock.mjs',
                'play/inventory.mjs', 'play/library.mjs', 'play/schedules.mjs', 'play/director23.html',
                'play/abbey.map.json', 'play/keeper.png', 'play/DM.png', 'play/PL.png',
                'design-01/crypt.png']
    for rel in patterns:
        src = root / rel
        if src.exists():
            dst = base / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    (base / 'work' / 'bell').mkdir(parents=True, exist_ok=True)

def attach_errors(page, name, bucket):
    page.on('pageerror', lambda e: bucket.append(f'{name}: {e.message[:160]}'))

def wait_ready(page):
    page.wait_for_function("() => typeof desk==='object' && desk && desk.scene && document.getElementById('app') && !document.getElementById('app').hidden && document.getElementById('status').textContent.includes('已连接')", timeout=15000)
    page.wait_for_function("()=>el('bg').naturalWidth>0 && !el('plane').inert && el('loading23').hidden", timeout=15000)

def arm_action(page, text, target='守灯人'):
    """等场景就绪后选中目标并填好行动文字；若重绘瞬间点击被 inert 吞掉则重试。"""
    for _ in range(40):
        page.wait_for_function("([n])=>{const p=el('plane');return !p.inert && [...document.querySelectorAll('#targets button')].some(b=>b.textContent===n)}", arg=[target], timeout=8000)
        page.locator('#targets').get_by_text(target, exact=True).click()
        if page.evaluate('action14') is not None:
            page.fill('#sendtext', text)
            page.wait_for_function("()=>!el('send').querySelector('button:last-child').disabled")
            return
        time.sleep(0.05)
    raise RuntimeError('目标未就绪：action14 始终为空')

def wait_scene(page, title, text):
    page.wait_for_function("""([t,x])=>document.getElementById('desc').textContent===x && document.getElementById('sceneLabel').textContent===t && el('loading23').hidden && !el('plane').inert""", arg=[title, text], timeout=15000)

def install_watch(page, title, text):
    page.evaluate("""([title,text])=>{
      window.__hitEpoch=null;
      const ok=()=>document.getElementById('desc').textContent===text && document.getElementById('sceneLabel').textContent===title && el('loading23').hidden && !el('plane').inert;
      if(ok()){window.__hitEpoch=performance.timeOrigin+performance.now();return;}
      window.__obs&&window.__obs.disconnect();
      window.__obs=new MutationObserver(()=>{ if(!window.__hitEpoch&&ok()){ window.__hitEpoch=performance.timeOrigin+performance.now(); window.__obs.disconnect(); }});
      window.__obs.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true});
    }""", [title, text])

def install_text_watch(page, sel, text):
    page.evaluate("""([sel,text])=>{
      window.__hitEpoch=null;
      const n=document.querySelector(sel);
      const ok=()=>n&&n.innerText.includes(text);
      if(ok()){window.__hitEpoch=performance.timeOrigin+performance.now();return;}
      window.__obs&&window.__obs.disconnect();
      window.__obs=new MutationObserver(()=>{ if(!window.__hitEpoch&&ok()){ window.__hitEpoch=performance.timeOrigin+performance.now(); window.__obs.disconnect(); }});
      window.__obs.observe(document.body,{subtree:true,childList:true,characterData:true});
    }""", [sel, text])

def resource_summary(page):
    rows = page.evaluate("""()=>performance.getEntriesByType('resource').filter(e=>{
      const p=new URL(e.name).pathname.replace(/^\\//,''); return ['desk','intent','toss','challenge','broadcast','clock','asset','state'].includes(p)
    }).map(e=>({p:new URL(e.name).pathname.replace(/^\\//,''),d:e.duration,s:e.encodedBodySize||e.transferSize||0}))""")
    agg = {}
    for r in rows:
        agg.setdefault(r['p'], []).append(r)
    out = {}
    for p, xs in agg.items():
        out[p] = {'n': len(xs), 'ms': stats([x['d'] for x in xs]), 'bytes_max': max(x['s'] for x in xs),
                  'bytes_p50': int(statistics.median([x['s'] for x in xs]))}
    return out, page.evaluate('window.__longtasks||[]')

def main():
    temp = Path(tempfile.mkdtemp(prefix='perf-', dir='<DRIVE>/Cache/Temp'))
    copy_tree(temp)
    proc = subprocess.Popen(['node', 'server.mjs', '--rehearse'], cwd=temp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    line = proc.stdout.readline()
    print('server:', line.decode('utf-8', 'replace').strip(), flush=True)
    m = re.search(rb'127\.0\.0\.1:(\d+)/', line)
    if not m:
        print(proc.stdout.read().decode('utf-8', 'replace'))
        raise SystemExit(1)
    port = int(m[1])
    res = {}
    errors = []
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch(channel='chrome', headless=True)

            # ---------- 1. 首屏进入（冷启动，新上下文） ----------
            cold_load = {'DM': [], 'PL': []}
            for role in ('DM', 'PL'):
                for _ in range(3):
                    ctx = br.new_context(viewport={'width': 1400, 'height': 900})
                    ctx.add_init_script(INIT)
                    p = ctx.new_page(); p.set_default_timeout(15000); attach_errors(p, role, errors)
                    t0 = time.perf_counter()
                    p.goto((temp / 'work' / 'bell' / f'{role}.html').as_uri(), wait_until='commit')
                    wait_ready(p)
                    cold_load[role].append((time.perf_counter() - t0) * 1000)
                    ctx.close()
            res['cold_load_ms'] = {k: stats(v) for k, v in cold_load.items()}

            # ---------- 2. 主页面 DM + PL ----------
            dm_ctx = br.new_context(viewport={'width': 1400, 'height': 900}); dm_ctx.add_init_script(INIT)
            pl_ctx = br.new_context(viewport={'width': 1400, 'height': 900}); pl_ctx.add_init_script(INIT)
            dm = dm_ctx.new_page(); pl = pl_ctx.new_page()
            for p, n in ((dm, 'DM'), (pl, 'PL')):
                p.set_default_timeout(15000); attach_errors(p, n, errors)
            t0 = time.perf_counter()
            dm.goto((temp / 'work' / 'bell' / 'DM.html').as_uri(), wait_until='commit'); wait_ready(dm)
            pl.goto((temp / 'work' / 'bell' / 'PL.html').as_uri(), wait_until='commit'); wait_ready(pl)
            res['warm_join_ms'] = round((time.perf_counter() - t0) * 1000, 1)

            # ---------- 3. 切幕：改标题/旁白后点击“放映给玩家” ----------
            switch_dm, switch_e2e = [], []
            for i in range(12):
                title, text = f'测试场景{i%2}', f'切换说明-{i}'
                dm.fill('#title', title); dm.fill('#prose', text)
                dm.wait_for_function("()=>!el('publish').disabled")
                t0 = time.perf_counter()
                dm.click('#publish')
                dm.wait_for_function("()=>!el('publish').disabled")
                t_dm = (time.perf_counter() - t0) * 1000
                wait_scene(pl, title, text)
                t_e2e = (time.perf_counter() - t0) * 1000
                switch_dm.append(t_dm); switch_e2e.append(t_e2e)
            res['scene_switch_cached'] = {'dm_publish_ms': stats(switch_dm), 'e2e_pl_ready_ms': stats(switch_e2e)}

            # ---------- 4. 首次大图载入（守灯人 2.36 MB） ----------
            res_row = dm.locator('#objs .row').filter(has_text='守灯人').first
            res_row.locator('button', has_text='显示').click()
            dm.fill('#title', '守灯场景'); dm.fill('#prose', '守灯人出现了')
            t0 = time.perf_counter()
            dm.click('#publish')
            pl.wait_for_function("()=>document.getElementById('desc').textContent==='守灯人出现了' && document.querySelectorAll('#layers img').length>0 && el('loading23').hidden && !el('plane').inert", timeout=15000)
            cold_img = (time.perf_counter() - t0) * 1000
            res['cold_image_ms'] = round(cold_img, 1)
            res['cold_image_pl_assets'] = pl.evaluate("""()=>performance.getEntriesByType('resource').filter(e=>e.name.includes('/asset')).map(e=>({d:Math.round(e.duration),s:e.encodedBodySize||e.transferSize||0}))""")

            # ---------- 5. 已缓存图片的显隐切换 ----------
            toggle = []
            visible = True
            for i in range(6):
                row = dm.locator('#objs .row').filter(has_text='守灯人').first
                row.locator('button', has_text='隐藏' if visible else '显示').click()
                visible = not visible
                text = f'守灯切换-{i}'
                dm.fill('#prose', text)
                t0 = time.perf_counter()
                dm.click('#publish')
                pl.wait_for_function("""([x,on])=>document.getElementById('desc').textContent===x && (document.querySelectorAll('#layers img').length>0)===on && el('loading23').hidden && !el('plane').inert""", arg=[text, visible], timeout=15000)
                toggle.append((time.perf_counter() - t0) * 1000)
            res['image_toggle_cached_ms'] = stats(toggle)
            assert visible, '守灯人应保持可见'
            time.sleep(3.5)  # 冷却：避免高频自动化触发单用户 65 次/10 秒限流

            # ---------- 6. 玩家行动 -> DM 记录 ----------
            action_t = []
            for i in range(8):
                text = f'行动测试-{i}'
                arm_action(pl, text)
                time.sleep(0.55)  # 服务端 /intent 同一玩家 450ms 防抖
                t0 = time.perf_counter()
                pl.locator('#send button:last-child').click()
                dm.wait_for_function("(x)=>document.getElementById('feed').innerText.includes(x)", arg=text, timeout=15000)
                action_t.append((time.perf_counter() - t0) * 1000)
                pl.wait_for_function("()=>action14===null", timeout=5000)  # 等发送方提交收尾，避免下一轮被 drop14 清掉
            res['action_pl_to_dm_ms'] = stats(action_t)
            time.sleep(3.5)

            # ---------- 7. 自由掷骰 -> PL / DM ----------
            dice_pl, dice_dm = [], []
            for i in range(6):
                bp = pl.evaluate("document.querySelectorAll('#feed article').length")
                bd = dm.evaluate("document.querySelectorAll('#feed article').length")
                time.sleep(0.55)  # 服务端 /toss 450ms 防抖
                t0 = time.perf_counter()
                pl.click('#toss')
                pl.wait_for_function("(n)=>document.querySelectorAll('#feed article').length>n", arg=bp, timeout=15000)
                dice_pl.append((time.perf_counter() - t0) * 1000)
                dm.wait_for_function("(n)=>document.querySelectorAll('#feed article').length>n", arg=bd, timeout=15000)
                dice_dm.append((time.perf_counter() - t0) * 1000)
            res['roll_pl_local_ms'] = stats(dice_pl)
            res['roll_pl_to_dm_ms'] = stats(dice_dm)
            time.sleep(3.5)

            # ---------- 8. 检定：DM 发起 -> PL 收到 -> PL 掷骰 -> DM 看到判定 ----------
            dm.click('#coc')
            dm.fill('#skill', '60')
            dm.select_option('#difficulty', index=0)
            dm.wait_for_function("()=>[...document.getElementById('dest').options].some(o=>o.value==='林岚')", timeout=8000)
            ask_t, roll_t, roll_local = [], [], []
            for i in range(5):
                label = f'检定测试-{i}'
                dm.select_option('#dest', '林岚')
                dm.fill('#whyRoll', label)
                t0 = time.perf_counter()
                dm.click('#issue')
                pl.wait_for_function("""(x)=>document.getElementById('checkList').innerText.includes(x) && [...document.querySelectorAll('#checkList button')].some(b=>b.textContent==='掷骰')""", arg=label, timeout=15000)
                ask_t.append((time.perf_counter() - t0) * 1000)
                done = """(x)=>[...document.querySelectorAll('#checkList>div')].some(d=>d.innerText.includes(x)&&(d.innerText.includes('通过')||d.innerText.includes('未达标')))"""
                row = pl.locator('#checkList > div').filter(has_text=label).first
                t1 = time.perf_counter()
                row.locator('button', has_text='掷骰').click()
                pl.wait_for_function("(x)=>![...document.querySelectorAll('#checkList>div')].some(d=>d.innerText.includes(x)&&[...d.querySelectorAll('button')].some(b=>b.textContent==='掷骰'))", arg=label, timeout=15000)
                pl_local = (time.perf_counter() - t1) * 1000
                dm.wait_for_function(done, arg=label, timeout=15000)
                roll_t.append((time.perf_counter() - t1) * 1000)
                roll_local.append(pl_local)
            res['challenge_dm_ask_to_pl_ms'] = stats(ask_t)
            res['challenge_pl_roll_to_dm_result_ms'] = stats(roll_t)
            res['challenge_pl_roll_local_ms'] = stats(roll_local)
            time.sleep(3.5)

            # ---------- 9. 时钟推进 ----------
            dm.click('#clock9')
            dm.wait_for_function("()=>el('time9').open")
            base_now = pl.evaluate('desk.clock.now')
            clock_t = []
            for i in range(5):
                target = base_now + i + 1
                time.sleep(0.55)  # 时钟面板自带 480ms 防连点
                t0 = time.perf_counter()
                dm.locator('#time9').get_by_role('button', name='+1 分', exact=True).click()
                pl.wait_for_function("(n)=>desk.clock.now>=n && el('clock9').textContent.includes(desk.clock.label)", arg=target, timeout=15000)
                clock_t.append((time.perf_counter() - t0) * 1000)
            res['clock_dm_to_pl_ms'] = stats(clock_t)
            dm.evaluate("el('time9').close()")
            time.sleep(3.5)

            # ---------- 10. 双玩家并发 ----------
            pl2_ctx = br.new_context(viewport={'width': 1400, 'height': 900}); pl2_ctx.add_init_script(INIT)
            pl2 = pl2_ctx.new_page(); pl2.set_default_timeout(15000); attach_errors(pl2, 'PL2', errors)
            pl2.goto((temp / 'work' / 'bell' / 'PL2.html').as_uri(), wait_until='commit'); wait_ready(pl2)
            dm.wait_for_function("()=>desk.party.some(x=>x.name==='方屿'&&x.online)", timeout=8000)
            res['online_party'] = dm.evaluate("()=>desk.party.filter(x=>x.online).map(x=>x.name)")
            multi_total, multi_each = [], {'PL': [], 'PL2': []}
            for i in range(6):
                title, text = f'并发场景{i%2}', f'并发说明-{i}'
                dm.fill('#title', title); dm.fill('#prose', text)
                for p in (pl, pl2):
                    install_watch(p, title, text)
                t0_wall = time.time() * 1000
                dm.click('#publish')
                dm.wait_for_function("()=>!el('publish').disabled")
                hit = {}
                for name, p in (('PL', pl), ('PL2', pl2)):
                    p.wait_for_function("()=>window.__hitEpoch!==null", timeout=15000)
                    hit[name] = p.evaluate("window.__hitEpoch") - t0_wall
                multi_each['PL'].append(hit['PL']); multi_each['PL2'].append(hit['PL2'])
                multi_total.append(max(hit['PL'], hit['PL2']))
            res['concurrent_broadcast'] = {'all_ready_ms': stats(multi_total),
                                           'PL_ms': stats(multi_each['PL']), 'PL2_ms': stats(multi_each['PL2'])}
            time.sleep(3.5)

            # 双玩家同时提交行动 -> DM 记录
            both_t = []
            for i in range(4):
                ta, tb = f'并发行动A-{i}', f'并发行动B-{i}'
                arm_action(pl, ta); arm_action(pl2, tb)
                time.sleep(0.55)
                t0 = time.perf_counter()
                pl.locator('#send button:last-child').click()
                pl2.locator('#send button:last-child').click()
                dm.wait_for_function("([a,b])=>{const t=document.getElementById('feed').innerText;return t.includes(a)&&t.includes(b)}", arg=[ta, tb], timeout=15000)
                both_t.append((time.perf_counter() - t0) * 1000)
                for p in (pl, pl2):
                    p.wait_for_function("()=>action14===null", timeout=5000)
                time.sleep(0.55)
            res['concurrent_two_actions_to_dm_ms'] = stats(both_t)
            time.sleep(3.5)

            # ---------- 11. 资源计时与长任务 ----------
            res['resources'] = {}
            res['longtasks'] = {}
            for name, p in (('DM', dm), ('PL', pl), ('PL2', pl2)):
                agg, lt = resource_summary(p)
                res['resources'][name] = agg
                res['longtasks'][name] = {'count': len(lt), 'max_ms': round(max(lt), 1) if lt else 0,
                                          'sum_ms': round(sum(lt), 1)}

            # ---------- 12. 网络延迟敏感度（CDP 50 ms RTT） ----------
            cdp = pl_ctx.new_cdp_session(pl)
            cdp.send('Network.enable')
            cdp.send('Network.emulateNetworkConditions', {'offline': False, 'latency': 50,
                                                          'downloadThroughput': 1250000, 'uploadThroughput': 625000})
            net_sw, net_act = [], []
            for i in range(4):
                title, text = '限速场景' + str(i % 2), f'限速说明-{i}'
                dm.fill('#title', title); dm.fill('#prose', text)
                t0 = time.perf_counter(); dm.click('#publish'); wait_scene(pl, title, text)
                net_sw.append((time.perf_counter() - t0) * 1000)
            for i in range(4):
                text = f'限速行动-{i}'
                arm_action(pl, text)
                time.sleep(0.55)
                t0 = time.perf_counter(); pl.locator('#send button:last-child').click()
                dm.wait_for_function("(x)=>document.getElementById('feed').innerText.includes(x)", arg=text, timeout=15000)
                pl.wait_for_function("()=>action14===null", timeout=5000)
                net_act.append((time.perf_counter() - t0) * 1000)
            res['throttle_50ms_rtt'] = {'scene_switch_ms': stats(net_sw), 'action_to_dm_ms': stats(net_act)}
            cdp.send('Network.emulateNetworkConditions', {'offline': False, 'latency': 0, 'downloadThroughput': -1, 'uploadThroughput': -1})

            # 保存截图备查
            dm.screenshot(path=str(out / 'dm.png')); pl.screenshot(path=str(out / 'pl.png'))
            br.close()

        # ---------- 13. HTTP 接口微基准 ----------
        dm_tok = token_of(temp / 'work' / 'bell' / 'DM.html')
        pl_tok = token_of(temp / 'work' / 'bell' / 'PL.html')
        proc_ps = None
        try:
            import psutil
            proc_ps = psutil.Process(proc.pid)
        except Exception:
            proc_ps = None

        def bench(token, path, n=60):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
            body = json.dumps({})
            hdr = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'}
            times, sizes = [], []
            for _ in range(3):
                conn.request('POST', '/' + path, body, hdr); conn.getresponse().read()
            for _ in range(n):
                t0 = time.perf_counter()
                conn.request('POST', '/' + path, body, hdr)
                r = conn.getresponse(); data = r.read()
                times.append((time.perf_counter() - t0) * 1000); sizes.append(len(data))
            conn.close()
            return {'ms': stats(times), 'bytes': max(sizes)}

        res['http'] = {'dm_desk': bench(dm_tok, 'desk'), 'pl_desk': bench(pl_tok, 'desk'),
                       'dm_state': bench(dm_tok, 'state'), 'pl_state': bench(pl_tok, 'state')}

        # 并发客户端（DM 令牌不受单玩家频控，用于测服务端吞吐上限）
        results = []
        lock = threading.Lock()
        def worker(n):
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=15)
            body = json.dumps({}); hdr = {'Authorization': 'Bearer ' + dm_tok, 'Content-Type': 'application/json'}
            local = []
            for _ in range(n):
                t0 = time.perf_counter()
                try:
                    conn.request('POST', '/desk', body, hdr)
                    r = conn.getresponse(); r.read()
                    local.append(((time.perf_counter() - t0) * 1000, r.status))
                except Exception:
                    local.append(((time.perf_counter() - t0) * 1000, 599))
            conn.close()
            with lock:
                results.extend(local)
        cpu_a = sum(proc_ps.cpu_times()[:2]) if proc_ps else None
        rss_a = proc_ps.memory_info().rss if proc_ps else None
        threads = [threading.Thread(target=worker, args=(25,)) for _ in range(20)]
        wall0 = time.perf_counter()
        for t in threads: t.start()
        for t in threads: t.join()
        wall = time.perf_counter() - wall0
        lat = [x[0] for x in results]
        ok = sum(1 for x in results if x[1] == 200)
        res['http_concurrent'] = {'clients': 20, 'requests': len(results), 'ok': ok, 'wall_s': round(wall, 2),
                                  'rps': round(len(results) / wall, 1), 'ms': stats(lat)}
        if proc_ps:
            cpu_b = sum(proc_ps.cpu_times()[:2])
            rss_b = proc_ps.memory_info().rss
            res['server_resource'] = {'rss_mb': round(rss_b / 1048576, 1),
                                      'rss_delta_mb': round((rss_b - rss_a) / 1048576, 1),
                                      'cpu_percent_during_load': round((cpu_b - cpu_a) / wall * 100, 1)}
        # 服务仍健康（DM 令牌）
        hc = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        hc.request('POST', '/state', '{}', {'Authorization': 'Bearer ' + dm_tok, 'Content-Type': 'application/json'})
        res['server_alive_after'] = hc.getresponse().status == 200
        hc.close()
        # 单玩家频控探测：等窗口冷却后连续 75 次 /state
        time.sleep(10.6)
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
        hdr = {'Authorization': 'Bearer ' + pl_tok, 'Content-Type': 'application/json'}
        codes = []
        for _ in range(75):
            conn.request('POST', '/state', '{}', hdr)
            r = conn.getresponse(); r.read(); codes.append(r.status)
        conn.close()
        res['rate_limit_probe'] = {'requests': len(codes), 'ok': codes.count(200), 'limited429': codes.count(429),
                                   'first_429_at': next((i + 1 for i, c in enumerate(codes) if c == 429), None)}
    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except Exception: proc.kill()
        shutil.rmtree(temp, ignore_errors=True)
    res['errors'] = errors
    (out / 'perf_results.json').write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(res, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
