import {continuity} from './play/continuity.mjs'
import http from 'node:http'
import fs from 'node:fs'
import {randomBytes} from 'node:crypto'
import {check,validate,roll,presets,int,systems,rulebooks} from './rules.mjs'
import {qq,send,connect} from './qq.mjs'
import {DatabaseSync} from 'node:sqlite'
import {randomInt} from 'node:crypto'
import {stageService} from './play/engine.mjs'
const rehearsal=process.argv.includes('--rehearse')
const tour=rehearsal&&process.argv.includes('--v03')
const previewDir=rehearsal&&process.argv.includes('--v23')?'work/v23/':rehearsal&&process.argv.includes('--v22')?'work/v22/':rehearsal&&process.argv.includes('--v21')?'work/v21/':rehearsal&&process.argv.includes('--v20')?'work/v20/':rehearsal&&process.argv.includes('--v19')?'work/v19/':rehearsal&&process.argv.includes('--v18')?'work/v18/':rehearsal&&process.argv.includes('--v17')?'work/v17/':rehearsal&&process.argv.includes('--v161')?'work/v161/':rehearsal&&process.argv.includes('--v16')?'work/v16/':rehearsal&&process.argv.includes('--v15')?'work/v15/':rehearsal&&process.argv.includes('--v141')?'work/v141/':rehearsal&&process.argv.includes('--v14')?'work/v14/':rehearsal&&process.argv.includes('--v131')?'work/v131/':rehearsal&&process.argv.includes('--v13')?'work/v13/':rehearsal&&process.argv.includes('--v12')?'work/v12/':rehearsal&&process.argv.includes('--v112')?'work/v112/':rehearsal&&process.argv.includes('--v111')?'work/v111/':rehearsal&&process.argv.includes('--v11')?'work/v11/':rehearsal&&process.argv.includes('--v101')?'work/v101/':rehearsal&&process.argv.includes('--v10')?'work/v10/':rehearsal&&process.argv.includes('--v092')?'work/v092/':rehearsal&&process.argv.includes('--v091')?'work/v091/':rehearsal&&process.argv.includes('--v09')?'work/v09/':rehearsal&&process.argv.includes('--v081')?'work/v081/':rehearsal&&process.argv.includes('--v08')?'work/v08/':rehearsal&&process.argv.includes('--v071')?'work/v071/':rehearsal&&process.argv.includes('--v07')?'work/v07/':rehearsal&&process.argv.includes('--v061')?'work/v061/':rehearsal&&process.argv.includes('--v06')?'work/v06/':rehearsal&&process.argv.includes('--v051')?'work/v051/':rehearsal&&process.argv.includes('--v05')?'work/v05/':rehearsal&&process.argv.includes('--retest')?'work/retest04/':rehearsal&&process.argv.includes('--v04')?'work/v04preview/':tour?'work/v03preview/':'work/bell/'
const demo=process.argv.includes('--local-show')||rehearsal
import {randomUUID} from 'node:crypto'
import {library} from './play/library.mjs'
const studio=process.argv.includes('--studio')&&!demo
const directory=demo?':memory:':'campaigns/index.sqlite'
if(!demo)fs.mkdirSync('campaigns',{recursive:true})
const catalog=new DatabaseSync(directory)
catalog.exec('CREATE TABLE IF NOT EXISTS units(id TEXT PRIMARY KEY,name TEXT UNIQUE,system TEXT)')
if(!catalog.prepare('PRAGMA table_info(units)').all().some(c=>c.name==='system'))catalog.exec('ALTER TABLE units ADD COLUMN system TEXT')
function inferSystem(u){return u?.system||(String(u?.name||'').startsWith('匕首之心')?'daggerheart':String(u?.name||'').startsWith('龙金之劫')?'dnd':(u?.id==='default'||u?.name==='默认团'||/^\d{2}\b/.test(String(u?.name||'')))?'mother':'')}
function allUnits(){return catalog.prepare('SELECT id,name,system FROM units ORDER BY rowid').all()}
function addUnit(name,system){
 check(typeof name==='string'&&name.trim()&&name.length<=40,'请输入 1–40 字的团名')
 check(typeof system==='string'&&Object.hasOwn(systems,system),'请选择规则')
 name=name.trim()
 check(!allUnits().some(x=>x.name===name)&&name!=='默认团','团名已存在')
 const id=randomUUID()
 catalog.prepare('INSERT INTO units VALUES (?,?,?)').run(id,name,system)
 return {id,name,system}
}
const active=new Map()
function openUnit(unit){
 if(active.has(unit.id))return active.get(unit.id)
 const room=roomFactory(unit)
 active.set(unit.id,room)
 return room
}
const key=()=>randomBytes(24).toString('hex')
function roomFactory(unit){
const master=key(),users=new Map([[master,{name:'主持人',access:2}]])
let rule=presets[0],version=1,index=0,slides=['幻梦境来信','灯塔的来客','潮汐之门'],logs=[],seq=0
const db=new DatabaseSync(rehearsal&&unit.id==='default'?previewDir+'rehearsal.sqlite':demo?':memory:':unit.id==='default'?'room.sqlite':'campaigns/'+unit.id+'.sqlite')
db.exec('CREATE TABLE IF NOT EXISTS store (id TEXT PRIMARY KEY, doc TEXT NOT NULL)')
const read=id=>JSON.parse(db.prepare('SELECT doc FROM store WHERE id=?').get(id)?.doc||'null')
const write=(id,v)=>db.prepare('INSERT OR REPLACE INTO store VALUES(?,?)').run(id,JSON.stringify(v))
const lib=library(db,read)
const roles=continuity(db)
const play=stageService(read,write,lib,db,()=>[...users.values()].filter(x=>x.status==="active"&&x.expires>Date.now()&&!roles.locked(x)),()=>party().filter(x=>x.online).map(x=>x.name),()=>({team,theme}),v=>{team=v.team;theme=v.theme;music={id:null,playing:false,offset:0,changed:Date.now()};audienceMusic=null},cueMusic,v=>{try{catalog.prepare('UPDATE units SET system=? WHERE id=?').run(v,unit.id)}catch(e){}},inferSystem(unit))
const streamKeys=new Map()
let music={id:null,playing:false,offset:0,changed:0}
let audienceMusic=null
function cueMusic({id,viewers,privateLens}){
 const asset=id!=='stop'&&lib.get(id)
 audienceMusic=asset&&viewers?{ids:new Set(viewers.map(p=>p.id)),privateLens}:null
 music=asset?{id,name:asset.name,playing:true,offset:0,changed:Date.now()}:{id:null,playing:false,offset:0,changed:Date.now()}
}
function canHear(user){
 return !audienceMusic||users.get(master)===user||(audienceMusic.ids.has(user.id)&&!audienceMusic.privateLens(user))
}
const progress=()=>music.offset+(music.playing?(Date.now()-music.changed)/1000:0)
let team=read('public-team')||(demo&&unit.id==='default'?[{name:'林岚',hp:11,max:11,status:'清醒'},{name:'方屿',hp:6,max:12,status:'受伤 · 可行动'}]:[]),theme=read('skin')||'gas'
const party=()=>{
 const out=team.map(x=>({...x,online:false}))
 for(const p of users.values())if(p.status==='active'&&p.expires>Date.now()&&!roles.locked(p)){
  let row=out.find(x=>x.name===p.name)
  if(!row){row={name:p.name,status:'待填写',hp:null,max:null};out.push(row)}
  row.online=Date.now()-p.seen<15000
 }
 return out
}
function stream(req,res){
 const auth=req.headers.cookie?.split('; ').find(x=>x.startsWith('dreamAudio='))?.slice(11)
 const rec=streamKeys.get(auth),user=users.get(rec?.key)
 if(!user||user.expires<=Date.now()||!canHear(user)||rec.track!==music.id||req.url!==rec.url){res.writeHead(403);return res.end()}
 lib.stream(music.id,req,res)
}

const saved=read('room')
if(saved){
 rule=validate(saved.rule);version=saved.version;index=saved.index;seq=saved.seq;logs=saved.logs
 slides=read('slides')||slides
}
function save(deck=false){
 db.exec('BEGIN IMMEDIATE')
 try{
 if(deck)write('slides',slides)
 write('room',{rule,version,index,seq,logs})
 db.exec('COMMIT')
 }catch(err){db.exec('ROLLBACK');throw err}
}
const roster=()=>[...users].slice(1).map(([secret,x])=>({
 id:x.sessionId||x.id,name:x.name,access:x.access,status:x.status,code:x.code,
 expires:x.expires,online:Date.now()-x.seen<12000,
 invite:x.status==='invited'?secret:undefined
}))
return {master,users,stream,run:async(req,res,reply,k)=>{
 const u=users.get(k),admin=k===master
 for(const [id,x] of users)if(x.expires<=Date.now())users.delete(id)
 if(!admin&&limited(u?k:req.socket.remoteAddress,u?65:100))return reply({error:'请求太频繁，请稍后重试'},429)
 if(!u||!users.has(k))return reply({error:'邀请密钥无效或已撤销'},401)
 if(!admin&&u.status==='invited'){
 if(req.method!=='POST'||req.url!=='/claim'||req.headers['content-type']!=='application/json')return reply({error:'请先申请入场'},403)
 const session=key()
 users.delete(k)
 Object.assign(u,{status:'pending',code:String(randomInt(100000,1000000)),expires:Date.now()+300000})
 users.set(session,u)
 return reply({session})
 }
 if(!admin&&u.status==='pending'){
 if(req.url==='/state')return reply({pending:true,code:u.code})
 return reply({error:'请等待主持人批准'},403)
 }
 if(req.url==='/leave'&&req.method==='POST'&&!admin){users.delete(k);return reply({})}
 if(!admin&&req.url!=='/continuity'&&roles.locked(u)){
  if(req.url==='/state')return reply({locked:true,unit:unit.name,name:u.name})
  return reply({error:'请先验证角色续接口令'},403)
 }
 u.seen=Date.now()
 if(req.url==='/slide'){
 const slide=slides[index]
 check(slide.startsWith('data:'))
 res.setHeader('Content-Type',slide.slice(5,slide.indexOf(';')))
 return res.end(Buffer.from(slide.split(',')[1],'base64'))
 }
 check(req.method==='POST'&&req.headers['content-type']==='application/json')
 const limit=admin&&['/deck','/upload','/storeFile'].includes(req.url)?48*1024*1024:req.url==='/voice'?6*1024*1024:65536
 let size=0,chunks=[]
 for await(const c of req){size+=c.length;check(size<=limit,'文件过大');chunks.push(c)}
 const b=JSON.parse(Buffer.concat(chunks))
 check(users.get(k)===u&&(admin||u.expires>Date.now()))
 if(req.url==='/continuity'){
  check(!admin&&u.status==='active','仅玩家可设置角色续接')
  return reply(await roles.act(u,b,()=>users.get(k)===u&&u.expires>Date.now()))
 }
 if(req.url==='/listen'){
 check(canHear(u)&&music.id&&music.id===b.id,'曲目已更换')
 const url='/stream/'+unit.id+'/'+music.id
 for(const [id,v] of streamKeys)if(!users.has(v.key)||v.key===k)streamKeys.delete(id)
 const ticket=key()
 streamKeys.set(ticket,{key:k,url,track:music.id})
 res.setHeader('Set-Cookie','dreamAudio='+ticket+'; Path='+url+'; HttpOnly; SameSite=Strict')
 return reply({url})
 }
 if(req.url==='/sound'){
 check(admin,'仅主持人能控场')
 const resetAudience=b.op==='stop'||b.id!==music.id||b.everyone===true
 if(b.op==='stop')music={id:null,playing:false,offset:0,changed:Date.now()}
 else{
 const f=typeof b.id==='string'&&lib.get(b.id)
 check(f&&f.mime.startsWith('audio/'),'仅可播放本团音频')
 check(typeof b.offset==='number'&&b.offset>=0&&b.offset<=86400)
 music={id:b.id,name:f.name,playing:!!b.playing,offset:b.offset,changed:Date.now()}
 }
 if(resetAudience)audienceMusic=null
 play.audioChanged(canHear)
 return reply(music)
 }
 if(req.url==='/skin'){
 check(admin&&['gas','arc','delta','orbit','jade','noir','dream','ice'].includes(b.theme))
 theme=b.theme;write('skin',theme);return reply({})
 }
 if(req.url==='/party'){
 if(b.remove)check(![...users.values()].some(x=>x.name===b.name&&x.status==='active'),'请先在邀请页撤销该席位')
 check(admin,'仅 DM 设置公开状态')
 check(party().some(x=>x.name===b.name)&&typeof b.status==='string'&&b.status.length<=32,'请选择在团成员')
 check((b.hp===null&&b.max===null)||(int(b.max,1,9999)&&int(b.hp,0,b.max)),'生命值应在 0 和上限之间')
 const old=party().find(x=>x.name===b.name)
 const same=(a,c)=>a.hp===c.hp&&a.max===c.max&&a.status===c.status
 if(b.before)check(same(old,b.before),'状态已变化，请取消并重开编辑')
 const next=team.filter(x=>x.name!==b.name)
 if(!b.remove)next.push({name:b.name,hp:b.hp,max:b.max,status:b.status})
 const summary=x=>(x.hp===null?'生命未填':x.hp+'/'+x.max)+' '+(x.status||'未标注')
 db.exec('BEGIN IMMEDIATE')
 try{
  write('public-team',next)
  if(b.remove||!same(old,b)){
   const msg=b.name+'　'+summary(old)+' → '+(b.remove?'移出公开名单':summary(b))
   db.prepare('INSERT INTO session_log(kind,name,msg,hidden,stamp) VALUES(?,?,?,?,?)').run('状态','主持人',msg,0,new Date().toLocaleString('sv-SE',{hour12:false}))
  }
  db.exec('COMMIT');team=next
 }catch(err){db.exec('ROLLBACK');throw err}
 return reply({})
 }
 if(req.url==='/desk'){
 const sendDesk=data=>{
 const rows=party()
 if(admin)for(const x of users.values())if(x.status==='active'&&x.expires>Date.now()){
  let r=rows.find(y=>y.name===x.name)
  if(!r){r={name:x.name,hp:null,max:null,status:'待验证',online:false};rows.push(r)}
  r.seat=x.sessionId||x.id
  r.continuity=roles.locked(x)?'待验证':roles.status(x)?'已设续接':'未设续接'
 }
 if(admin&&data.monitor18)for(const slot of data.monitor18){
  const x=[...users.values()].find(p=>p.name===slot.name&&p.status==='active'&&p.expires>Date.now()&&!roles.locked(p))
  slot.track=x&&canHear(x)&&music.id?{id:music.id,name:music.name,playing:music.playing}:null
 }
 return reply({...data,party:rows,theme,music:canHear(u)?{...music,offset:progress()}:{id:null,playing:false,offset:0,changed:0}})}
 return play(req.url,b,admin,u,sendDesk,res,slides)
 }
 if(req.url==='/units'||req.url==='/openUnit'){
 check(admin,'仅 DM 可管理团')
 const units=allUnits().map(x=>({...x,system:inferSystem(x)}))
 if(!studio)units.unshift({id:'default',name:'默认团',system:inferSystem({id:'default',name:'默认团'})})
 if(req.url==='/units')return reply({units,current:unit.id,demo})
 const dest=b.create?addUnit(b.name,b.system):units.find(x=>x.id===b.id)
 check(dest,'未找到此团')
 return reply({session:openUnit(dest).master})
 }
 if(['/pulse20','/flash16','/effect','/schedule','/clock','/crew','/inventory','/regroup','/challenge','/history','/checkpoint','/director','/library','/storeFile','/editFile','/readFile','/atlasSnapshot','/prepare','/desk','/atlas','/broadcast','/asset','/upload','/toss','/intent','/voice','/voiceFile','/moduleEvent','/system','/moduleDoc','/compositions'].includes(req.url))return play(req.url,b,admin,u,reply,res,slides)
 const {bags,...common}=rule
 const personal={...common,bag:bags&&Object.hasOwn(bags,u.name)?bags[u.name]:rule.bag}
 if(req.url==='/state')return reply({bound:!admin&&roles.status(u),unit:unit.name,admin,name:u.name,access:unit.id==='default'?u.access:0,rule:personal,source:admin?rule:undefined,version,index,total:slides.length,seq,title:slides[index].startsWith('data:')?'':slides[index],logs,qq:u.access&&unit.id==='default'?qq:null,presets:admin?presets:undefined,users:admin?roster():undefined})
 if(req.url==='/roll'){
 check(b.version===version,'规则已变更，请重选')
 check(!u.last||Date.now()-u.last>500,'请稍后再投')
 const result={...roll(personal,b.ids),name:u.name,time:new Date().toTimeString().slice(0,8)}
 u.last=Date.now();logs.unshift(result);logs.splice(60);save();return reply(result)
 }
 if(req.url==='/send'){
 check(unit.id==='default'&&u.access===2&&typeof b.text==='string'&&b.text.trim()&&b.text.length<=500,'没有发言权限或内容无效')
 check(!u.sent||Date.now()-u.sent>2000,'发送太快')
 u.sent=Date.now();await send('【'+u.name+'】'+b.text);return reply({})
 }
 check(admin,'仅主持人可操作')
 switch(req.url){
 case '/invite':
 check(typeof b.name==='string'&&/^[\p{L}\p{N}_ -]{1,18}$/u.test(b.name)&&b.name.trim()&&!Array.from(users.values()).some(v=>v.name===b.name)&&int(b.access,0,2),'昵称需唯一，限 18 字')
 check(users.size<=40,'最多 40 个席位')
 users.set(key(),{id:key(),name:b.name,access:unit.id==='default'?b.access:0,status:'invited',expires:Date.now()+900000});break
 case '/approve':
 case '/revoke':{
 const seat=[...users].find(([id,x])=>id!==master&&(x.sessionId||x.id)===b.id)
 check(seat,'该席位已失效')
 const [secret,x]=seat
 if(req.url==='/revoke'){
  if(x.status==='active')db.prepare('INSERT INTO session_log(kind,name,msg,hidden,stamp) VALUES(?,?,?,?,?)').run('席位','主持人','撤销 '+x.name+' 的当前席位',1,new Date().toLocaleString('sv-SE',{hour12:false}))
  users.delete(secret);break
 }
 check(x.status==='pending'&&x.expires>Date.now()&&x.code===b.code,'核对码已失效')
 x.status='active';x.expires=Date.now()+43200000;delete x.code;break
 }
 case '/rule':rule=validate(b.rule);version++;break
 case '/page':check(int(b.index,0,slides.length-1));index=b.index;seq++;break
 case '/deck':
 check(Array.isArray(b.slides)&&int(b.slides.length,1,100)&&b.slides.every(s=>typeof s==='string'&&/^data:image\/(png|jpeg|webp);base64,[A-Za-z0-9+/]+=*$/.test(s)),'请选择 PNG、JPEG 或 WebP 图片，最多 100 张')
 slides=b.slides;index=0;seq++;break
 default:throw Error('未知操作')
 }
 if(['/deck','/page','/rule'].includes(req.url))save(req.url==='/deck')
 reply({})

}}
}
const y14=studio&&process.argv.includes('--y14')
const first=y14?allUnits().find(u=>u.name==='母舰 · 宇普西龙14号疑云'):rehearsal?{id:'default',name:'Y-14 · 排演'}:studio?(allUnits()[0]||addUnit('幻梦境 · 第一团')):{id:'default',name:'默认团'}
const {master,users}=openUnit(first)
const rates=new Map()
function limited(id,max){
 const now=Date.now()
 let entry=rates.get(id)
 if(!entry||now-entry.start>=10000){entry={start:now,n:0};rates.set(id,entry)}
 return ++entry.n>max
}
setInterval(()=>{for(const [id,x] of rates)if(Date.now()-x.start>10000)rates.delete(id)},15000).unref()
const html=fs.readFileSync('index.html')
const entryHtml=fs.readFileSync('entry.html')
const server=http.createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store')
 res.setHeader('X-Content-Type-Options','nosniff')
 res.setHeader('Content-Security-Policy',"default-src 'self'; img-src blob: data: 'self'; script-src 'unsafe-inline'; media-src 'self' blob:; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
 function reply(obj,status=200){res.writeHead(status,{'Content-Type':'application/json'});res.end(JSON.stringify(obj))}
 try{
 if(req.url==='/entry'||req.url==='/entry?'){res.setHeader('Content-Type','text/html;charset=utf-8');return res.end(entryHtml)}
 if(req.url==='/entryUnits'&&req.method==='GET'){
 const units=allUnits().map(x=>({id:x.id,name:x.name,system:inferSystem(x),open:active.has(x.id)}))
 if(!studio)units.unshift({id:'default',name:'默认团',system:inferSystem({id:'default',name:'默认团'}),open:active.has('default')})
 return reply({units,rulebooks:Object.values(rulebooks),systems:Object.values(systems)})
 }
 if(req.url==='/play'||req.url.startsWith('/play?')){res.setHeader('Content-Type','text/html;charset=utf-8');return res.end(fs.readFileSync('play/director23.html'))}
 if(req.url==='/'||req.url.startsWith('/?')){res.setHeader('Content-Type','text/html;charset=utf-8');return res.end(html)}
 if(req.url.startsWith('/stream/')&&req.method==='GET'){
 const dest=active.get(req.url.split('/')[2]);if(!dest)return reply({},403)
 return dest.stream(req,res)
 }
 const k=req.headers.authorization?.slice(7)
 const room=[...active.values()].find(r=>r.users.has(k))
 if(!room&&limited(req.socket.remoteAddress,100))return reply({error:'请求太频繁'},429)
 if(!room)return reply({error:'邀请码无效或已撤销'},401)
 await room.run(req,res,reply,k)
 }catch(e){if(e.code||e instanceof TypeError)return reply({error:'无法处理请求，请检查输入和存储空间'},400)
 reply({error:e instanceof SyntaxError?'数据格式错误':e.message},400)}
})
server.listen(demo||studio?0:Number(process.env.TABLE_PORT||0),demo||studio?'127.0.0.1':process.env.TABLE_BIND||'127.0.0.1',()=>{
 const port=server.address().port
 const base='http://127.0.0.1:'+port+'/'
 if(demo){
 const pl=key(),pl2=key()
 users.set(pl2,{id:key(),name:'方屿',access:0,status:'active',expires:Date.now()+43200000,seen:Date.now()})
 users.set(pl,{id:key(),name:'林岚',access:0,status:'active',expires:Date.now()+43200000})
 for(const [role,id] of [['DM',master],['PL',pl],['PL2',pl2]])fs.writeFileSync((rehearsal?previewDir:'work/')+role+'.html','<meta charset=utf-8><script>location.replace("'+base+(process.argv.includes('--map')?'play?map#':'play#')+id+'")</script>')
 console.log('Local preview '+base)
 return
 }
 if(studio){
 fs.writeFileSync(y14?'campaigns/y14.html':'campaigns/studio.html','<meta charset=utf-8><script>location.replace("'+base+'entry#'+master+'")</script>')
 console.log('Studio player page: '+base)
 return
 }
 fs.writeFileSync('host.html','<meta charset=utf-8><a href="'+base+'entry#'+master+'">进入灯下跑团</a><script>location.replace(document.querySelector("a").href)</script>')
 console.log('Local player page: '+base+'  Open host.html privately.')
 connect()
})
