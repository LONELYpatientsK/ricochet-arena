// The map uses cells. Vehicle and pickup artwork uses hundredths of a cell.
export const COLORS = ['#ff7539', '#4dcfff', '#e7d64f', '#7ee3a1', '#c59aff', '#ff789e'];
const INK = '#091019';
const POWER = { laser: '#4cefff', spread: '#ffd45a', rapid: '#ff6179' };
const TAU = Math.PI * 2, PAD = .14, FRAME = 1000 / 30;
const mix = (a, b, t) => a + (b - a) * t;
const angle = (a, b) => Math.atan2(Math.sin(b - a), Math.cos(b - a));
const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));

function rect(c, color, x, y, w, h) {
  c.fillStyle = color;
  c.fillRect(x, y, w, h);
}

function dot(c, color, x, y, r) {
  c.beginPath();
  c.arc(x, y, r, 0, TAU);
  c.fillStyle = color;
  c.fill();
}

function stroke(c, color, width) {
  c.strokeStyle = color;
  c.lineWidth = width;
  c.stroke();
}

function path(c, points) {
  c.beginPath();
  c.moveTo(points[0], points[1]);
  for (let i = 2; i < points.length; i += 2) c.lineTo(points[i], points[i + 1]);
}

function panel(c, color, points, border = 0) {
  path(c, points);
  c.closePath();
  c.fillStyle = color;
  c.fill();
  if (border) stroke(c, INK, border);
}

function bevel(c, x, y, w, h, cut, color, border = 0) {
  panel(c, color, [x + cut,y, x+w-cut,y, x+w,y+cut, x+w,y+h-cut,
    x+w-cut,y+h, x+cut,y+h, x,y+h-cut, x,y+cut], border);
}

function halo(c, x, y, r, color) {
  const g = c.createRadialGradient(x,y,0, x,y,r);
  g.addColorStop(0, color);
  g.addColorStop(1, color.slice(0,7) + '00');
  rect(c, g, x-r, y-r, r*2, r*2);
}

