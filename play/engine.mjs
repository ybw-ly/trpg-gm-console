import {schedules} from './schedules.mjs'
import {clockView,tick,canSeeEvent} from './clock.mjs'
import {inventory} from './inventory.mjs'
import {atlas} from './atlas.mjs'
import {randomInt,randomUUID} from 'node:crypto'
import {check,int,systems,rulebooks,rulebookList} from '../rules.mjs'
import {moduleDocFromRead} from './module-doc.mjs'
import coc from '../coc-01/coc.js'
const sides=[4,6,8,10,12,20,100]
function withAvatar(scene,name){
 const list=scene.objects||[]
 const existing=list.find(o=>o.kind==='avatar'&&o.player===name)
 if(existing){
  if(existing.on)return scene
  return {...scene,objects:list.map(o=>o===existing?{...o,on:true}:o)}
 }
 if(list.length>=20){
  const i=list.findIndex(o=>o.kind==='avatar')
  if(i<0)return scene
  return withAvatar({...scene,objects:list.filter((_,k)=>k!==i)},name)
 }
 const n=list.filter(o=>o.kind==='avatar').length
 const x=14+(n%4)*17,y=78-Math.floor(n/4)*24
 return {...scene,objects:[...list,{id:'avatar:'+name,kind:'avatar',player:name,name:name+'的头像',x,y,h:24,on:true}]}
}
export function toss(b,onStress=()=>{}){
 if(b.type==='mother'){
  check(int(b.base,1,100)&&[0,10,15,20].includes(b.training)&&int(b.edge,-1,1))
  const target=b.base+b.training, rolls=[randomInt(100)]
  if(b.edge)rolls.push(randomInt(100))
  const win=v=>v===0||(v<target&&v<90)
  const rank=v=>(win(v)?(v%11===0?3:2):(v%11===0?0:1))
  const n=rolls.slice().sort((x,y)=>b.edge*(rank(y)-rank(x)||x-y))[0]
  if(!win(n))onStress()
  const result=['关键失败 · 压力 +1，需惊恐检定','失败 · 压力 +1','成功','关键成功'][rank(n)]
  return '母舰 · 目标 < '+target+'　'+rolls.map(x=>String(x).padStart(2,'0')).join(' / ')+' → '+String(n).padStart(2,'0')+'　'+result
 }
 if(b.type==='coc'){
  check(int(b.bonus,-2,2)&&int(b.skill,1,99)&&int(b.level,0,2))
  const p=coc.percent(randomInt(10),Array.from({length:1+Math.abs(b.bonus)},()=>randomInt(10)),b.bonus)
  const g=coc.grade(p.result,b.skill,b.level)
  return 'COC '+b.skill+'　个位 '+p.unit+' · 十位 '+p.tens.map(n=>n+'0').join('/')+'　→ '+p.result+'　'+g.rank+' · '+(g.ok?'通过':'未达标')+' · 目标 ≤ '+g.target
 }
 if(b.type==='dnd'){
  check(int(b.mod,-50,50)&&int(b.dc,1,40)&&int(b.edge,-1,1),'D&D 数值无效')
  const rolls=[randomInt(1,21)];if(b.edge)rolls.push(randomInt(1,21))
  const n=b.edge>0?Math.max(...rolls):b.edge<0?Math.min(...rolls):rolls[0]
  const total=n+b.mod
  const res=n===20?'大成功':n===1?'大失败':total>=b.dc?'成功':'失败'
  return 'D&D · 1D20 '+(b.mod>=0?'+ '+b.mod:'− '+(-b.mod))+' vs DC '+b.dc+(b.edge?' · '+(b.edge>0?'优势':'劣势'):'')+'　〔'+rolls.join(' / ')+'〕 → '+n+' = '+total+'　'+res
 }
 if(b.type==='daggerheart'){
  check(int(b.mod,-20,20)&&int(b.dc,1,50),'匕首之心数值无效')
  const hope=randomInt(1,13),fear=randomInt(1,13),total=hope+fear+b.mod
  const res=hope===fear?'大成功 · 获得 1 希望':total>=b.dc?(hope>fear?'成功 · 获得 1 希望':'成功 · 获得 1 恐惧'):(hope>fear?'失败 · 获得 1 希望':'失败 · 获得 1 恐惧')
  return '匕首之心 · 希望 '+hope+' + 恐惧 '+fear+' '+(b.mod>=0?'+ '+b.mod:'− '+(-b.mod))+' = '+total+' vs 难度 '+b.dc+'　'+res
 }
 if(b.type==='insane'){
  check(int(b.mod,-20,20)&&int(b.target,2,20),'inSANe 数值无效')
  const d1=randomInt(1,7),d2=randomInt(1,7),total=d1+d2+b.mod
  return 'inSANe · 2D6 '+(b.mod>=0?'+ '+b.mod:'− '+(-b.mod))+'　〔'+d1+' + '+d2+'〕 = '+total+' vs 目标 '+b.target+'　'+(total>=b.target?'成功':'失败')
 }
 check(b.type==='free'&&Array.isArray(b.pool)&&int(b.pool.length,1,40)&&b.pool.every(v=>sides.includes(v))&&int(b.mod,-999,999),'骰池需 1–40 颗，修正范围 ±999')
 const values=b.pool.slice().sort((a,b)=>a-b).map(n=>randomInt(1,n+1))
 const expr=sides.filter(n=>b.pool.includes(n)).map(n=>b.pool.filter(m=>m===n).length+'D'+n).join(' + ')+(b.mod>0?' + '+b.mod:b.mod<0?' − '+(-b.mod):'')
 return expr+'　〔'+values.join(' · ')+'〕 = '+(values.reduce((a,x)=>a+x,0)+b.mod)
}
export function stageService(read,write,lib,db,seats,onlineNames,partyState,restoreParty,setMusic,onSystem=null,initialSystem=''){
 function refreshModuleDoc(){try{write('module-doc',moduleDocFromRead(read))}catch(e){}}
 let maps=atlas(read,write,()=>refreshModuleDoc())
 const init={rev:1,title:'沉潮修道院 · 日轮门',text:'潮水漫过门槛。日轮门后传来三声轻叩。',bg:'crypt',objects:[{id:'keeper',name:'守灯人',x:39,y:52,h:79,on:false}],note:'若调查员出示铜钥匙，守灯人会指向右侧暗道。'}
 let table=read('theatre')||{scenes:[init],at:0,revision:1,events:[]}
 if(!table.rulebookId&&table.system)table={...table,rulebookId:table.system}
 if(!table.system&&initialSystem&&Object.hasOwn(systems,initialSystem))table={...table,system:initialSystem,rulebookId:table.rulebookId||initialSystem}
 if(!table.rulebookId&&table.system)table={...table,rulebookId:table.system}
 if(table.rulebookId!==read('theatre')?.rulebookId||table.system!==read('theatre')?.system)write('theatre',table)
 function commit(next){const changed=next.scenes!==table.scenes||next.system!==table.system||next.rulebookId!==table.rulebookId;write('theatre',next);table=next;if(changed)refreshModuleDoc()}
 refreshModuleDoc()
 db.exec('CREATE TABLE IF NOT EXISTS session_log(seq INTEGER PRIMARY KEY,kind TEXT,name TEXT,msg TEXT,hidden INTEGER,stamp TEXT);CREATE TABLE IF NOT EXISTS checkpoints(id INTEGER PRIMARY KEY,label TEXT,stamp TEXT,doc TEXT);CREATE TABLE IF NOT EXISTS voice_clips(id TEXT PRIMARY KEY,mime TEXT,bytes INTEGER,created TEXT,owner TEXT,body BLOB)')
 const stamp=()=>new Date().toLocaleString('sv-SE',{hour12:false})
 const log=(kind,name,msg,hidden=false,time=stamp())=>db.prepare('INSERT INTO session_log(kind,name,msg,hidden,stamp) VALUES(?,?,?,?,?)').run(kind,name,msg,Number(hidden),time)
 if(!db.prepare('SELECT 1 FROM session_log LIMIT 1').get()){
  for(const e of table.events.slice().reverse())log('发言',e.name,e.text,e.hidden,e.time)
  log('放映','开场',(table.live||table.scenes[table.at]).title)
 }
 db.exec('CREATE TABLE IF NOT EXISTS log_readers(seq INTEGER,seat TEXT,PRIMARY KEY(seq,seat))')
 const visibleTo='(hidden<=? OR EXISTS(SELECT 1 FROM log_readers r WHERE r.seq=session_log.seq AND r.seat=?))'
 const latest=(admin,user)=>db.prepare('SELECT max(seq) AS n FROM session_log WHERE '+visibleTo).get(+admin,user.id||'').n
 function addressed(kind,name,msg,recipients){
  const row=log(kind,name,msg,true)
  for(const p of recipients)db.prepare('INSERT INTO log_readers VALUES(?,?)').run(row.lastInsertRowid,p.id)
 }
 const listSaves=()=>db.prepare('SELECT id,label,stamp FROM checkpoints ORDER BY id DESC LIMIT 50').all()
 function save(label){
  db.prepare('INSERT INTO checkpoints(label,stamp,doc) VALUES(?,?,?)').run(label,stamp(),JSON.stringify({table,map:maps.view(true),events:read('events-list')||null,...partyState()}))
 }
 function record(name,text,hidden=false,stress=false,kind='发言',host=false,requests=table.requests,meta={}){
 const pressure={...table.pressure}
 if(stress)pressure[name]=(Object.hasOwn(pressure,name)?pressure[name]:0)+1
 const events=[{...meta,name,text,hidden,host,kind,time:new Date().toTimeString().slice(0,5)},...table.events.map(e=>meta.resolves&&e.action===meta.resolves?{...e,resolved:true}:e)].slice(0,180)
 commit({...table,requests,events,pressure,pin:host&&kind==='发言'&&!hidden?text:table.pin})
 if(meta.reader)addressed(kind,name,text,[{id:meta.reader}]);else log(kind,name,text,hidden)
 wake20(hidden||meta.reader?seats().filter(p=>p.id===meta.reader):seats())
 }
 const splits=new Map(),pending=new Map(),sounds=new Map()
 const admin20={}, signals20=new WeakMap()
 function channel20(owner){
  if(!signals20.has(owner))signals20.set(owner,{n:0,waiting:new Set()})
  return signals20.get(owner)
 }
 function pulse20(owner){
  const c=channel20(owner)
  c.n++
  for(const wake of [...c.waiting])wake()
 }
 function wake20(players){
  pulse20(admin20)
  for(const player of players)pulse20(player)
 }
 function wait20(owner,b,reply,res){
  const c=channel20(owner)
  if(b.cursor!==c.n)return reply({cursor:c.n})
  if(c.waiting.size>=3)return reply({error:'同步窗口已满'},429)
  function clean(){
   clearTimeout(timer)
   c.waiting.delete(wake)
   res.off('close',clean)
  }
  function wake(){
   clean()
   if(!res.destroyed&&!res.writableEnded)reply({cursor:c.n})
  }
  const timer=setTimeout(wake,12000)
  res.once('close',clean)
  c.waiting.add(wake)
 }
 let reports18=new WeakMap()
 let flash=null,serial=0
 // Notify only the seats whose current audio may have changed.
 route.audioChanged=allowed=>{for(const p of seats())if(allowed(p))pulse20(p)}
 return route
 function route(path,b,admin,u,reply,res,slides){
 if(path==='/pulse20')return wait20(admin?admin20:u,b,reply,res)
 const members=seats()
 for(const [key,sound] of sounds)if(sound.expires<Date.now())sounds.delete(key)
 const hears=fx=>admin||fx.ids.has(u.id)&&(!fx.scene||!splits.get(u)?.lens)
 if(path==='/flash16'){
  if(b.op==='seen'||b.op==='reply'){
   check(!admin&&flash&&flash.key===b.key&&flash.ids.has(u.id),'展示已结束或无权查看')
   if(b.op==='reply'){
    check(typeof b.text==='string'&&b.text.trim()&&b.text.length<=100,'回复限 1–100 字')
    check(!u.flashAt||Date.now()-u.flashAt>500,'请稍候')
    u.flashAt=Date.now()
    record(u.name,'【展示回复】'+b.text.trim(),true,false,'展示回复',false,table.requests,{reader:u.id})
    flash.replies.add(u.id)
   }else if(!flash.seen.has(u.id)){
    flash.seen.add(u.id)
    pulse20(admin20)
   }
   return reply({})
  }
  if(b.op==='image'){
   check(flash&&flash.key===b.key&&flash.ids.has(u.id),'展示已结束或无权查看')
   return lib.load(flash.id,res)
  }
  check(admin,'仅主持人管理临时展示')
  const prefs=read('quick16')||{stars:[],recent:[]}
  function shelf17(){
   return prefs.stars.map(id=>lib.get(id)).filter(x=>x&&!x.archived&&x.mime.startsWith('image/')).slice(0,4)
    .map(({id,name})=>({id,name,thumb:read('thumb17-'+id)||null}))
  }
  if(b.op==='shelf')return reply(shelf17())
  if(b.op==='list')return reply({...prefs,items:lib.list().filter(x=>!x.archived&&x.mime.startsWith('image/'))})
  if(b.op==='hide'){
   check(flash&&flash.key===b.key,'展示已变化，请刷新')
   const previous=flash.ids
   flash=null
   for(const p of members)if(previous.has(p.id))pulse20(p)
   return reply({})
  }
  const x=typeof b.id==='string'&&lib.get(b.id)
  check(x&&!x.archived&&x.mime.startsWith('image/'),'请选择本团有效图片')
  if(b.op==='star'){
   if(b.thumb!=null){
    check(typeof b.thumb==='string'&&b.thumb.length<=30000&&/^data:image\/png;base64,iVBORw0KGgo[A-Za-z0-9+/]+={0,2}$/.test(b.thumb),'缩略图无效')
    write('thumb17-'+x.id,b.thumb)
   }
   prefs.stars=prefs.stars.includes(x.id)?prefs.stars.filter(k=>k!==x.id):[x.id,...prefs.stars]
   write('quick16',prefs)
   return reply({...prefs,shelf:shelf17()})
  }
  check(b.op==='show'&&(flash?.key||null)===b.key,'展示已变化，请重开')
  const viewers=members.filter(p=>onlineNames().includes(p.name)&&(b.all===true||p.name===b.player))
  check(viewers.length&&(b.all===true||viewers.length===1),'请选择在线接收人')
  prefs.recent=[x.id,...prefs.recent.filter(k=>k!==x.id)].slice(0,20)
  write('quick16',prefs)
  const previous=flash?.ids
  flash={replies:new Set(),seen:new Set(),key:randomUUID(),id:x.id,name:x.name,ids:new Set(viewers.map(p=>p.id)),target:b.all===true?'全团在线 · '+viewers.length+' 人':viewers[0].name}
  for(const p of members)if(previous?.has(p.id)||flash.ids.has(p.id))pulse20(p)
  log('临时展示','主持人',flash.target+' · '+x.name,true)
  return reply({})
 }
 if(path==='/effect'){
  const fx=sounds.get(b.key)
  check(fx&&hears(fx),'音效已失效或不属于该席位')
  return lib.load(fx.id,res)
 }
 for(const old of splits.keys())if(!members.includes(old))splits.delete(old)
 const target=admin&&b.audience?members.find(x=>x.name===b.audience):null
 if(admin&&b.audience&&!target&&path!=='/desk')throw Error('该席位已离开，请重选')
 const fields=['力量','速度','智力','战斗','理智','恐惧','身体']
 const card=!admin&&table.system==='mother'?table.crew?.[u.id]:undefined
 if(path==='/crew'){
  check(!admin&&table.system==='mother'&&members.includes(u)&&!b.audience&&!b.player,'仅可保存本席位的乘组卡')
  check(b.version===(card?.version??null),'人物卡已更新，请取消后重开')
  const {scores,memo}=b
  check(Array.isArray(scores)&&scores.length===fields.length&&scores.every(x=>x===null||int(x,1,100)),'请填写 1 到 100 的整数，或留空')
  check(typeof memo==='string'&&memo.length<=400,'私人手记限 400 字')
  const {field=0,training=0,edge=0}=b
  check(int(field,0,fields.length-1)&&[0,10,15,20].includes(training)&&int(edge,-1,1),'请重新选择检定参数')
  const updated={scores,memo,field,training,edge,version:randomUUID()}
  commit({...table,crew:{...table.crew,[u.id]:updated}})
  return reply(updated)
 }
 const person=admin?target:u
 const branch=splits.get(person)
 const main=table.live||table.scenes[table.at]
 const scene=branch?.lens?.scene||main
 const mapFor=branch?.map||maps
 function separate(){
  if(branch)return branch
  const {rev,...map}=maps.view(true)
  return {map:atlas(()=>({rev,map}),()=>{}),serial:++serial}
 }
 if(path==='/regroup'){
  check(admin&&target&&branch,'请选择已分队的玩家')
  if(b.onlyLens){delete branch.lens;branch.serial=++serial}
  else splits.delete(target)
  log('移动','主持人',target.name+(b.onlyLens?' · 恢复公共镜头':' · 归队并同步主队地图'),true)
  return reply({})
 }
 const {note,objects,node,...rest}=scene
 const inv=inventory({members,splits,maps,table,main,pending,commit,addressed,admin,u})
 const visible=inv.project(scene,branch?.lens?.at??table.at)
 function popAvatar(){
  if(branch?.lens){
   const cur=branch.lens.scene,next=withAvatar(cur,u.name)
   if(next===cur)return false
   branch.lens.scene=next;branch.serial=++serial
   return true
  }
  const next=withAvatar(main,u.name)
  if(next===main)return false
  const scenes=table.scenes.map((s,i)=>i===table.at&&JSON.stringify(s)===JSON.stringify(main)?next:s)
  commit({...table,scenes,...table.live?{live:next}:{},revision:table.revision+1,liveRev:(table.liveRev??table.revision)+1})
  return true
 }
 if(path==='/inventory'){inv.act(b);return reply({})}
 if(['/library','/storeFile','/editFile','/readFile','/atlasSnapshot'].includes(path)){
  check(admin,'仅 DM 可管理团素材')
  if(path==='/library')return reply({items:lib.list(),kinds:lib.kinds})
  if(path==='/storeFile')return reply(lib.put(b))
  if(path==='/editFile')return reply(lib.edit(b))
  if(path==='/readFile')return lib.load(b.id,res)
  const map=maps.view(true)
  return reply(lib.put({name:map.title+'.map.json',kind:'地图',tags:'探索存档',src:'data:application/json;base64,'+Buffer.from(JSON.stringify(map)).toString('base64')}))
 }
 if(path==='/system'){
  check(admin,'仅主持人可设置规则')
  check(typeof b.system==='string'&&Object.hasOwn(systems,b.system),'请选择有效规则')
  commit({...table,system:b.system,rulebookId:b.system})
  if(onSystem)onSystem(b.system)
  return reply({system:b.system,rulebook:rulebooks[b.system]||null})
 }
 if(path==='/moduleDoc'){
  check(admin,'仅主持人可读取模组文档')
  refreshModuleDoc()
  return reply(read('module-doc')||{format:'lantern-module.v1'})
 }
 if(path==='/compositions'){
  check(admin,'仅主持人可管理素材组合')
  const list=read('compositions')||[]
  if(b.op==='list')return reply({items:list})
  if(b.op==='save'){
   const it=b.item||{}
   const name=String(it.name||'').trim().slice(0,60);check(name,'组合需要名称')
   const kind=String(it.kind||'背景').slice(0,20)
   const cv=it.canvas||{};check(int(cv.w,16,4096)&&int(cv.h,16,4096),'画布尺寸无效')
   const layers=Array.isArray(it.layers)?it.layers.slice(0,60):[]
   check(layers.every(l=>l&&typeof l.assetId==='string'&&l.assetId&&Number.isFinite(+l.x)&&Number.isFinite(+l.y)&&Number.isFinite(+l.w)&&+l.w>0&&+l.w<=5),'图层数据无效')
   const id=typeof it.id==='string'&&it.id?it.id:randomUUID()
   const item={id,name,kind,canvas:{w:cv.w,h:cv.h,bg:String(cv.bg||'#0e1518').slice(0,20),transparent:!!cv.transparent},layers:layers.map(l=>({assetId:l.assetId,name:String(l.name||'').slice(0,80),x:+l.x,y:+l.y,w:+l.w,opacity:l.opacity==null?1:Math.max(0,Math.min(1,+l.opacity)),flip:!!l.flip})),renderedAssetId:typeof it.renderedAssetId==='string'?it.renderedAssetId:'',updated:stamp()}
   const next=[item,...list.filter(c=>c.id!==id)]
   write('compositions',next);refreshModuleDoc();return reply({items:next,item})
  }
  if(b.op==='remove'){
   check(typeof b.id==='string'&&b.id,'缺少组合 id')
   const next=list.filter(c=>c.id!==b.id);write('compositions',next);refreshModuleDoc();return reply({items:next})
  }
  check(false,'未知操作')
 }
 if(path==='/challenge'){
  const list=table.requests||[]
  if(b.op==='roll'){
   const task=list.find(t=>t.id===b.id&&t.player===u.name&&(!t.owner14||t.owner14===u.id))
   check(!admin&&task&&!task.result,'这项检定已处理、已撤销或不属于你')
   let stress=false
   const result=(task.stat15?'【'+task.stat15+'】':'')+toss(task.spec,()=>{stress=table.system==='mother'})
   const requests=list.map(t=>t===task?{...t,result}:t)
   record(u.name,(task.origin||'')+'【'+task.label+'】'+result,task.hidden,stress,'掷骰',false,requests,{resolves:task.action})
   return reply({done:true})
  }
  check(admin,'仅主持人管理检定')
  if(b.op==='cancel'){
   const item=list.find(x=>x.id===b.id&&!x.result)
   check(item,'请刷新待投列表')
   record('主持人','已撤销 · '+(item.origin||'')+item.player+' · '+item.label,item.hidden,false,'检定',true,list.filter(t=>t!==item))
   if(item.hidden)for(const p of members)if(item.player===p.name&&(!item.owner14||item.owner14===p.id))pulse20(p)
  }else if(b.op==='clear'){
   commit({...table,requests:list.filter(x=>!x.result)})
  }else{
   check(b.op==='ask'&&typeof b.label==='string'&&b.label.trim()&&b.label.length<=60,'请填写检定目的')
   const source=b.action&&table.events.find(e=>e.action===b.action&&e.kind==='行动')
   if(b.action){
    check(source&&!source.resolved&&!list.some(x=>x.action===b.action),'行动已处理或已过期')
    check(!b.all&&source.name===b.player&&members.some(p=>p.id===source.owner14&&p.name===b.player),'只能向原行动席位发起检定')
   }
   const targets=onlineNames().filter(n=>b.all===true||b.player===n)
   check(targets.length&&targets.length+list.filter(t=>!t.result).length<=50,'请选择在线玩家，最多同时等待 50 次检定')
   const {type,base,training,edge,skill,level,bonus,pool,mod,stat}=b.spec||{}
   const useCard=stat!==undefined
   if(useCard)check(type==='mother'&&table.system==='mother'&&int(stat,0,fields.length-1),'请选择有效乘组卡属性')
   let spec,summary
   if(type==='mother'){
    check((useCard||int(base,1,100))&&[0,10,15,20].includes(training)&&int(edge,-1,1),'母舰数值无效')
    spec={type,base,training,edge}
    const edgeName=['劣势','标准','优势'][edge+1]
    summary=useCard?'乘组卡 · '+fields[stat]+' + '+training+' · '+edgeName:'母舰 · '+base+' + '+training+' · 目标 < '+(base+training)+' · '+edgeName
   }else if(type==='coc'){
    check(int(skill,1,99)&&int(level,0,2)&&int(bonus,-2,2),'COC 数值无效')
    spec={type,skill,level,bonus};summary='COC · 技能 '+skill+' · '+['普通','困难','极难'][level]+' · '+(bonus===0?'标准':bonus>0?'奖励 '+bonus:'惩罚 '+(-bonus))
   }else if(type==='dnd'){
    check(int(b.mod,-50,50)&&int(b.dc,1,40)&&int(b.edge,-1,1),'D&D 数值无效')
    spec={type,mod:b.mod,dc:b.dc,edge:b.edge};summary='D&D · 1D20 '+(b.mod>=0?'+ '+b.mod:'− '+(-b.mod))+' vs DC '+b.dc+(b.edge?' · '+(b.edge>0?'优势':'劣势'):'')
   }else if(type==='daggerheart'){
    check(int(b.mod,-20,20)&&int(b.dc,1,50),'匕首之心数值无效')
    spec={type,mod:b.mod,dc:b.dc};summary='匕首之心 · 希望D12 + 恐惧D12 '+(b.mod>=0?'+ '+b.mod:'− '+(-b.mod))+' vs 难度 '+b.dc
   }else if(type==='insane'){
    check(int(b.mod,-20,20)&&int(b.target,2,20),'inSANe 数值无效')
    spec={type,mod:b.mod,target:b.target};summary='inSANe · 2D6 '+(b.mod>=0?'+ '+b.mod:'− '+(-b.mod))+' vs 目标 '+b.target
   }else{
    check(type==='free'&&Array.isArray(pool)&&int(pool.length,1,40)&&pool.every(x=>sides.includes(x))&&int(mod,-999,999),'请配置 1–40 颗骰子')
    spec={type,pool,mod};summary=sides.filter(x=>pool.includes(x)).map(x=>pool.filter(y=>x===y).length+'D'+x).join(' + ')+(mod?' '+(mod>0?'+ ':'− ')+Math.abs(mod):'')
   }
   const hidden=b.hidden===true||!!source?.hidden
   const link=source?{action:source.action,owner14:source.owner14,origin:source.text+' · '}:{}
   const tasks=targets.map(player=>{
    const task={...link,player,id:randomUUID(),label:b.label.trim(),spec,summary,hidden}
    if(useCard){
     const seat=members.find(m=>m.name===player)
     const score=seat&&table.crew?.[seat.id]?.scores?.[stat]
     check(int(score,1,100),player+' 尚未填写「'+fields[stat]+'」，请先保存乘组卡或改用手填。')
     task.spec={type,base:score,training,edge}
     task.owner14=seat.id
     task.stat15=fields[stat]
     task.detail15=summary+' · '+score+' + '+training+' · 目标 < '+(score+training)+'（发起时锁定）'
    }
    return task
   })
   commit({...table,requests:[...tasks,...list.filter(t=>!t.result),...list.filter(t=>t.result).slice(0,30)]})
   for(const p of members)if(targets.includes(p.name))pulse20(p)
   log('检定','主持人',targets.join('、')+' · '+(link.origin||'')+b.label.trim()+' · '+summary,hidden)
  }
  return reply({})
 }
 if(path==='/moduleEvent'){
  check(admin,'仅主持人管理模组事件')
  const doc=read('events-list')||{items:[],revision:1}
  const items=[...(doc.items||[])]
  if(b.op==='reset'){
   items.forEach(x=>{x.done=false})
   const next={...doc,items,revision:(doc.revision||1)+1}
   write('events-list',next);refreshModuleDoc()
   return reply(next)
  }
  if(b.op==='add'){
   const title=String(b.title||'').trim().slice(0,60),when=String(b.when||'').trim().slice(0,60),text=String(b.text||'').trim().slice(0,400)
   check(title||text,'标题或说明至少填一项')
   check(typeof b.kind==='string'&&['natural','trigger'].includes(b.kind),'事件类别无效')
   check(items.length<40,'模组事件最多 40 条')
   const max=items.reduce((m,x)=>{const n=+(/^EV-(\d+)$/.exec(x.id)?.[1]||0);return Math.max(m,n)},0)
   items.push({id:'EV-'+(max+1),kind:b.kind,title:title||text.slice(0,20),when,text,done:false})
   const next={...doc,items,revision:(doc.revision||1)+1}
   write('events-list',next);refreshModuleDoc()
   return reply(next)
  }
  const i=items.findIndex(x=>x.id===b.id)
  check(i>=0,'没有此模组事件')
  if(b.op==='remove'){
   items.splice(i,1)
   const next={...doc,items,revision:(doc.revision||1)+1}
   write('events-list',next);refreshModuleDoc()
   return reply(next)
  }
  const it=items[i]
  if(b.op==='edit'){
   const title=String(b.title??it.title??'').trim().slice(0,60),when=String(b.when??it.when??'').trim().slice(0,60),text=String(b.text??it.text??'').trim().slice(0,400)
   const kind=b.kind??it.kind
   check(title||text,'标题或说明至少填一项')
   check(['natural','trigger'].includes(kind),'事件类别无效')
   items[i]={...it,kind,title:title||text.slice(0,20),when,text}
   const next={...doc,items,revision:(doc.revision||1)+1}
   write('events-list',next);refreshModuleDoc()
   return reply(next)
  }
  if(b.op==='toggle')it.done=!it.done
  else if(b.op==='done')it.done=true
  else if(b.op==='undone')it.done=false
  else if(b.op==='fire'){
   const txt=[it.title,it.when&&('（'+it.when+'）'),it.text].filter(Boolean).join(' ').slice(0,600)
   check(txt,'事件没有可发布的正文')
   addressed('事件','模组事件',txt,members)
   commit({...table,events:[{kind:'事件',name:'模组事件',text:txt,hidden:false,time:new Date().toTimeString().slice(0,5)},...table.events].slice(0,180)})
   it.done=true
  }
  else check(false,'未知操作')
  const next={...doc,items,revision:(doc.revision||1)+1}
  write('events-list',next);refreshModuleDoc()
  return reply(next)
 }
 if(path==='/schedule'){
  check(admin,'仅主持人管理日程')
  const perform=()=>schedules({db,read,write,table,lib,members,b,log,splits,addressed})
  if(['list','save','copy','remove'].includes(b.op))return reply(perform())
  const prev=table
  db.exec('BEGIN IMMEDIATE')
  try{commit(perform());db.exec('COMMIT')}
  catch(err){db.exec('ROLLBACK');table=prev;throw err}
  return reply(clockView(table,true,u))
 }
 if(path==='/clock'){
  check(admin,'仅主持人管理游戏时间')
  const prev=table
  db.exec('BEGIN IMMEDIATE')
  let cue
  const hits=[]
  function effect(e,people){hits.push({id:e.fx,name:e.fxName,scene:e.scope==='scene',ids:new Set(people.map(p=>p.id))})}
  try{
   commit(tick(table,b,members,log,addressed,splits,lib,(id,viewers)=>{cue={id,viewers,privateLens:p=>!!splits.get(p)?.lens}},effect))
   db.exec('COMMIT')
  }catch(err){db.exec('ROLLBACK');table=prev;throw err}
  for(const hit of hits)sounds.set(randomUUID(),{...hit,expires:Date.now()+12000})
  if(cue)setMusic(cue)
  if(table.clock?.now!==prev.clock?.now)wake20(members)
  return reply(clockView(table,true,u))
 }
 if(path==='/history'){
  const before=int(b.before,1,Number.MAX_SAFE_INTEGER)?b.before:Number.MAX_SAFE_INTEGER
  return reply(db.prepare('SELECT * FROM session_log WHERE '+visibleTo+' AND seq<? ORDER BY seq DESC LIMIT 250').all(+admin,u.id||'',before).map(r=>admin?r:{...r,hidden:0}))
 }
 if(path==='/checkpoint'){
  check(admin,'仅 DM 管理存档')
  if(b.op==='save'){check(typeof b.label==='string'&&b.label.trim()&&b.label.length<=48,'存档名需 1–48 字');save(b.label.trim())}
  if(b.op==='restore'){
   const row=db.prepare('SELECT * FROM checkpoints WHERE id=?').get(b.id)
   check(row&&b.rev===table.revision,'存档不存在或桌面已更新')
   const v=JSON.parse(row.doc),prev=table,oldMap=maps.view(true)
   db.exec('BEGIN IMMEDIATE')
   try{
    save('自动备份 · 读档前')
    maps.update({action:'import',map:v.map,rev:oldMap.rev},true)
    commit({...v.table,clock:{...(v.table.clock||{now:0,pending:[]}),version:randomUUID()},crew:Object.fromEntries(Object.entries(v.table.crew||{}).map(([id,c])=>[id,{...c,version:randomUUID()}])),requests:(v.table.requests||[]).map(t=>({...t,id:randomUUID()})),revision:prev.revision+1,liveRev:(prev.liveRev??prev.revision)+1})
    write('public-team',v.team);write('skin',v.theme)
    if(v.events){write('events-list',v.events);refreshModuleDoc()}
    log('读档','主持人',row.label+' · '+(table.live||table.scenes[table.at]).title)
    db.exec('COMMIT')
   }catch(err){db.exec('ROLLBACK');table=prev;maps=atlas(read,write);throw err}
   reports18=new WeakMap();flash=null;sounds.clear();pending.clear();splits.clear();restoreParty(v)
  }
  return reply(listSaves())
 }
 if(path==='/director'){
  check(admin&&b.rev===table.revision,'请刷新导演台')
  const n=maps.view(true).nodes.find(n=>n.id===b.id)
  check(n&&typeof b.note==='string'&&b.note.length<=500,'请选择地点，状态限 500 字')
  const notes={...table.notes,[b.id]:b.note}
  commit({...table,notes,liveRev:table.liveRev??table.revision,revision:table.revision+1})
  return reply({})
 }
 if(path==='/atlas'){
  check(admin,'地图由主持人管理')
  check(b.action!=='import'||!target&&!splits.size,'请先归队再导入地图')
  const prev=mapFor.view(true)
  const entry=target?separate():null
  const next=(entry?.map||maps).update(b,admin)
  if(entry)splits.set(target,entry)
  const name=id=>next.nodes.find(n=>n.id===id)?.name
  if(b.action==='move'){
   const txt=[prev.current,...(b.route??[b.id])].map(name).join(' → ')
   if(splits.size)addressed('移动',target?.name||'主队',txt,target?[target]:members.filter(p=>!splits.has(p)))
   else log('移动','主队',txt)
  }
  else if(b.action==='import'){
   commit({...table,notes:{},rooms:{},liveRev:table.liveRev??table.revision,revision:table.revision+1})
   log('地图','主持人','载入 '+next.title,true)
  }else log('地图','主持人',(b.action==='cover'?'覆雾 · ':'揭示 · ')+name(b.id),true)
  return reply(next)
 }
 if(path==='/desk'){
 const data={cursor20:channel20(admin?admin20:u).n,atlas:mapFor.view(admin),scene:admin?scene:{...rest,afterTake:undefined,text:inv.caption(scene,branch?.lens?.at??table.at),objects:visible},clock:clockView(table,admin,u),events:table.events.filter(e=>canSeeEvent(e,admin,u)).map(({reader,readers,owner14,resolved,...e})=>admin?{...e,resolved}:e),at:branch?.lens?.at??table.at,rev:admin?table.revision:(branch?.lens?'seat-'+branch.serial:(table.liveRev??table.revision))}
 if(!admin&&b.report18){
  const a=b.report18,str=(v,n=100)=>typeof v==='string'?v.slice(0,n):''
  reports18.set(u,{time:Date.now(),screen:str(a.screen,8192),key:str(a.key),track:str(a.track),state:str(a.state,20),fx:str(a.fx,150),seconds:Number.isFinite(a.seconds)?Math.floor(a.seconds):0,vol:Number.isFinite(a.vol)?Math.round(a.vol):0})
 }
 if(flash&&(admin||flash.ids.has(u.id)))data.flash=admin?{key:flash.key,name:flash.name,target:flash.target,id:flash.id,count:flash.ids.size,loaded:flash.seen.size,waiting:members.filter(p=>flash.ids.has(p.id)&&!flash.seen.has(p.id)).map(p=>p.name)}:{key:flash.key}
 data.effects=[...sounds].filter(([,s])=>hears(s)).map(([key,s])=>({key,name:s.name}))
 data.inventory=inv.state()
 data.inventory.notice=db.prepare("SELECT name,msg FROM session_log WHERE kind='物品' AND "+visibleTo+" AND seq>coalesce((SELECT max(seq) FROM session_log WHERE kind='读档'),0) ORDER BY seq DESC LIMIT 1").get(+admin,u.id||'')
 data.isApart=!!branch;data.personal=!!branch?.lens
 data.atlas.scope=branch?'seat-'+branch.serial:'group'
 if(admin){
  data.caption=inv.caption(scene,data.at);data.projected=visible;data.audience=target?.name||''
  data.group=main.title
  if(b.monitor===true){
   const atlas18=maps.view(true)
   data.loc18=atlas18.nodes.find(n=>n.id===atlas18.current)?.name
   data.monitor18=members.map(x=>{
    const l=splits.get(x)?.lens,c=l?.scene||main,i=l?.at??table.at,r=reports18.get(x)
    return {name:x.name,replied:!!flash?.replies.has(x.id),scene:c.title,bg:c.bg,objects:inv.project(c,i),text:inv.caption(c,i),flash:flash?.ids.has(x.id)?flash.key:'',report:r&&Date.now()-r.time<6000?{...r,age:Date.now()-r.time}:null,expired:!!r}
   })
  }
  data.people=members.map(x=>{
   const p=splits.get(x),m=(p?.map||maps).view(true)
   return {name:x.name,apart:!!p,place:m.nodes.find(n=>n.id===m.current).name,lens:p?.lens?.scene.title||''}
  })
 }
 data.requests=(table.requests||[]).filter(t=>admin||t.player===u.name&&(!t.owner14||t.owner14===u.id)&&!t.result)
  .map(({spec,owner14,detail15,...r})=>admin?r:{...r,summary:detail15||r.summary})
 data.pin=table.pin||'';data.latest=latest(admin,u)
 if(admin&&b.knownRev!==table.revision){data.scenes=table.scenes;data.rooms=table.rooms||{};data.notes=table.notes||{}}
 if(!admin&&table.system==='mother'){data.card=card||null;data.fields=fields}
 if(admin)data.moduleEvents=read('events-list')||null
 data.pressure=table.pressure||{}
 data.system=table.system
 data.rulebookId=table.rulebookId||table.system||''
 data.rulebook=rulebooks[table.system]||null
 if(admin)data.compositions=read('compositions')||[]
 return reply(data)
 }
 if(path==='/asset'){
 check(typeof b.id==='string'&&(admin||b.id===scene.bg||b.id===scene.track||visible.some(o=>o.kind!=='avatar'&&o.id===b.id)),'该素材未放映')
 if(b.thumb===true){
  check(admin,'仅 DM 可取缩略图')
  return lib.thumb(b.id,res)
 }
 return lib.load(b.id,res)
 }
 if(path==='/voiceFile'){
 check(typeof b.id==='string','语音不存在')
 const clip=db.prepare('SELECT mime,body FROM voice_clips WHERE id=?').get(b.id)
 const ev=table.events.find(e=>e.voice?.id===b.id)
 check(clip&&ev&&canSeeEvent(ev,admin,u),'语音不存在或无权播放')
 res.setHeader('Content-Type',clip.mime);res.setHeader('Content-Length',clip.body.length)
 return res.end(Buffer.from(clip.body))
 }
 if(path==='/toss'||path==='/intent'){
 const clock=path==='/intent'?'textAt':'tossAt'
 check(!u[clock]||Date.now()-u[clock]>450,'请稍候')
 u[clock]=Date.now()
 if(path==='/intent'){check(typeof b.text==='string'&&b.text.trim()&&b.text.length<=120);if(b.object){
   const obj=visible.find(o=>o.id===b.object)
   check(!admin&&obj&&scene.title===b.scene&&b.at===(branch?.lens?.at??table.at),'目标已改变，请重新选择场中物件')
   const action=randomUUID(),hidden=!!splits.size
   const text='#'+action.slice(0,6)+' '+scene.title+' / '+obj.name+' · '+b.text.trim()
   record(u.name,text,hidden,false,'行动',false,table.requests,{action,owner14:u.id,reader:hidden?u.id:undefined})
  }else{popAvatar();record(u.name,b.text,false,false,'发言',admin)}}
 else {
 let stress=false
 let prefix=''
 if(b.field!==undefined){
  check(b.type==='mother'&&card&&b.version===card.version&&int(b.field,0,fields.length-1)&&card.scores[b.field]!==null,'请重新打开乘组卡并选择已填写的属性')
  b.base=card.scores[b.field]
  prefix='【'+fields[b.field]+'】'
 }
 const result=prefix+toss(b,()=>{stress=!admin&&table.system==='mother'})
 record(u.name,result,admin&&b.hidden===true,stress,'掷骰',admin)
 }
 return reply({})
 }
 if(path==='/voice'){
  check(!admin,'仅玩家可以录音发言')
  const m=typeof b.src==='string'&&/^data:(audio\/(?:webm|mp4|ogg));[^,]*;base64,([A-Za-z0-9+/]+=*)$/.exec(b.src)
  check(m,'只接受浏览器录制的 WebM、MP4 或 OGG 语音')
  const buf=Buffer.from(m[2],'base64')
  check(buf.length>=100&&buf.length<=4*1024*1024,'单段语音需小于 4 MB')
  const duration=Number(b.duration)
  check(Number.isFinite(duration)&&duration>0&&duration<=180,'单段语音需在 180 秒以内')
  const id=randomUUID(),prev=table
  db.exec('BEGIN IMMEDIATE')
  try{
   db.prepare('INSERT INTO voice_clips(id,mime,bytes,created,owner,body) VALUES(?,?,?,?,?,?)').run(id,m[1],buf.length,stamp(),u.id,buf)
   popAvatar()
   const hidden=!!branch?.lens,meta={voice:{id,duration:Math.round(duration*10)/10}}
   if(hidden)meta.reader=u.id
   record(u.name,'语音发言 · '+meta.voice.duration+' 秒',hidden,false,'语音',false,table.requests,meta)
   db.exec('COMMIT')
  }catch(err){db.exec('ROLLBACK');table=prev;throw err}
  return reply({id,duration})
 }
 check(admin,'仅主持人可改动场景')
 if(path==='/upload'){
 const src=b.src
 check(typeof src==='string'&&src.length<12582912&&/^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/]+=*$/.test(src),'请使用小于 8 MB 的 PNG、JPG 或 WebP')
 const ext=src.slice(11,src.indexOf(';'))
 return reply(lib.put({src,name:b.name||'场景图片-'+Date.now()+'.'+ext,kind:b.kind||'其他',tags:''}))
 }
 if(path==='/broadcast'||path==='/prepare'){
 check(b.rev===table.revision,'其他窗口已经更新，请刷新')
 const s=b.scene
 check(int(b.at,0,Math.min(1999,table.scenes.length)))
 const valid=id=>typeof id==='string'&&lib.get(id)?.mime.startsWith('image/')
 check(!s.track||(typeof s.track==='string'&&lib.get(s.track)?.mime.startsWith('audio/')),'请选用本团的音频')
 check(valid(s.bg)&&[s.title,s.note,s.text,s.afterTake??""].every(t=>typeof t==='string'&&t.length<=600))
 const okObj=o=>{
  if(!o||typeof o!=='object'||typeof o.id!=='string'||!o.id||typeof o.name!=='string'||!o.name.trim()||o.name.length>60||typeof o.on!=='boolean'||!int(o.x,0,100)||!int(o.y,0,100)||!int(o.h,5,100))return false
  if(o.occlude!==undefined&&typeof o.occlude!=='boolean')return false
  if(o.kind==='avatar')return typeof o.player==='string'&&!!o.player.trim()&&o.player.length<=18
  return valid(o.id)
 }
 check(Array.isArray(s.objects)&&s.objects.length<=20&&s.objects.every(okObj),'每幕最多 20 个变量')
 const scenes=table.scenes.slice();scenes[b.at]=s
 if(path==='/broadcast'){
  for(const p of members)if(flash?.ids.has(p.id)||(!target&&!splits.get(p)?.lens)||target===p)pulse20(p)
  flash=null
 }
 const snapshot={...table,scenes,revision:table.revision+1,live:main,liveRev:table.liveRev??table.revision}
 if(path==='/broadcast'&&target){
  const p=separate()
  p.lens={at:b.at,scene:structuredClone(s)}
  p.serial=++serial
  splits.set(target,p)
  addressed('放映','主持人','仅 '+target.name+' · '+[s.title,inv.caption(s,b.at),...inv.project(s,b.at).map(o=>o.name)].filter(Boolean).join(' · '),[target])
  return reply({rev:table.revision})
 }
 if(path==='/broadcast'){
  if(s.node){
   check(maps.view(true).nodes.some(n=>n.id===s.node),'地图不含此地点，请重新选择关联节点')
   snapshot.rooms={...table.rooms,[s.node]:{at:b.at,scene:s}}
  }
  snapshot.projection=randomUUID();snapshot.at=b.at;snapshot.live=s;snapshot.liveRev++
 }
 commit(snapshot)
 if(path==='/broadcast'){
  const txt=[s.title,inv.caption(s,b.at),...inv.project(s,b.at).map(o=>o.name)].filter(Boolean).join(' · ')
  if([...splits.values()].some(t=>t.lens))addressed('放映','主持人',txt,members.filter(p=>!splits.get(p)?.lens))
  else log('放映','主持人',txt)
 }
 return reply({rev:table.revision})
 }
 throw Error('未知操作')
 }
}
