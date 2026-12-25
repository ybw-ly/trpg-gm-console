import {createHash,randomUUID} from 'node:crypto'
import {check} from '../rules.mjs'
import fs from 'node:fs'
const kinds=['背景','立绘','物品','特效','地图','音乐','音效','手册','线索','规则','角色卡','其他']
const formats={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',webp:'image/webp',mp3:'audio/mpeg',wav:'audio/wav',ogg:'audio/ogg',m4a:'audio/mp4',pdf:'application/pdf',json:'application/json',txt:'text/plain',md:'text/plain',docx:'application/octet-stream',xlsx:'application/octet-stream',zip:'application/zip',mp4:'video/mp4',webm:'video/webm'}
const props='id,name,kind,mime,bytes,tags,archived'
function meta(x){
 check(typeof x.name==='string'&&x.name.trim()&&x.name.length<=140&&kinds.includes(x.kind),'请检查分类和名称')
 check(typeof x.tags==='string'&&x.tags.length<=160,'标签最多 160 字')
}
export function library(db,read){
 db.exec('CREATE TABLE IF NOT EXISTS assets(id TEXT PRIMARY KEY,name TEXT,kind TEXT,mime TEXT,bytes INTEGER,tags TEXT,archived INTEGER,digest TEXT UNIQUE,body BLOB)')
 db.exec('CREATE TABLE IF NOT EXISTS thumbs(id TEXT PRIMARY KEY,body BLOB)')
 const insert=db.prepare('INSERT INTO assets VALUES(?,?,?,?,?,?,0,?,?)')
 const get=id=>db.prepare('SELECT '+props+' FROM assets WHERE id=?').get(id)
 function put(b){
  meta(b)
  const ext=b.name.split('.').pop().toLowerCase()
  check(Object.hasOwn(formats,ext),'不支持该文件格式')
  const mime=formats[ext]
  check(typeof b.src==='string'&&b.src.startsWith('data:')&&b.src.includes(';base64,'),'文件读取失败')
  const buf=Buffer.from(b.src.slice(b.src.indexOf(',')+1),'base64')
  check(buf.length&&buf.length<=32*1024*1024,'单个文件需为 1 字节至 32 MB')
  if(ext==='json')JSON.parse(buf.toString('utf8').replace(/^\uFEFF/,''))
  const hash=createHash('sha256').update(buf).digest('hex')
  const dup=db.prepare('SELECT id FROM assets WHERE digest=?').get(hash)
  if(dup){
   db.prepare('UPDATE assets SET archived=0 WHERE id=?').run(dup.id)
   return {...get(dup.id),duplicate:true}
  }
  const id=randomUUID()
  insert.run(id,b.name.trim(),b.kind,mime,buf.length,b.tags,hash,buf)
  return get(id)
 }
 for(const [id,name,kind,path] of [['crypt','日轮门.png','背景','design-01/crypt.png'],['keeper','守灯人.png','立绘','play/keeper.png'],['abbey','沉潮修道院.map.json','地图','play/abbey.map.json']]){
  if(!get(id))insert.run(id,name,kind,kind==='地图'?'application/json':'image/png',fs.statSync(path).size,'内置',null,null)
  if(!db.prepare('SELECT digest FROM assets WHERE id=?').get(id).digest)db.prepare('UPDATE OR IGNORE assets SET digest=? WHERE id=?').run(createHash('sha256').update(fs.readFileSync(path)).digest('hex'),id)
 }
 for(const {id:key} of db.prepare("SELECT id FROM store WHERE id LIKE 'asset-%'").all()){
  const id=key.slice(6)
  if(get(id))continue
  const src=read(key)
  if(typeof src!=='string'||!src.startsWith('data:image/'))continue
  const mime=src.slice(5,src.indexOf(';'))
  insert.run(id,'旧图-'+id.slice(0,7)+'.'+mime.slice(6),'其他',mime,Buffer.byteLength(src.split(',')[1],'base64'),'旧版',null,null)
 }
 function load(id,res){
  const info=get(id);check(info,'本团没有该素材')
  let data
  if(id==='crypt'||id==='keeper'||id==='abbey')data=fs.readFileSync(id==='crypt'?'design-01/crypt.png':id==='keeper'?'play/keeper.png':'play/abbey.map.json')
  else data=db.prepare('SELECT body FROM assets WHERE id=?').get(id).body||Buffer.from(read('asset-'+id).split(',')[1],'base64')
  res.setHeader('Content-Type',info.mime)
  res.setHeader('Content-Length',data.length)
  res.end(data)
 }
 function thumb(id,res){
  const info=get(id);check(info,'本团没有该素材')
  const t=db.prepare('SELECT body FROM thumbs WHERE id=?').get(id)
  if(t&&t.body){res.setHeader('Content-Type','image/webp');res.setHeader('Content-Length',t.body.length);res.end(t.body);return}
  return load(id,res)
 }
 function edit(b){
  meta(b);check(get(b.id),'没有此素材')
  db.prepare('UPDATE assets SET name=?,kind=?,tags=?,archived=? WHERE id=?').run(b.name.trim(),b.kind,b.tags,b.archived?1:0,b.id)
  return get(b.id)
 }
 function stream(id,req,res){
  const a=get(id);check(a?.mime.startsWith('audio/'))
  const size=a.bytes,r=req.headers.range
  let from=0,to=size-1
  if(r){
   const m=/^bytes=(\d*)-(\d*)$/.exec(r)
   if(m){from=m[1]?Number(m[1]):Math.max(0,size-Number(m[2]));to=m[1]&&m[2]?Math.min(size-1,Number(m[2])):size-1}
   if(!m||from>to||from>=size){res.writeHead(416,{'Content-Range':'bytes */'+size});return res.end()}
   res.setHeader('Content-Range','bytes '+from+'-'+to+'/'+size)
  }
  res.setHeader('Accept-Ranges','bytes')
  res.setHeader('Content-Type',a.mime)
  res.setHeader('Content-Length',to-from+1)
  res.writeHead(r?206:200)
  const query=db.prepare('SELECT substr(body,?,?) as chunk FROM assets WHERE id=?')
  function pump(){
   while(from<=to&&!res.destroyed){
    const n=Math.min(262144,to-from+1)
    const part=query.get(from+1,n,id).chunk;from+=n
    if(!res.write(part)){res.once('drain',pump);return}
   }
   res.end()
  }
  pump()
 }
 return {get,load,edit,put,stream,thumb,list:()=>db.prepare('SELECT '+props+' FROM assets ORDER BY rowid DESC').all(),kinds}
}