// Seeded surface details stay in the same places after a resize.
function floor(c, w, h) {
  let seed = w * 31 + h;
  const rand = () => (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
  const base = c.createRadialGradient(w*.44,h*.38,0, w*.5,h*.5,w*.62);
  base.addColorStop(0, '#2b3945');
  base.addColorStop(.63, '#222f3a');
  base.addColorStop(1, '#15212c');
  rect(c, base, 0, 0, w, h);
  for (let y = 0; y < h; ++y) {
    for (let x = 0; x < w; ++x) {
      c.save();
      c.translate(x,y);
      if (rand() < .4) rect(c,'#9ecfee06',0,0,1,1);
      rect(c,'#0a141eaa',0,0,1,.013);
      rect(c,'#0a141eaa',0,0,.013,1);
      rect(c,'#c2e2ff18',.013,.013,.987,.009);
      rect(c,'#c2e2ff18',.013,.013,.009,.987);
      rect(c,'#b0d6ff09',0,.5,1,.009);
      rect(c,'#b0d6ff09',.5,0,.009,1);
      for (let i = 0; i < 4; i++) {
        c.translate(1,0);
        c.rotate(Math.PI/2);
        path(c,[.08,.17, .08,.08, .17,.08]);
        stroke(c,'#b9d7ea26',.012);
        dot(c,'#95aec535',.13,.137,.016);
        dot(c,'#0d1720aa',.13,.128,.016);
      }
      for (let i = 0; i < 19; ++i) {
        const u = rand()*.84+.03, v = rand()*.94+.03;
        path(c, [u, v, u+rand()**4*.13, v-rand()*.025]);
        stroke(c, i&1 ? '#adcde712' : '#00000025',.005+rand()*.011);
      }
      if (rand() < .09) {
        for (let i = 0; i < 5; ++i) {
          const v = .33 + .073*i;
          rect(c,'#9bc2dc22',.31,v+.013,.38,.033);
          rect(c,'#111b25b0',.31,v,.38,.033);
        }
      }
      c.restore();
    }
  }
}

function barricade(c, x, y, length, rot) {
  c.save();
  c.translate(x,y);
  c.rotate(rot);
  rect(c, INK, 0,-.055,length,.11);
  for (let i = .045; i < length - .085; i+=.116) {
    panel(c,'#f5b83e',[i,-.043, i+.067,-.043, i+.02,.043, i-.047,.043]);
  }
  rect(c,'#fff7c166',0,-.044,length,.014);
  rect(c,'#00000060',0,.022,length,.022);
  c.restore();
}

function map(c, { w,h,walls }) {
  floor(c,w,h);
  const junctions = new Map();
  const segments = new Path2D();
  for (const [x,y,u,v] of walls) {
    segments.moveTo(x,y);
    segments.lineTo(u,v);
    const mask = x === u ? 1 : 2;
    for (const [i,j] of [[x,y],[u,v]]) {
      const key = j*(w+1)+i;
      const joint = junctions.get(key) || { x:i, y:j, mask:0, count:0 };
      joint.count++;
      joint.mask |= mask;
      junctions.set(key,joint);
    }
  }
  c.lineCap = 'square';
  function layer(width, dy, color) {
    c.save();
    c.translate(0,dy);
    c.strokeStyle = color;
    c.lineWidth = width;
    c.stroke(segments);
    c.restore();
  }
  // Stroke entire passes, keeping all T-junctions joined and free of seams.
  layer(.135,.056,'#03091142');
  layer(.108,.046,'#03091180');
  layer(.102,.013,'#0a1018');
  layer(.081,.022,'#526779');
  layer(.078,0,'#c1d0d7');
  layer(.061,-.009,'#f1f6ed');
  layer(.055,0,'#a1b2be');
  layer(.032,-.007,'#c4d1d7');
  for (const {x,y,mask,count} of junctions.values()) {
    if (count === 2 && mask !== 3) {
      const vertical = mask === 1;
      const a = vertical ? .039 : .01, b = vertical ? .01 : .039;
      rect(c,'#394d5c88',x-a,y-b,a*2,b*2);
      continue;
    }
    bevel(c,x-.053,y-.049,.106,.101,.018,'#617584',.012);
    rect(c,'#e0e5e2',x-.033,y-.046,.066,.013);
    dot(c,INK,x,y,.022);
    dot(c,'#a4b6c1',x,y-.004,.012);
  }
  for (const x of [.14,w-1.12]) for (const y of [0,h]) barricade(c,x,y,.98,0);
  for (const x of [0,w]) for (const y of [h*.5-.47]) barricade(c,x,y,.94,Math.PI*.5);
}

// Shared silhouettes on the crates and on an armed turret.
function emblem(c, kind, color) {
  if (kind === 'laser') {
    panel(c,color,[-1,-10, 8,-10, 1,-2, 8,-2, -5,11, -2,2, -8,2]);
  } else if (kind === 'spread') {
    for (const a of [-.66,0,.66]) {
      c.save();
      c.translate(0,7);
      c.rotate(a);
      panel(c,color,[-1.9,-5,-1.9,-14,0,-17.5,1.9,-14,1.9,-5]);
      c.restore();
    }
  } else if (kind === 'rapid') {
    for (const y of [-6.5,.5,7.5]) {
      panel(c,color,[-8,y,-8,y+4,0,y,8,y+4,8,y,0,y-4]);
    }
  }
}

function traceShot(c,hit,progress) {
  const points=hit.path, color=COLORS[hit.owner];
  const lengths=points.slice(1).map(([x,y],i)=>Math.hypot(x-points[i][0],y-points[i][1]));
  let left=lengths.reduce((a,b)=>a+b,0)*progress;
  c.save();
  c.lineCap=c.lineJoin='round';
  let [x,y]=points[0];
  c.beginPath();
  c.moveTo(x,y);
  let reached=0;
  for(let i=0;i<lengths.length;i++){
    const part=lengths[i]?Math.min(1,left/lengths[i]):1;
    x=mix(x,points[i+1][0],part);
    y=mix(y,points[i+1][1],part);
    c.lineTo(x,y);
    if(part<1)break;
    reached++;
    left-=lengths[i];
  }
  stroke(c,INK,.105);
  stroke(c,color,.062);
  stroke(c,'#fff8df',.018);
  dot(c,color,...points[0],.115);
  dot(c,INK,...points[0],.06);
  for(let i=1;i<=reached && i<points.length-1;i++){
    dot(c,INK,...points[i],.09);
    dot(c,'white',...points[i],.058);
  }
  if(progress<1)dot(c,'white',x,y,.085);
  else {
    c.translate(x,y);
    c.beginPath();
    for(const d of [-.12,.12]){c.moveTo(-.12,d);c.lineTo(.12,-d)}
    stroke(c,INK,.13);
    stroke(c,COLORS[hit.target],.082);
    stroke(c,'white',.032);
  }
  c.restore();
}

function crate(c, item, now) {
  const {x,y,kind} = item, color = POWER[kind];
  c.save();
  c.translate(x,y);
  c.scale(.01,.01);
  const pulse = .5+.5*Math.sin(now*.005+x+y);
  halo(c,0,0,39+4*pulse,color+'58');
  bevel(c,-18,-14,36,36,6,'#070d1699');
  bevel(c,-17,-16,34,35,5,'#384556',2.6);
  bevel(c,-16.7,-17.3,33.4,32,4.8,color,1.4);
  bevel(c,-13.8,-14.8,27.6,27.5,4,'#131f2a');
  rect(c,'#ffffff9e',-10,-17,20,1.45);
  for (const u of [-18,13.5]) {
    for (const v of [-12,4.5]) {
      rect(c,INK,u,v,4.5,6.5);
      rect(c,'#82909a',u+.6,v+.6,3.3,2.6);
    }
  }
  c.translate(0,-1.4);
  emblem(c,kind,color);
  c.restore();
}

function tank(c, t, travel) {
  const color = COLORS[t.id];
  c.save();
  c.translate(t.x, t.y);
  c.scale(.01,.01);
  c.lineJoin = 'round';
  c.translate(.8,2.5);
  c.rotate(t.a);
  bevel(c,-20,-18,41,37,6,'#02081290');
  c.rotate(-t.a);
  c.translate(-.8,-2.5);
  c.rotate(t.a);
  // Two linked treads with raised fenders, rear lights and headlamps.
  for (const s of [-1,1]) {
    c.save();
    c.scale(1,s);
    bevel(c,-18,8.8,36,9.5,2.7,'#384351',2.6);
    for (let x = -15 + (travel%4.8+4.8)%4.8; x < 15; x += 4.8) {
      rect(c,'#111a22',x,11.5,1.45,6.8);
      rect(c,'#94a1a8',x+1.45,16,.9,2);
    }
    bevel(c,-15,8,30,6.5,1.7,color,1.6);
    rect(c,'#ffffff88',-12,12.1,24,1.2);
    rect(c,'#fc493c',-17,10,2.3,4.2);
    rect(c,'#fff5bd',14.3,9.6,2.8,4.4);
    c.restore();
  }
  bevel(c,-18,-11.9,37,23.8,4.1,color,2.1);
  panel(c,'#17213355',[-18,-7,-13,-11,-13,11,-18,7]);
  panel(c,'#ffffff55',[13,-10,18,-7.3,18,7.3,13,10]);
  for (const x of [-16,-13.3]) rect(c,'#14212aba',x,-6,1.6,12);
  // The muzzle extends to the simulated firing point at x = 28.
  bevel(c,4,-3.4,23.7,6.8,1.5,'#95acb9',2.15);
  rect(c,'#e8f4fa',11,-2.3,12,1.55);
  rect(c,'#465766',11,1,12,1.6);
  bevel(c,21,-4.5,7.6,9,1.5,POWER[t.weapon] || color,1.9);
  rect(c,'#ffffff88',22,-3.1,4.7,1.7);
  rect(c,INK,27.1,-2.9,2,5.8);
  dot(c,INK,-.5,.6,11.5);
  bevel(c,-10.9,-10.8,23.5,21.6,5.6,color,1.9);
  panel(c,'#ffffff75',[-9.3,-5,-5.1,-9.7,6.7,-9.7,10.3,-6.4,-5.1,-6.4]);
  panel(c,'#0d142550',[-9,5.6,-5,9.7,6.8,9.7,10.4,5.3,5.5,7,-4,7]);
  if (POWER[t.weapon]) {
    dot(c,INK,0,0,8.5);
    c.rotate(Math.PI*.5);
    c.scale(.65,.65);
    emblem(c,t.weapon,POWER[t.weapon]);
  } else {
    dot(c,INK,-2.2,0,6.6);
    dot(c,'#556471',-2.2,0,4.9);
    dot(c,color,-2.5,-.6,4.15);
    rect(c,'#ffffffbd',-4.5,-3.6,4.6,1.3);
    panel(c,'#fffbe1',[4,-5.8,7,-5.8,11,0,7,5.8,4,5.8,7.7,0]);
  }
  c.restore();
}

function label(c, t, mine, px) {
  const font = clamp(px*.15,9,14);
  c.save();
  c.translate(t.x,t.y);
  c.scale(1/px,1/px);
  const y = -px*.265 - font*.5;
  c.font = '900 ' + font + 'px "Segoe UI", Arial, sans-serif';
  c.textAlign = 'center';
  c.textBaseline = 'middle';
  c.lineJoin = 'round';
  c.lineWidth = 3;
  c.strokeStyle = '#050b13f0';
  c.fillStyle = COLORS[t.id];
  const text = 'P' + (t.id+1);
  c.strokeText(text,0,y);
  c.fillText(text,0,y);
  if (mine) {
    const x = font*.86;
    panel(c,'#ffffff',[-x-3,y-2.5,-x,y,-x-3,y+2.5],.6);
  }
  c.restore();
}

function projectile(c, b, prev, f) {
  const color = POWER[b.kind] || COLORS[b.owner] || '#f9c267';
  const d = prev ? Math.hypot(b.x-prev.x,b.y-prev.y) : 0;
  const x = d ? mix(prev.x,b.x,f) : b.x;
  const y = d ? mix(prev.y,b.y,f) : b.y;
  c.save();
  c.translate(x,y);
  c.rotate(b.a);
  // A reflected shell starts a new trail, so the tail never points through a wall.
  const bounce = !prev || Math.abs(angle(prev.a,b.a)) > .01;
  const len = bounce ? .04 : Math.min(.22,.04+1.3*d);
  const tail = c.createLinearGradient(-len,0,0,0);
  tail.addColorStop(0,color+'00');
  tail.addColorStop(1,color);
  panel(c,tail,[-len,0,0,-.031,0,.031]);
  halo(c,0,0,.123,color+'9a');
  dot(c,INK,0,0,.055);
  dot(c,color,0,0,.043);
  dot(c,'#fffadd',.004,-.003,.028);
  c.restore();
}

function effect(c, e, age) {
  if (age >= .45) return;
  c.save();
  c.translate(e.x,e.y);
  const color = COLORS[e.owner] || '#ffb138';
  if (e.kind === 'laser' && age < .28) {
    c.globalAlpha = Math.min(1, (.28-age)*6);
    path(c,[0,0,e.x2-e.x,e.y2-e.y]);
    stroke(c,'#29dfff40',.15);
    stroke(c,'#48f2ff',.066);
    stroke(c,'#f8ffff',.026);
    halo(c,e.x2-e.x,e.y2-e.y,.23,'#79faffdd');
  } else if (e.kind === 'pickup') {
    const f = age/.45;
    c.globalAlpha = (1-f)**2;
    c.beginPath();
    c.arc(0,0,.18+.38*f,0,TAU);
    stroke(c,color,.025);
  } else if (e.kind === 'shot' && age < .083) {
    c.globalAlpha = 1-age/.083;
    halo(c,0,0,.195,'#ffb543');
    dot(c,'#fff8ca',0,0,.071);
  } else if (e.kind === 'explosion' || e.kind === 'bounce') {
    const big = e.kind === 'explosion';
    const f = clamp(age/(big ? .45 : .14),0,1);
    const k = 1-(1-f)**3;
    const size = big ? .7 : .21;
    c.globalAlpha = 1-f;
    halo(c,0,0,size,'#ff822899');
    if (big) {
      c.beginPath();
      c.arc(0,0,.07+.39*k,0,TAU);
      stroke(c,'#ffbd5d99',.01+.041*(1-f));
      if (f < .58) {
        const points = [];
        for (let i = 0; i < 22; ++i) {
          const r = (i&1 ? .125 : .34) * (1-f/.58) * (.87+.21*Math.sin(i*12.5+e.id));
          points.push(r*Math.cos(TAU*i/22), r*Math.sin(TAU*i/22));
        }
        panel(c,'#fff3a7',points,.017);
        dot(c,'#fffef2',0,0,.105*(1-f));
      }
    }
    const n = big ? 21 : 6;
    for (let i = 0; i < n; ++i) {
      const a = i*2.4 + e.id;
      const dx = Math.cos(a)*size, dy = Math.sin(a)*size;
      const r = (.13+.87*k)*(.74+.31*Math.sin(i*79.9));
      const p = r*(.46+.5*f);
      path(c,[dx*p,dy*p, dx*r,dy*r]);
      stroke(c,i%3 ? '#ffb538' : '#fff6cd',big ? .022 : .015);
    }
  }
  c.restore();
}

function viewport(box, game) {
  const s = Math.min(box.width/(game.w+2*PAD), box.height/(game.h+2*PAD));
  return {s, x:(box.width-s*game.w)/2, y:(box.height-s*game.h)/2};
}

export class Arena {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.reset();
  }

  reset() {
    this.game = this.background = this.mapKey = null;
    this.previousTanks = new Map();
    this.previousBullets = new Map();
    this.travel = new Map();
    this.ctx.clearRect(0,0,this.canvas.width,this.canvas.height);
  }

  push(game, mineIds) {
    const now = performance.now(), old = this.game;
    if(game.phase==='finished'&&old?.phase!=='finished')this.finishTime=now;
    const key = game.w + ':' + game.h + ':' + JSON.stringify(game.walls);
    const next = !old || old.round !== game.round || this.mapKey !== key;
    if (next) {
      this.mapKey = key;
      this.background = null;
      this.travel.clear();
    }
    this.previousTanks.clear();
    this.previousBullets.clear();
    if (!next && now-this.arrival < 140) {
      for (const t of old.tanks) this.previousTanks.set(t.id,t);
      for (const b of old.bullets) this.previousBullets.set(b.id,b);
      for (const t of game.tanks) {
        const last = this.previousTanks.get(t.id);
        if (last) {
          const dist = (t.x-last.x)*Math.cos(t.a)+(t.y-last.y)*Math.sin(t.a);
          this.travel.set(t.id, (this.travel.get(t.id) || 0) + dist*100);
        }
      }
    }
    this.arrival = now;
    this.game = game;
    this.mine = new Set(mineIds);
  }

  point(clientX,clientY) {
    const box = this.canvas.getBoundingClientRect();
    if (!this.game || !box.width || !box.height) return {x:0,y:0};
    const v = viewport(box, this.game);
    return {x:(clientX-box.left-v.x)/v.s, y:(clientY-box.top-v.y)/v.s};
  }

  draw(now) {
    const {canvas,ctx:c,game} = this;
    if (!game) return;
    const box = canvas.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const v = viewport(box,game);
    const ratio = window.devicePixelRatio || 1;
    const width = Math.round(box.width*ratio), height = Math.round(box.height*ratio);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
      this.background = null;
    }
    const transform = [v.s*ratio,0,0,v.s*ratio,v.x*ratio,v.y*ratio];
    if (!this.background) {
      const bg = this.background = document.createElement('canvas');
      bg.width = width;
      bg.height = height;
      const g = bg.getContext('2d');
      g.setTransform(...transform);
      map(g,game);
    }
    c.clearRect(0,0,width,height);
    c.drawImage(this.background,0,0);
    c.save();
    c.setTransform(...transform);
    const elapsed = Math.max(0,now-this.arrival);
    const f = Math.min(1,elapsed/FRAME);
    const alive = [];
    for (const t of game.tanks) {
      if (!t.alive) continue;
      const p = this.previousTanks.get(t.id);
      alive.push(p && p.alive ? {
        ...t, x:mix(p.x,t.x,f), y:mix(p.y,t.y,f), a:p.a+angle(p.a,t.a)*f
      } : t);
    }
    if(game.phase==='countdown'){
      for(const obj of [...game.items,...alive.filter(t=>this.mine.has(t.id))]){
        c.beginPath();
        c.arc(obj.x,obj.y,.38+.05*Math.sin(now*.009),0,TAU);
        stroke(c,(obj.kind?POWER[obj.kind]:COLORS[obj.id])+'aa',.032);
      }
    }
    for (const item of game.items) crate(c,item,now);
    for (const t of alive) tank(c,t,this.travel.get(t.id) || 0);
    for (const t of alive) label(c,t,this.mine.has(t.id),v.s);
    for (const e of game.events) effect(c,e,e.age+elapsed/1000);
    for (const b of game.bullets) projectile(c,b,this.previousBullets.get(b.id),f);
    if(game.replay?.length){
      rect(c,'#04091265',0,0,game.w,game.h);
      const ms=game.phase==='finished'?now-this.finishTime:(1.5-game.time)*1000+elapsed;
      for(const hit of game.replay)traceShot(c,hit,clamp(ms/820,0,1));
    }
    c.restore();
  }
}
