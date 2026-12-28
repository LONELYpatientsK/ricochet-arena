const paths = {
 volume:'M3 9h4l5-4v14l-5-4H3z M16 8q4 4 0 8 M19 5q7 7 0 14',
 muted:'M3 9h4l5-4v14l-5-4H3z M16 10l5 5m0-5-5 5',
 expand:'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5',
 shrink:'M4 9h5V4m6 0v5h5M4 15h5v5m6 0v-5h5',
 settings:'M10 2h4l.6 2.7 2.2 1.2 2.6-.8 2 3.4-2 2v3l2 2-2 3.4-2.6-.8-2.2 1.2L14 22h-4l-.6-2.7-2.2-1.2-2.6.8-2-3.4 2-2v-3l-2-2 2-3.4 2.6.8 2.2-1.2z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0',
 next:'M8 6l6 6-6 6m6-12 6 6-6 6',
 single:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M1 12h5m12 0h5M12 1v5m0 12v5M13.7 12a1.7 1.7 0 1 1-3.4 0 1.7 1.7 0 1 1 3.4 0',
 people:'M12.5 8a3.6 3.6 0 1 1-7.2 0 3.6 3.6 0 1 1 7.2 0 M2 20v-1a5 5 0 0 1 5-5h4a5 5 0 0 1 5 5v1M16 4.5a3.6 3.6 0 0 1 0 7M18 14a5 5 0 0 1 4 5v1',
 network:'M9 3h6v5H9zM2 16h7v5H2zm13 0h7v5h-7zM12 8v4m-7 4v-4h14v4',
 book:'M3 4h6l3 2 3-2h6v15h-6l-3 2-3-2H3z M12 6v15',
 menu:'M4 6h16M4 12h16M4 18h16',close:'M5 5l14 14m0-14L5 19'
}
function icon(el,name) {
 el.innerHTML=`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`
}
document.querySelectorAll('[data-icon]').forEach(el=>icon(el,el.dataset.icon))
let audio,noise,enabled=true
try{enabled=localStorage.getItem('sound')!=='off'}catch{}
function updateIcons(){
 for(const b of document.querySelectorAll('[data-cmd="sound"]')){
  b.ariaLabel=b.title=enabled?'关闭音效':'开启音效'
  icon(b,enabled?'volume':'muted')
 }
 for(const b of document.querySelectorAll('[data-cmd="fullscreen"]')){
  b.ariaLabel=b.title=document.fullscreenElement?'退出全屏':'全屏'
  icon(b,document.fullscreenElement?'shrink':'expand')
 }
}
updateIcons()
document.addEventListener('fullscreenchange',updateIcons)
function initAudio(){
 if(!window.AudioContext || !enabled)return
 if(!audio){
  audio=new AudioContext()
  noise=audio.createBuffer(1,audio.sampleRate*.5,audio.sampleRate)
  let samples=noise.getChannelData(0)
  for(let i=0;i<samples.length;i++)samples[i]=Math.random()*2-1
 }
 if(audio.state==='suspended')audio.resume().catch(()=>{})
}
function effect(a,b,len,vol,grit=false){
 const t=audio.currentTime,g=audio.createGain()
 const src=grit?audio.createBufferSource():audio.createOscillator()
 let filter=src
 if(grit){
  src.buffer=noise
  filter=audio.createBiquadFilter()
  filter.type='lowpass'
  src.connect(filter)
 }
 filter.frequency.setValueAtTime(a,t)
 filter.frequency.exponentialRampToValueAtTime(b,t+len)
 g.gain.setValueAtTime(0,t)
 g.gain.linearRampToValueAtTime(vol,t+.005)
 g.gain.exponentialRampToValueAtTime(.0001,t+len)
 filter.connect(g).connect(audio.destination)
 src.start(t);src.stop(t+len)
}
function fx(name){
 if(!enabled||!audio||document.hidden)return
 switch(name){
  case 'charge':effect(125,1440,.79,.053);break
  case 'gravity':effect(470,54,.44,.1);effect(2700,240,.42,.17,true);break
  case 'missile':effect(165,52,.33,.1);effect(1400,4800,.4,.23,true);break
  case 'rail':effect(700,42,.39,.15);effect(4800,330,.45,.35,true);break
  case 'bounce': effect(1650,670,.07,.032);break
  case 'laser': effect(1740,105,.28,.095);break
  case 'explosion':effect(149,35,.36,.24);effect(4500,190,.5,.38,true);break
  case 'shot':effect(220,48,.14,.17);effect(3600,420,.17,.16,true);break
  case 'pickup':effect(385,1380,.18,.11);break
  case 'select':effect(750,545,.07,.05);break
  case 'start':effect(270,710,.2,.09);break
  case 'count':effect(560,485,.12,.07);break
  default:effect(390,150,.11,.1)
 }
}
function toggleSound(){
 enabled=!enabled
 try{localStorage.setItem('sound',enabled?'on':'off')}catch{}
 updateIcons();initAudio();fx('select')
}
function embers(){
 const c=document.querySelector('#embers'),ctx=c.getContext('2d')
 if(matchMedia('(prefers-reduced-motion: reduce)').matches)return
 const dots=Array.from({length:65},()=>[Math.random(),Math.random(),Math.random()+.45])
 let last=0
 function frame(t){
  requestAnimationFrame(frame)
  if(document.body.dataset.page!=='home'||t-last<35)return
  last=t
  if(c.width!==innerWidth||c.height!==innerHeight){c.width=innerWidth;c.height=innerHeight}
  ctx.clearRect(0,0,c.width,c.height)
  for(const [u,v,s] of dots){
   let pct=(v+t*.000058*s)%1
   let x=u*c.width-pct*180, y=c.height*(1-pct*.59)
   ctx.strokeStyle=`rgba(255,157,65,${Math.sin(Math.PI*pct)*.65})`
   ctx.lineWidth=s;ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x+s*3,y+s*1.8);ctx.stroke()
  }
 }
 requestAnimationFrame(frame)
}
embers()
window.soundFX={fx,initAudio,toggleSound}
