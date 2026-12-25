const coc = (()=>{
 const limits=v=>[v,Math.floor(v/2),Math.floor(v/5)]
 function percent(unit,tens,net){
  if(!Number.isInteger(net)||Math.abs(net)>2||tens.length!==1+Math.abs(net)||![unit,...tens].every(x=>Number.isInteger(x)&&x>=0&&x<=9))throw Error('骰子组合无效')
  const choices=tens.map(t=>t*10+unit||100)
  return {unit,tens,choices,result:(net<0?Math.max:Math.min)(...choices)}
 }
 function grade(n,v,d=0,changed=false){
  const [full,half,fifth]=limits(v),target=limits(v)[d]
  const fumble=n===100||(target<50&&n>=96)
  const rank=fumble?'大失败':n===1&&!changed?'大成功':n<=fifth?'极难成功':n<=half?'困难成功':n<=full?'普通成功':'失败'
  return {rank,target,fumble,ok:!fumble&&(n<=target||n===1&&!changed)}
 }
 function options(n,v,d,luck,pushed,optional){
  const r=grade(n,v,d)
  const canTry=!r.ok&&!r.fumble&&!pushed
  return {...r,cost:canTry&&optional&&n-r.target<=luck&&r.target>0?n-r.target:0,push:canTry}
 }
 function sanity(san,start,roll,d6){
  const r=grade(roll,san)
  const loss=r.ok?0:r.fumble?6:d6
  const left=Math.max(0,san-loss)
  return {loss:san-left,left,indef:left>0&&(start-left)*5>=start,needInt:loss>=5&&left>0&&(start-left)*5<start,permanent:left===0}
 }
 function chance(v,d,net){
  let p=0
  for(let u=0;u<10;u++){
   let good=0
   for(let t=0;t<10;t++)if(grade(t*10+u||100,v,d).ok)good++
   p+=net>0?1-(1-good/10)**(net+1):(good/10)**(1-net)
  }
  return +(10*p).toFixed(3)
 }
 return {limits,percent,grade,options,sanity,chance}
})()
if(typeof module!=='undefined')module.exports=coc