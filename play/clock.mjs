import {randomUUID} from 'node:crypto'
import {check,int} from '../rules.mjs'

export const clockLabel=t=>'D'+(1+Math.floor(t/1440))+' '+[Math.floor(t/60)%24,t%60].map(x=>String(x).padStart(2,'0')).join(':')
const empty={now:0,pending:[],version:null}
export function canSeeEvent(e,admin,user){
 return admin||!e.hidden||e.reader===user.id||e.readers?.includes(user.id)
}
export function clockView(table,admin,user){
 const {now,version,pending}=table.clock||empty
 const past=table.events.filter(e=>e.kind==='事件'&&canSeeEvent(e,admin,user)).slice(0,50).map(e=>({time:e.time,text:e.text,name:e.name}))
 return {now,label:clockLabel(now),past,...admin?{version,projection:table.projection||null,targets:(table.live||table.scenes[table.at]).objects.map(o=>({id:o.id,name:o.name})),pending:pending.map(({reader,...e})=>({...e,label:clockLabel(e.at)}))}:{}}
}
export function tick(table,b,members,log,addressed,splits,lib,score=()=>{},effect=()=>{}){
 const prev=table.clock||empty
 check(prev.version===b.version,'时钟已更新，请核对时间后重试')
 const clock={...prev,pending:[...prev.pending],version:randomUUID()}
 const queue=clock.pending
 let events=table.events
 if(b.op==='schedule'){
  check(int(b.minutes,1,43200)&&typeof b.text==='string'&&b.text.trim()&&b.text.length<=160&&queue.length<100,'延时 1–43200 分钟，事件 1–160 字，最多 100 项')
  const p=b.scope==='player'&&members.find(x=>x.name===b.player)
  check(b.scope==='all'||b.scope==='dm'||b.scope==='scene'||p,'请选择有效的接收人')
  const name=p?'仅 '+p.name:b.scope==='dm'?'仅主持人':'全团'
  const entry={id:randomUUID(),at:clock.now+b.minutes,text:b.text.trim(),scope:b.scope,name,reader:p?.id}
  if(b.scope==='scene'){
   const main=table.live||table.scenes[table.at]
   const obj=main.objects.find(o=>o.id===b.object)
   check(obj&&b.projection===(table.projection||null),'公映已变化，请重新选择变量')
   check(!table.items?.some(i=>i.obj.id===obj.id),'该物品已有独立归属，请选择其他变量')
   entry.name='公映聚焦 · '+obj.name
   entry.projection=b.projection
   entry.object=obj.id
  }
  if(b.audio){
   check(b.scope==='all'||b.scope==='scene','音轨仅可绑定全团或公映聚焦事件')
   const f=b.audio==='stop'?null:typeof b.audio==='string'&&lib.get(b.audio)
   check(b.audio==='stop'||f&&!f.archived&&f.mime.startsWith('audio/'),'请选用本团有效音频')
   entry.audio=b.audio
   entry.track=f?f.name:'停止'
  }
  if(b.fx){
   const f=typeof b.fx==='string'&&lib.get(b.fx)
   check(f&&!f.archived&&f.mime.startsWith('audio/')&&f.bytes<=4194304,'一次音效需为本团 4 MB 以内的音频')
   entry.fx=b.fx;entry.fxName=f.name
  }
  queue.push(entry)
  queue.sort((a,b)=>a.at-b.at)
  log('时钟','主持人','安排 '+clockLabel(entry.at)+' · '+entry.name+' · '+entry.text,true)
 }else if(b.op==='cancel'){
  const i=queue.findIndex(x=>x.id===b.id)
  check(i>=0,'事件已触发或撤销')
  const [e]=queue.splice(i,1)
  log('时钟','主持人','撤销 '+clockLabel(e.at)+' · '+e.text,true)
 }else{
  check(b.op==='advance'&&int(b.minutes,1,43200),'单次推进 1–43200 分钟')
  clock.now+=b.minutes
  const fired=[]
  while(queue.length&&queue[0].at<=clock.now){
   const e=queue.shift(),time=clockLabel(e.at),name='事件 · '+e.name
   if(e.scope==='scene'){
    const main=table.live||table.scenes[table.at]
    if(e.projection!==(table.projection||null)||!main.objects.some(o=>o.id===e.object)||table.items?.some(i=>i.obj.id===e.object)){
     const text='已跳过 '+e.name+'，公映或物品归属已变化'
     log('事件','仅主持人',time+'　'+text,true)
     fired.unshift({kind:'事件',name:'仅主持人',time,text,hidden:true})
     continue
    }
    const scene={...main,text:e.text,objects:main.objects.map(o=>({...o,on:o.id===e.object}))}
    const rooms=main.node?{...table.rooms,[main.node]:{at:table.at,scene}}:table.rooms
    table={...table,rooms,live:scene,revision:table.revision+1,liveRev:(table.liveRev??table.revision)+1}
    const viewers=members.filter(p=>!splits.get(p)?.lens)
    if(e.fx)effect(e,viewers)
    if(e.audio)score(e.audio,viewers)
    addressed('事件',name,time+'　'+e.text,viewers)
    fired.unshift({kind:'事件',name,time,text:e.text,readers:viewers.map(p=>p.id),hidden:true})
    continue
   }
   if(e.fx)effect(e,e.scope==='all'?members:members.filter(p=>p.id===e.reader))
   if(e.audio)score(e.audio)
   if(e.reader)addressed('事件',name,time+'　'+e.text,[{id:e.reader}])
   else log('事件',name,time+'　'+e.text,e.scope!=='all')
   fired.unshift({kind:'事件',name,time,text:e.text,reader:e.reader,hidden:e.scope!=='all'})
  }
  log('时钟','主持人',clockLabel(prev.now)+' → '+clockLabel(clock.now))
  events=[...fired,...events].slice(0,180)
 }
 return {...table,clock,events}
}