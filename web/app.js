import {Arena,COLORS,drawBadge} from './arena.js'
import './fx.js'
import {rules,experiments,chooser,status} from './modes.js'
let variant='classic'


const {fx,initAudio,toggleSound}=window.soundFX
const $=q=>document.querySelector(q)
const canvas=$('#arena'), arena=new Arena(canvas), veil=$('#veil')
const modes=[...document.querySelectorAll('#modes button')]
const titles={solo:'单人对战',local:'多人同屏',lan:'局域网对战',join:'加入房间',edit:'本机席位'}
const weapon={normal:'弹射炮',laser:'激光',rapid:'连射',spread:'霰弹',missile:'遥控导弹',rail:'穿墙炮',gravity:'黑洞弹',shield:'反射盾',cloak:'隐身装置'}
const devices=['keys1','keys2','mouse','touch','pad1','pad2','pad3']
if(matchMedia('(pointer:coarse)').matches)devices.unshift(...devices.splice(3,1))
const defaults=['KeyW','KeyS','KeyA','KeyD','KeyQ','ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Space']
const fields=['前进','后退','左转','右转','开火']
const player=id=>'P'+(id+1)
const guestToken=new URLSearchParams(location.hash.slice(1)).get('join')
let bindings=defaults.slice()
try{
 const saved=JSON.parse(localStorage.getItem('bindings'))
 if(saved?.length===10 && new Set(saved).size===10 && saved.every(validKey))bindings=saved
}catch{}
let socket,room,game,dialog='',pendingKey=-1,pick=[],setupType='',selected=0
let toastTimer,connectTimer,previousScore='',lastEvent=0,previousBanner='',aim=null,fire=false
const down=new Set()
const localHost=['127.0.0.1','localhost'].includes(location.hostname)
const escapeText=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
function validKey(k){return /^(Key[A-Z]|Digit[0-9]|Arrow(Up|Left|Right|Down)|Space|Shift(Left|Right)|Numpad[0-9]|Comma|Period|Slash|Semicolon|Quote|Minus|Equal)$/.test(k)}
function keyTitle(k){
 return ({ArrowLeft:'←',ArrowRight:'→',ArrowDown:'↓',ArrowUp:'↑',Space:'空格',ShiftLeft:'左 Shift',ShiftRight:'右 Shift',Comma:',',Period:'.',Slash:'/',Semicolon:';',Quote:"'",Minus:'-',Equal:'='})[k]||k.replace(/^(Key|Digit)/,'').replace('Numpad','Num ')
}
function deviceName(c){
 if(c==='touch')return '触屏 · 摇杆'
 if(c.startsWith('pad'))return '手柄 '+c.at(-1)+' · A / RT'
 if(c==='bot')return '电脑'
 if(c==='mouse')return '鼠标 · 左键'
 const i=c==='keys1'?0:5
 const dirs=bindings.slice(i,i+4).map(keyTitle)
 const label=dirs.join('')==='WSAD'?'WASD':dirs.join('')
 return label+' · '+keyTitle(bindings[i+4])
}
function note(msg){
 clearTimeout(toastTimer)
 $('#toast').textContent=msg
 $('#toast').hidden=false
 toastTimer=setTimeout(()=>$('#toast').hidden=true,3000)
}
function button(action,label,cls='',disabled=false){
 return `<button class="btn ${cls}" data-cmd="${action}" ${disabled?'disabled':''}>${label}</button>`
}
function modal(type,title,body,foot,locked=false){
 dialog=type
 pendingKey=-1
 $('#panelTitle').textContent=title
 $('#panelBody').innerHTML=body
 $('#panelFoot').innerHTML=foot
 $('#closePanel').hidden=locked
 veil.hidden=false
 document.querySelectorAll('header,footer,main,#match').forEach(e=>e.inert=true)
 $('.panel').scrollTop=0
 const el=$('#panelFoot .primary:not([disabled])')||$('#panelFoot button:not([disabled])')
 el?.focus({preventScroll:true})
}
function hide(){
 dialog=''
 pendingKey=-1
 veil.hidden=true
 document.querySelectorAll('header,footer,main,#match').forEach(e=>e.inert=false)
}
const supplies={
 laser:'2 发直射，能贯穿多辆车，遇墙停止。',rapid:'14 发连射，可以短时间封锁出口。',
 spread:'两次扇形齐射，每次打出五枚炮弹。',missile:'车身停下，用转向键、摇杆或鼠标制导。',
 gravity:'在炮口前生成引力场，持续 3 秒，影响双方炮弹。',
 shield:'自动生效 2.5 秒，反弹实体炮弹，阻挡激光。',
 cloak:'自动隐身 4 秒，移动留下履带印，开炮或持旗现身。',
 rail:'锁定炮口 0.8 秒，沿红线贯穿墙壁与护盾。'
}
function guide(){
 modal('guide','玩法说明',`
 <h3>借墙反弹，抢先拿下 5 分</h3>
 <p>倒计时先看补给箱，抢武器或封住对手的路。回合结束时，亮线重画最后一炮，白点是反弹位置，叉号是命中点。</p>
 <p>击中一次就出局，自己的炮弹反弹回来也能击毁自己。只剩一辆坦克时停止开火，躲过最后 1 秒的余弹才能得分。全灭算平局。</p>
 <div class="line"><strong class="grow">键盘 1</strong>${deviceName('keys1')}</div>
 <div class="line"><strong class="grow">键盘 2</strong>${deviceName('keys2')}</div>
 <div class="line"><strong class="grow">鼠标</strong>指针引导方向，左键开火</div>
 <p>前后键进退，左右键转向。按住开火键连续发射。将指针移至车身上可停下。按 Esc 打开菜单。</p>
 <h3 style="margin-top:18px">补给图鉴</h3>
 <div class="supplygrid">${Object.entries(supplies).map(([key,text])=>`<div><canvas width="96" height="96" data-kind="${key}"></canvas><div><b>${weapon[key]}</b><small>${text}</small></div></div>`).join('')}</div>`,
 button('back','知道了','primary'))
 for(const c of document.querySelectorAll('canvas[data-kind]'))drawBadge(c,c.dataset.kind)
}
function settings(){
 modal('settings','按键设置',`
 <div class="binding"><span></span><b class="grow">键盘 1</b><b class="grow">键盘 2</b></div>`+
 fields.map((label,i)=>`<div class="binding"><span>${label}</span>${[i,i+5].map(n=>`<button data-cmd="bind" data-n="${n}" class="bind">${keyTitle(bindings[n])}</button>`).join('')}</div>`).join('')+
 '<p>点击按键后按下新键。两套键盘不能重复占用同一个键。Esc 取消改键。</p>',
 button('defaults','恢复默认')+button('back','完成','primary'))
}
function setup(type,controls){
 setupType=type
 pick=controls||devices.slice(0,type==='local'?2:1)
 const counts=type==='solo'?[]:type==='local'?[2,3]:[1,2,3]
 const hints={solo:'选择操作方式，和电脑对战。',local:'每人选择一套操作，使用鼠标的玩家用左键开火。',lan:'先选这台电脑的人数。创建后，把房间链接发给同一局域网的朋友。',join:'选择这台电脑上的玩家人数和操作方式。',edit:'更改后，其他设备会自动看到最新席位。'}
 const actions={solo:'开始对战',local:'开始对战',lan:'创建房间',join:'加入房间',edit:'保存席位'}
 if(pick.includes('touch'))hints[type]+=' 横屏体验更好，左摇杆移动，右键开火。'
 if(pick.some(c=>c.startsWith('pad')))hints[type]+=window.isSecureContext?' 请先按手柄任意键。左摇杆或方向键驾驶，A / RT 开火。':' 此地址可能限制手柄，请在房主电脑用 localhost 打开。'
 const tabs=counts.length?`<h3>本机玩家</h3><div class="segment">${counts.map(n=>`<button data-cmd="num" data-n="${n}" class="${n===pick.length?'on':''}">${n} 人</button>`).join('')}</div>`:''
 modal('setup',titles[type],(['join','edit'].includes(type)?'':chooser(variant))+tabs+pick.map((c,i)=>`<div class="assign"><b style="--pc:${COLORS[i]}">0${i+1}</b><span>玩家 ${i+1}</span>
 <select aria-label="玩家 ${i+1} 操作" data-index="${i}">${devices.map(d=>`<option value="${d}" ${d===c?'selected':''}>${deviceName(d)}</option>`).join('')}</select></div>`).join('')+
 `<div class="note">${hints[type]}</div>`,
 button('back','返回')+button('connect',actions[type],'primary wide'))
}
$('#panelBody').addEventListener('change',e=>{
 if(e.target.tagName!=='SELECT')return
 const i=Number(e.target.dataset.index), other=pick.indexOf(e.target.value)
 if(other>=0)pick[other]=pick[i]
 pick[i]=e.target.value
 setup(setupType,pick)
})
function lobby(){
 const {players,links,mine,host,notice}=room
 const seats=players.map(p=>`<div class="seat ${mine.includes(p.id)?'active':''}">
 <span class="slot" style="--pc:${COLORS[p.id]}">${player(p.id)}</span><b class="grow">${mine.includes(p.id)?'本机 · '+deviceName(p.control):'设备 '+p.device}</b>
 <small>${p.device===1?'房主端　':''}${p.score} 分</small></div>`).join('')
 const share=links.map((url,i)=>`<div class="url"><input aria-label="房间地址" readonly value="${escapeText(url)}"><button data-cmd="copy" data-n="${i}" class="btn">复制链接</button></div>`).join('')
 const selection=host?chooser(room.rules):`<h3>${rules[room.rules][0]}</h3><p>${rules[room.rules][1]}</p>`
 const intro=host?`<h3>同一局域网内，用浏览器打开以下地址</h3>${share}`:'<h3>已加入房间，等待房主开始</h3>'
 const detail=notice||((links[0]||'').startsWith('http://127.')?'当前只有本机可以加入。':'')
 modal('lobby',`局域网大厅　${players.length} / 6`,selection+intro+seats+(detail?`<div class="note">${escapeText(detail)}</div>`:''),
 button('exit',host?'解散房间':'离开房间','danger')+button('edit','本机席位')+
 (host?button('start','开始对战','primary',players.length<2):''),true)
}
function pauseMenu(){
 if(!room||dialog||game?.phase==='finished')return
 clearInput()
 const lan=room.mode==='lan'
 if(!lan)send({op:'pause',value:true})
 modal('pause',lan?'对战菜单':'已暂停',lan?'<p>局域网对战仍在进行。退出会结束当前回合。</p>':
 '<p>按 Esc 继续游戏。重新开始会清空本场比分。</p>',
 button('exit',lan&&room.host?'解散房间':'退出对战','danger')+
 (room.host?lan?button('lobby','回大厅'):button('restart','重新开始'):'')+button('back','继续','primary'))
}
function victor(g){
 if(g.winner===null)return '平局'
 if(g.mode==='teams')return ['橙队','蓝队'][g.tanks.find(t=>t.id===g.winner).team]
 return who(g.winner)
}
function results(){
 const order=[...game.tanks].sort((a,b)=>b.score-a.score)
 modal('final',`${victor(game)} 赢得比赛`,order.map((t,i)=>`<div class="line"><span>${i+1}</span><strong class="grow" style="color:${COLORS[t.id]}">${game.mode==="teams"?(t.team?"蓝队 · ":"橙队 · "):""}${who(t.id)}</strong><b>${t.score} ${game.flag?"秒":"分"}</b></div>`).join('')+
 (room.host?'':'<p>等待房主开始下一场。</p>'),
 button('exit',room.mode==='lan'&&room.host?'解散房间':'退出比赛')+
 (room.host?(room.mode==='lan'?button('lobby','回大厅'):'')+button('restart','再来一局','primary'):''),true)
}


