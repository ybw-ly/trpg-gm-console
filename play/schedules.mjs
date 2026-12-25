import {check,int} from '../rules.mjs'
import {randomUUID} from 'node:crypto'
import {tick} from './clock.mjs'
export function soundList(lib){
 return lib.list().filter(x=>!x.archived&&x.mime.startsWith('audio/')).map(({id,name})=>({id,name}))
}
function named(rows,name,hash,manual){
 const found=rows.filter(o=>manual?o.id===manual:hash?o.hash===hash:o.name===name)
 check(found.length===1,'找不到唯一匹配项 · '+String(name).slice(0,60))
 return found[0].id
}
export function schedules({db,read,write,table,lib,members,b,log,splits,addressed}){
 const plans=read('schedules')||[]
 const clock=table.clock||{now:0,pending:[],version:null}
 const main=table.live||table.scenes[table.at]
 const hashes=new Map(db.prepare('SELECT id,digest FROM assets WHERE digest IS NOT NULL').all().map(x=>[x.id,x.digest]))
 const tracks=soundList(lib).map(x=>({...x,hash:hashes.get(x.id)}))
 const objects=main.objects.map(({id,name})=>({id,name,hash:hashes.get(id)}))
 if(b.op==='list')return {plans,tracks,objects,title:main.title,projection:table.projection||null}
 check(b.version===clock.version,'时钟已更新，请重开日程库')
 function savePlan(pending){
  check(pending.length,'没有待触发事件')
  check(typeof b.name==='string'&&b.name.trim()&&b.name.length<=40,'日程名需 1–40 字')
  check(plans.length<60&&!plans.some(p=>p.name===b.name.trim()),'日程名重复或已满 60 份')
  const steps=pending.map(e=>{
   const step={minutes:e.at-clock.now,text:e.text,scope:e.scope}
   if(e.scope==='player'){
    const p=members.find(p=>p.id===e.reader)
    check(p,'个人事件接收人已离席')
    step.player=p.name
   }
   if(e.scope==='scene'){
    check(e.projection===(table.projection||null),'有已失效的公映事件，请先撤销')
    step.scene=main.title
    step.object=main.objects.find(o=>o.id===e.object)?.name
    step.objectHash=hashes.get(e.object)
    named(objects,step.object,step.objectHash)
   }
   if(e.audio==='stop')step.stop=true
   else if(e.audio){
    step.track=tracks.find(x=>x.id===e.audio)?.name
    step.trackHash=hashes.get(e.audio)
    named(tracks,step.track,step.trackHash)
   }
   if(e.fx){
    step.effect=tracks.find(x=>x.id===e.fx)?.name
    step.effectHash=hashes.get(e.fx)
    named(tracks,step.effect,step.effectHash)
   }
   return step
  })
  const plan={format:'dream-1',name:b.name.trim(),steps}
  write('schedules',[plan,...plans])
  return {plans:[plan,...plans],tracks}
 }
 if(b.op==='save')return savePlan(clock.pending)
 if(b.op==='remove'){
  check(plans.some(p=>p.name===b.name),'日程不存在')
  const rest=plans.filter(p=>p.name!==b.name)
  write('schedules',rest)
  return {plans:rest,tracks}
 }
 if(b.op==='undo'){
  check(b.batch&&clock.pending.some(e=>e.batch===b.batch),'没有可撤销的余项')
  const pending=clock.pending.filter(e=>e.batch!==b.batch)
  log('时钟','主持人','撤销日程剩余 '+(clock.pending.length-pending.length)+' 项',true)
  return {...table,clock:{...clock,pending,version:randomUUID()}}
 }
 const copy=b.op==='copy'
 check(copy||b.op==='apply','无效日程操作')
 const plan=b.plan
 check(plan?.format==='dream-1'&&typeof plan.name==='string'&&plan.name.trim()&&plan.name.length<=40&&Array.isArray(plan.steps)&&int(plan.steps.length,1,100),'请使用有效的幻梦境日程文件')
 if(!copy)check(!clock.pending.some(e=>e.plan===plan.name),'这份日程还有待触发事件')
 const batch=randomUUID()
 let result=copy?{...table,clock:{...clock,pending:[]}}:table
 if(copy||b.links)check(b.projection===(table.projection||null),'公映已变化，请重新打开日程库')
 for(const [i,step] of plan.steps.entries()){
  const link=b.links?.[i]||{}
  check(step&&typeof step==='object','无效步骤')
  const {minutes,text,scope,player}=step
  check(scope!=='scene'||step.scene===main.title||link.scene===main.title,'公映场景不匹配，请先放映 '+String(step.scene).slice(0,60))
  const object=scope==='scene'?named(objects,step.object,step.objectHash,link.object):undefined
  const audio=step.stop===true?'stop':step.track?named(tracks,step.track,step.trackHash,link.track):undefined
  const fx=step.effect?named(tracks,step.effect,step.effectHash,link.effect):undefined
  const req={op:'schedule',minutes,text,scope,player:link.player||player,object,audio,fx,projection:table.projection||null,version:result.clock?.version??null}
  const before=new Set(result.clock?.pending.map(e=>e.id))
  result=tick(result,req,members,copy?()=>{}:log,addressed,splits,lib)
  const entry=result.clock.pending.find(e=>!before.has(e.id))
  entry.batch=batch;entry.plan=plan.name
 }
 return copy?savePlan(result.clock.pending):result
}