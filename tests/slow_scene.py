"""Headless local test. Run from the project root with Chrome, Node and Playwright."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import http.server, http.client, json, os, re, shutil, subprocess, tempfile, threading, time

root=Path(__file__).resolve().parents[1]
out=root/'work'/'slow-scene'
out.mkdir(parents=True,exist_ok=True)
temp=tempfile.TemporaryDirectory(dir=out)
base=Path(temp.name)
for pattern in ['server.mjs','index.html','entry.html','rules.mjs','qq.mjs','example.json','play/*.mjs','play/director*.html','play/abbey.map.json','play/keeper.png','design-01/crypt.png','coc-01/coc.js']:
 for f in root.glob(pattern):
  dst=base/f.relative_to(root)
  dst.parent.mkdir(parents=True,exist_ok=True)
  shutil.copyfile(f,dst)
bell=base/'work/bell'
bell.mkdir(parents=True)
started=threading.Event()
sizes=[]
class Relay(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def forward(self):
  body=self.rfile.read(int(self.headers.get('Content-Length',0)))
  c=http.client.HTTPConnection('127.0.0.1',port,timeout=22)
  try:
   c.request(self.command,self.path,body,{k:v for k,v in self.headers.items() if k.lower() in ('authorization','content-type')})
   res=c.getresponse()
   self.send_response(res.status)
   for k,v in res.getheaders():
    if k.lower() not in ('connection','keep-alive','content-length','transfer-encoding'):self.send_header(k,v)
   payload=res.read()
   self.send_header('Content-Length',str(len(payload)))
   self.end_headers()
   if self.path=='/asset' and json.loads(body)['id']=='keeper':
    sizes.append(len(payload))
    started.set()
    for i in range(0,len(payload),32768):
     part=payload[i:i+32768]
     time.sleep(len(part)/524288)
     self.wfile.write(part)
   else:self.wfile.write(payload)
  except OSError:pass
  finally:c.close()
 do_GET=do_POST=forward
proxy=http.server.ThreadingHTTPServer(('127.0.0.1',0),Relay)
thread=threading.Thread(target=proxy.serve_forever,daemon=True)
thread.start()
proc=subprocess.Popen(['node','server.mjs','--rehearse'],cwd=base,stdout=subprocess.PIPE)
try:
 port=int(re.search(rb'127\.0\.0\.1:(\d+)/',proc.stdout.readline())[1])
 with sync_playwright() as pw:
  br=pw.chromium.launch(channel='chrome',headless=True)
  errors=[]
  def enter(role):
   p=br.new_page(viewport={'width':1280,'height':900})
   p.set_default_timeout(9500)
   p.on('pageerror',lambda e:errors.append(e.message[:70]))
   link=bell/(role+'.html')
   if role=='PL':
    p.route('**/PL.html',lambda route:route.fulfill(content_type='text/html',body=link.read_bytes().replace((':'+str(port)+'/').encode(),(':'+str(proxy.server_port)+'/').encode())))
   p.goto(link.resolve().as_uri(),wait_until='commit')
   p.wait_for_selector('#dir3')
   return p
  d=enter('DM')
  def show(title,bg,name,obj):
   d.evaluate("""async ([title,bg,name,id])=>{
    const v=await api('desk')
    const scene={...v.scene,title,text:title+'说明',bg,objects:[{id,name,x:48,y:56,h:45,on:true}]}
    await api('broadcast',{scene,at:v.at,rev:v.rev,audience:''})
   }""",[title,bg,name,obj])
  show('前厅','crypt','旧门','crypt')
  p=enter('PL')
  p.locator('#targets button').first.click()
  p.fill('#sendtext','尚未发出的行动')
  start=time.monotonic()
  show('内室','keeper','新线索','crypt')
  assert started.wait(5)
  p.wait_for_timeout(400)
  prog1=p.inner_text('#progress23')
  assert re.search(r'正在载入场景… \d+%', prog1), prog1
  p.wait_for_timeout(600)
  prog2=p.inner_text('#progress23')
  print('progress',prog1,'->',prog2,flush=True)
  p.screenshot(path=str(out/'loading.png'))
  busy=p.evaluate("""()=>[el('sceneLabel').innerText,el('desc').innerText,el('targets').innerText,el('plane').inert,el('drop14').hidden]""")
  print('transition',busy,flush=True)
  assert '内室说明' not in busy[1] and '旧门' not in busy[2] and busy[3]
  p.locator('#targets').get_by_text('新线索',exact=True).wait_for()
  assert p.inner_text('#desc')=='内室说明' and p.input_value('#sendtext')=='尚未发出的行动'
  assert p.evaluate("el('bg').naturalWidth>0&&!el('plane').inert&&el('send').lastElementChild.disabled")
  assert '请重选目标' in p.inner_text('#targets')
  p.locator('#targets').get_by_text('新线索',exact=True).click()
  assert '请重选目标' not in p.inner_text('#targets')
  assert p.input_value('#sendtext')=='尚未发出的行动' and p.locator('#send button:last-child').is_enabled()
  print('cold ms',round((time.monotonic()-start)*1000),'bytes',sizes,flush=True)
  p.screenshot(path=str(out/'ready.png'))
  show('前厅','crypt','旧门','crypt')
  p.locator('#targets').get_by_text('旧门',exact=True).wait_for()
  p.evaluate("assetCacheClear()")
  started.clear()
  show('内室','keeper','新线索','crypt')
  assert started.wait(5)
  show('前厅','crypt','旧门','crypt')
  p.wait_for_timeout(5500)
  assert p.inner_text('#desc')=='前厅说明' and '旧门' in p.inner_text('#targets')
  assert not errors,errors
  print('PASS late response discarded')
  br.close()
finally:
 proc.terminate();proc.wait(timeout=5)
 proxy.shutdown();proxy.server_close();thread.join()
 temp.cleanup()