function send(data){
 if(socket?.readyState===WebSocket.OPEN)socket.send(JSON.stringify(data))
}
function disconnect(reason=''){
 clearTimeout(connectTimer)
 const old=socket
 if(room){setupType=room.host?room.mode:'join';pick=myControls()}
 socket=null
 old?.close()
 room=game=null
 arena.reset()
 clearInput()
 $('#match').hidden=true
 document.body.dataset.page='home'
 hide()
 if(reason) modal('lost','连接提示',`<p>${escapeText(reason)}</p>`,button('home','返回')+button('retry','重新连接','primary'))
 else if(guestToken&&!localHost)setup('join')
}
function connect(){
 if(setupType==='edit'){
  send({op:'controls',controls:pick})
  lobby()
  return
 }
 const ws=socket=new WebSocket(`ws://${location.host}/ws`)
 modal('waiting','正在连接','<p>正在准备对局…</p>',button('back','取消'))
 connectTimer=setTimeout(()=>{if(socket===ws&&!room)disconnect('连接超时，请检查房主是否在线、设备是否可以互访。')},8000)
 ws.onopen=()=>{
  if(ws!==socket)return
  send(setupType==='join'?{op:'join',token:guestToken,controls:pick}:{op:'open',mode:setupType,controls:pick,rules:variant})
 }
 ws.onclose=()=>{if(socket===ws)disconnect('连接已断开。请检查启动器是否仍在运行，或让房主重新分享房间链接。')}
 ws.onmessage=e=>{
  if(ws!==socket)return
  const msg=JSON.parse(e.data)
  if(msg.type==='room'){
   clearTimeout(connectTimer)
   const before=room
   room=msg
   if(room.host)variant=room.rules
   if(room.state==='lobby'){
    clearInput()
    game=null
    document.body.dataset.page='home'
    $('#match').hidden=true
    if(dialog!=='setup'||setupType!=='edit'||before?.state==='playing')lobby()
    return
   }
   if(msg.paused || (before?.paused && dialog!=='pause'))return
   game=null
   previousScore=previousBanner=''
   lastEvent=0
   clearInput()
   arena.reset()
   hide()
   document.body.dataset.page='match'
   $('#match').hidden=false
   $('#banner').hidden=true
   $('.matchtype').textContent=rules[room.rules][0]
   $('#match').style.setProperty('--tint',rules[room.rules][2])
   canvas.classList.toggle('aim',myControls().includes('mouse'))
   $('#deck').hidden=!myControls().includes('touch')
  }else if(msg.type==='frame'){
   if(room?.state==='playing')frame(msg.game)
  }else if(msg.type==='closed'||!room){
   disconnect(msg.message||'连接失败')
  }else if(msg.type==='error')note(msg.message)
 }
}
function myControls(){
 return room.mine.map(id=>room.players.find(p=>p.id===id).control)
}
function who(id){return room.mode==='solo'&&room.rules!=='teams'&&id===1?'电脑':player(id)}
function highlight(g){
 if(g.flag)return '累计持旗 20 秒'
 const hits=g.replay||[]
 if(!hits.length)return '准备下一轮'
 if(hits.length>1)return g.winner===null?'同归于尽':new Set(hits.map(h=>h.owner)).size===1?'一炮多杀':'同时命中'
 const {owner,target,path,kind}=hits[0],n=hits[0].banks?.length??(path.length-2)
 if(owner===target)return who(owner)+' 被自己的回弹击中'
 return who(owner)+' '+(n?n+' 次反弹':weapon[kind])+'击中 '+who(target)
}
function frame(g){
 const previous=game
 game=g
 arena.push(g,room.mine)
 for(const e of g.events){
  if(e.id<=lastEvent)continue
  lastEvent=e.id
  if(e.age<.16)fx(e.weapon==='missile'&&e.kind==='shot'?'missile':e.weapon==='rail'&&e.kind==='laser'?'rail':e.kind)
 }
 const s=g.tanks.map(t=>`${t.id}/${t.score}/${t.alive}/${status(t,g)}`).join(';')
 if(s!==previousScore){
  $('#score').innerHTML=g.tanks.map(t=>{
   const p=room.players.find(v=>v.id===t.id)
   const desc=room.mine.includes(t.id)?deviceName(p.control):p.control==='bot'?'AI':'设备 '+p.device
   const prefix=g.mode==='teams'?(t.team?'蓝 · ':'橙 · '):''
   return `<div class="scorecard ${t.alive?'':'out'}" style="--pc:${COLORS[t.id]}"><span class="num">${player(t.id)}</span><div class="stats"><b>${prefix+status(t,g)}</b><span>${desc}</span></div><b class="pts">${t.score}${g.flag?'s':''}</b></div>`
  }).join('')
  previousScore=s
 }
 $('#roundText').textContent=g.flag?(g.flag.carrier==null?'争夺金旗':who(g.flag.carrier)+' 持旗'):experiments[g.experiment]||'第 '+String(g.round).padStart(2,'0')+' 回合'
 const tip=$('#roundTip')
 tip.textContent=g.phase==='settle'?`躲避余弹 ${g.time.toFixed(1)} s`:g.flag?'累计 20 秒':'先得 5 分'
 const label=g.phase==='countdown'?String(Math.ceil(g.time)):
    ['result','finished'].includes(g.phase)?g.winner===null?'平局':victor(g)+(g.flag?' 获胜':'  +1'):''
 if(label!==previousBanner){
  previousBanner=label
  const b=$('#banner')
  b.hidden=!label
  b.className=g.phase==='countdown'?'count':''
  b.innerHTML=label?`<strong>${label}</strong><small>${g.phase==='countdown'?(weapon[g.feature]||experiments[g.experiment]||rules[g.mode][0])+' · 准备开火':highlight(g)}</small>`:''
  if(label)fx(g.phase==='countdown'?'count':'start')
 }
 if(g.phase==='finished'&&previous?.phase!=='finished'){
  clearInput()
  setTimeout(()=>{if(game===g)results()},1500)
 }
 if(g.phase==='live'&&previous?.phase==='countdown')fx('start')
}
let aimChanged=false, lastAimUpdate=0
function input(){
 aimChanged=false
 if(!room||room.state!=='playing'||!game||room.paused||game.phase==='finished')return
 const keys=myControls().map((c,i)=>{
  if(c==='touch'){
   const tank=game.bullets.find(b=>b.owner===room.mine[i]&&b.kind==='missile')||game.tanks.find(t=>t.id===room.mine[i])
   const {x,y,s}=stick
   return tank&&Math.hypot(x,y)>.16?{x:tank.x+x,y:tank.y+y,s}:{s}
  }
  if(c.startsWith('pad'))return padKeys(c)
  if(c==='mouse')return aim?{...aim,s:fire}:{s:false}
  const offset=c==='keys1'?0:5,pressed=n=>down.has(bindings[offset+n])
  return {f:pressed(0)-pressed(1),t:pressed(3)-pressed(2),s:pressed(4)}
 })
 send({op:'input',keys})
}
function clearInput(){
 resetStick()
 down.clear();aim=null;fire=false
 input()
}
setInterval(input,150)
if(localHost)setInterval(()=>fetch('/health',{cache:'no-store'}).catch(()=>{}),20000)
function draw(t){
 if(game&&!dialog&&document.hasFocus()&&t-lastPoll>=16){
  lastPoll=t
  const state=myControls().filter(c=>c.startsWith('pad')).map(padKeys)
  const signature=JSON.stringify(state)
  if(signature!==lastPads||stick.x||stick.y){lastPads=signature;input()}
 }
 if(aimChanged&&t-lastAimUpdate>=16){lastAimUpdate=t;input()}
 if(game&&!room.paused)arena.draw(t)
 requestAnimationFrame(draw)
}
requestAnimationFrame(draw)
function lostFocus(){
 clearInput()
 if(game&&room.mode!=='lan')pauseMenu()
}
addEventListener('blur',lostFocus)
addEventListener('pagehide',()=>{
 if(!socket)return
 send({op:'leave'})
 socket.close(1000)
})
document.addEventListener('visibilitychange',()=>{if(document.hidden)lostFocus()})
function pointer(e){
 if((e.pointerType==='touch'&&room&&myControls().includes('touch'))||!game||dialog||!myControls().includes('mouse'))return
 if(e.type==='pointerdown')initAudio()
 aim=arena.point(e.clientX,e.clientY)
 aimChanged=true
 if(aim.x<0||aim.x>game.w||aim.y<0||aim.y>game.h){aim=null;fire=false;input();return}
 if(e.type==='pointerdown'&&e.button===0){fire=true;input()}
}
canvas.onpointermove=pointer
canvas.onpointerdown=pointer
canvas.onpointerleave=()=>{if(aim){aim=null;fire=false;input()}}
addEventListener('pointerup',()=>{if(fire){fire=false;input()}})
canvas.oncontextmenu=e=>e.preventDefault()
function back(){
 if(pendingKey!==-1){settings();return}
 if(dialog==='pause'&&room.mode!=='lan')send({op:'pause',value:false})
 if(dialog==='switch'){lobby();return}
 if(dialog==='lobby'||dialog==='final'||(dialog==='lost'&&!localHost&&!guestToken))return
 if(dialog==='setup'&&setupType==='edit'){lobby();return}
 if(dialog==='waiting'){disconnect();return}
 if(dialog==='setup'&&guestToken&&!localHost){note('请使用房主的链接加入游戏');return}
 if(dialog==='lost'&&guestToken&&!localHost){setup('join');return}
 hide()
}
function select(i){
 if(selected!==i)fx('select')
 selected=i
 modes.forEach((b,n)=>b.classList.toggle('selected',n===i))
}
modes.forEach((btn,i)=>{
 btn.onpointerenter=()=>select(i)
 btn.onfocus=()=>select(i)
})
async function dispatch(cmd,el){
 const n=Number(el?.dataset.n)
 switch(cmd){
  case 'sound':toggleSound();return
  case 'fullscreen':
   try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}
   catch{note('请用 F11 切换全屏')}
   break
  case 'solo':case 'local':case 'lan': setup(cmd);break
  case 'rule':
   if(dialog==='lobby'){
    if(el.dataset.rule===room.rules)return
    if(room.players.some(p=>p.score)){
     modal('switch','切换玩法',`<p>切换到「${rules[el.dataset.rule][0]}」会清空当前比分。</p>`,button('cancelRule','取消')+button('applyRule','切换并清零','primary'),true)
     $('#panelFoot .primary').dataset.rule=el.dataset.rule
    }else send({op:'rules',rules:el.dataset.rule})
    return
   }
   variant=el.dataset.rule
   setup(setupType,pick);return
  case 'cancelRule':lobby();return
  case 'applyRule':send({op:'rules',rules:el.dataset.rule});return
  case 'edit':setup('edit',myControls());break
  case 'num':setup(setupType,[...pick,...devices.filter(d=>!pick.includes(d))].slice(0,n));break
  case 'connect':connect();break
  case 'guide':guide();break
  case 'settings':settings();break
  case 'bind':
   document.querySelectorAll('.bind').forEach((btn,i)=>{
    btn.classList.toggle('wait',Number(btn.dataset.n)===n)
    btn.textContent=Number(btn.dataset.n)===n?'请按键':keyTitle(bindings[btn.dataset.n])
   })
   pendingKey=n;break
  case 'defaults':bindings=defaults.slice();try{localStorage.removeItem('bindings')}catch{}settings();break
  case 'copy':{
   const box=el.previousElementSibling
   box.select()
   try{await navigator.clipboard.writeText(box.value);note('已复制房间链接')}
   catch{note('地址已选中，请按 Ctrl+C 复制')}
   break
  }
  case 'esc':pauseMenu();break
  case 'exit':case 'home':disconnect();break
  case 'retry':setup(setupType,pick);break
  case 'back':back();break
  case 'restart':case 'start':case 'lobby':send({op:cmd});break
 }
}
document.addEventListener('click',e=>{
 const btn=e.target.closest('button[data-cmd]')
 if(!btn||btn.disabled)return
 initAudio()
 if(btn.dataset.cmd!=='sound')fx('click')
 dispatch(btn.dataset.cmd,btn)
})
addEventListener('keydown',e=>{
 const code=e.code
 if(e.ctrlKey||e.altKey||e.metaKey)return
 if(e.code==='Tab'&&game&&!dialog){e.preventDefault();return}
 if(code==='Escape'){
  e.preventDefault()
  if(!e.repeat){if(dialog)back();else if(game)pauseMenu()}
  return
 }
 if(pendingKey!==-1){
  e.preventDefault()
  if(e.repeat)return
  if(!validKey(code)){note('请选择字母、数字、方向键、Shift 或空格等操作键');return}
  if(bindings.includes(code)&&bindings[pendingKey]!==code){note('这个键已被使用，请换一个');return}
  bindings[pendingKey]=code
  try{localStorage.setItem('bindings',JSON.stringify(bindings))}catch{note('浏览器限制存储，改键仅本次有效')}
  settings()
  return
 }
 if(dialog)return
 if(game){
  if(bindings.includes(code)){
   e.preventDefault()
   if(!e.repeat){down.add(code);input()}
  }
 }else if(!room){
  if(code==='ArrowDown'||code==='ArrowUp'){
   e.preventDefault()
   modes[(selected+(code==='ArrowUp'?2:1))%3].focus()
  }else if(code==='Enter'&&!e.repeat&&!e.target.closest('button')){
   e.preventDefault();modes[selected].click()
  }
 }
})
addEventListener('keyup',e=>{if(down.delete(e.code))input()})
if(guestToken)setup('join')
else if(!localHost)modal('lost','缺少邀请链接','请向房主索取完整的局域网房间链接。','',true)
let lastPoll=0,lastPads=''
const stick={x:0,y:0,s:false}
const owners=new Map()
function resetStick(){
 owners.clear()
 Object.assign(stick,{x:0,y:0,s:false})
 $('#stick i').style.transform=''
 $('#trigger').classList.remove('held')
}
for(const el of [$('#stick'),$('#trigger')]){
 const moving=el.id==='stick'
 function update(e){
  if(owners.get(el)!==e.pointerId)return
  if(moving){
   const r=el.getBoundingClientRect(),x=e.clientX-r.left-r.width/2,y=e.clientY-r.top-r.height/2
   const radius=r.width*.34,scale=Math.max(radius,Math.hypot(x,y))
   stick.x=x/scale;stick.y=y/scale
   el.firstElementChild.style.transform='translate('+stick.x*radius+'px,'+stick.y*radius+'px)'
  }else{
   stick.s=true;el.classList.add('held')
  }
 }
 el.onpointerdown=e=>{
  if(dialog||owners.has(el))return
  e.preventDefault();initAudio()
  owners.set(el,e.pointerId);el.setPointerCapture(e.pointerId)
  update(e);input()
 }
 el.onpointermove=update
 el.onpointerup=el.onpointercancel=el.onlostpointercapture=e=>{
  if(owners.get(el)!==e.pointerId)return
  owners.delete(el)
  if(moving){stick.x=stick.y=0;el.firstElementChild.style.transform=''}
  else{stick.s=false;el.classList.remove('held')}
  input()
 }
 el.oncontextmenu=e=>e.preventDefault()
}
function padKeys(c){
 if(dialog||!document.hasFocus())return {}
 let pad
 try{pad=navigator.getGamepads?.()[Number(c.at(-1))-1]}catch{}
 if(!pad)return {f:0,t:0,s:false}
 const press=i=>!!pad.buttons[i]?.pressed
 const axis=v=>Math.abs(v)>.32?Math.sign(v):0
 return {f:press(12)-press(13)||-axis(pad.axes[1]),t:press(15)-press(14)||axis(pad.axes[0]),s:press(0)||press(7)}
}
addEventListener('gamepadconnected',e=>note('手柄 '+(e.gamepad.index+1)+' 已连接'))
addEventListener('gamepaddisconnected',e=>{input();note('手柄 '+(e.gamepad.index+1)+' 已断开')})
