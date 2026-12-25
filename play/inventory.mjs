import {check} from '../rules.mjs'
import {randomUUID} from 'node:crypto'

// Pending actions are seat-bound and expire on restore or restart.
export function inventory({members,splits,maps,table,main,pending,commit,addressed,admin,u}){
 const items=table.items||[]
 const held=id=>items.find(i=>i.obj.id===id)
 const location=p=>(splits.get(p)?.map||maps).view(true).current
 const view=p=>splits.get(p)?.lens||{at:table.at,scene:main}
 function project(scene,at){
  const out=scene.objects.filter(o=>o.on&&!held(o.id))
  for(const i of items)if(!i.owner&&i.at===at&&i.node===scene.node)out.push(i.obj)
  return out
 }
 const here=p=>location(p)===view(p).scene.node
 const find=(p,id)=>{
  const {scene,at}=view(p)
  return here(p)&&project(scene,at).find(o=>o.id===id&&o.portable===true)
 }
 const seat=id=>members.find(p=>p.id===id)
 const near=(a,b)=>a&&b&&a!==b&&location(a)===location(b)
 for(const [id,t] of pending){
  const p=seat(t.from)
  if(!p||!(t.to?near(p,seat(t.to))&&held(id)?.owner===p.id:find(p,id)&&view(p).at===t.at&&location(p)===t.node))pending.delete(id)
 }
 function caption(scene,at){
  const present=project(scene,at)
  const missing=scene.objects.filter(o=>o.on&&held(o.id)&&!present.some(v=>v.id===o.id))
  if(!missing.length)return scene.text
  return scene.afterTake?.trim()||'当前不在场中 · '+missing.map(o=>o.name).join('、')+'　｜　初见记录 · '+scene.text
 }
 function state(){
  const bag=items.filter(i=>admin||i.owner===u.id).map(i=>({id:i.obj.id,name:i.obj.name,owner:i.name,orphan:!!i.owner&&!seat(i.owner),ground:!i.owner}))
  const jobs=[...pending.values()].filter(t=>admin||t.from===u.id||t.to===u.id).map(t=>({
   id:t.id,name:t.name,key:t.key,from:seat(t.from).name,to:seat(t.to)?.name,mine:t.from===u.id
  }))
  const {scene,at}=view(u)
  const busy=admin?[]:project(scene,at).filter(o=>pending.has(o.id)).map(o=>o.id)
  return {bag,jobs,busy,here:!admin&&here(u),near:admin?[]:members.filter(p=>near(p,u)).map(p=>p.name)}
 }
 function act(b){
  const id=b.id,i=held(id),t=pending.get(id)
  function set(item,msg,people){
   commit({...table,items:[...items.filter(x=>x!==i),item]})
   pending.delete(id)
   addressed('物品',admin?'主持人':u.name,msg+' · '+item.obj.name,people)
  }
  const own=(obj,p)=>({obj,owner:p.id,name:p.name})
  if(b.op==='take'){
   const obj=!admin&&find(u,id)
   check(obj&&!t,'请确认地点、物品是否可见或已有申请')
   pending.set(id,{id,name:obj.name,from:u.id,at:view(u).at,node:location(u),key:randomUUID()})
   addressed('物品',u.name,'申请拾取 · '+obj.name,[u])
  }else if(b.op==='offer'){
   const p=members.find(x=>x.name===b.player)
   check(!admin&&i?.owner===u.id&&near(u,p)&&!t,'需持有物品且双方同地点')
   pending.set(id,{id,name:i.obj.name,from:u.id,to:p.id,key:randomUUID()})
   addressed('物品',u.name,'向 '+p.name+' 转交 · '+i.obj.name,[u,p])
  }else if(b.op==='drop'){
   check(!admin&&i?.owner===u.id&&here(u)&&!t,'请先撤回转交，并回到当前镜头地点')
   set({obj:i.obj,at:view(u).at,node:location(u)},'放回场景',[u])
  }else if(b.op==='recover'){
   check(admin&&i?.owner&&!seat(i.owner)&&main.node===location(null),'仅能回收离席者物品至主队当前场景')
   set({obj:i.obj,at:table.at,node:main.node},'回收至主队场景',[])
  }else{
   check(t&&t.key===b.key,'此申请已失效，请刷新')
   const from=seat(t.from),to=seat(t.to),decider=to?to===u:admin
   if(b.op==='cancel'){
    check(decider||from===u,'无权处理此申请')
    pending.delete(id)
    addressed('物品',admin?'主持人':u.name,(decider?'拒绝':'撤回')+' · '+t.name,[from,to].filter(Boolean))
   }else{
    check(b.op==='accept'&&decider,'无权批准')
    if(to)set(own(i.obj,to),'从 '+from.name+' 处接收',[from,to])
    else set(own(find(from,id),from),'批准 '+from.name+' 拾取',[from])
   }
  }
 }
 return {state,act,project,caption}
}