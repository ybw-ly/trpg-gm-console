import {randomBytes,scrypt,timingSafeEqual} from 'node:crypto'
import {promisify} from 'node:util'
import {check} from '../rules.mjs'
const derive=promisify(scrypt)

// Identity stays outside theatre checkpoints. Restoring a save must never roll back credentials.
export function continuity(db){
 db.exec('CREATE TABLE IF NOT EXISTS continuity(name TEXT PRIMARY KEY, persona TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, verifier BLOB NOT NULL)')
 const find=db.prepare('SELECT * FROM continuity WHERE name=?')
 const busy=new Set(),attempts=new Map()
 const locked=u=>{const r=find.get(u.name);return !!r&&r.persona!==u.id}
 function status(u){return !!find.get(u.name)}
 async function act(u,b,active){
  const name=u.name
  check(!busy.has(name),'正在核对，请稍候')
  const row=find.get(name)
  const unlocking=b.op==='unlock'
  check(row?unlocking?row.persona!==u.id:b.op==='rotate'&&row.persona===u.id:b.op==='bind','续接状态已改变，请刷新')
  const ok=x=>typeof x==='string'&&x.trim().length>=12&&x.length<=128
  const recent=(attempts.get(name)||[]).filter(t=>Date.now()-t<60000)
  check(recent.length<5,'尝试次数过多，请一分钟后再试')
  busy.add(name)
  try{
   if(row){
    check(ok(b.current),'请输入原口令（12–128 字符）')
    const test=await derive(b.current,row.salt,32)
    if(!timingSafeEqual(test,row.verifier)){
     attempts.set(name,[...recent,Date.now()])
     throw Error('口令不符，角色仍受保护')
    }
   }
   if(unlocking){
    check(active(),'席位已过期')
    // Keep the invitation roster handle separate from the persistent character identity.
    u.sessionId=u.id
    u.id=row.persona
   }else{
    check(ok(b.next)&&b.next!==b.current,'新口令需 12–128 字符且不能与原口令相同')
    const salt=randomBytes(16),hash=await derive(b.next,salt,32)
    check(active(),'席位已过期')
    db.prepare('INSERT INTO continuity(name,persona,salt,verifier) VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET salt=excluded.salt,verifier=excluded.verifier').run(name,u.id,salt,hash)
   }
   attempts.delete(name)
   return {bound:true}
  }finally{busy.delete(name)}
 }
 return {act,locked,status}
}