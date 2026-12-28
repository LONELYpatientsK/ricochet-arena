export const rules={
 classic:['经典乱斗','弹射炮与三种基础补给，最后存活得分。','#ff8746','M2 19L10 4l5 12 6-9 M15 7h6v6 M2 19h5'],
 arsenal:['军火库','每轮全员配发同一件新装备，五轮不重复。地图可拾取八种补给。','#5ee8f7','M9 15 6 12l7-8 8-1-1 8-8 7z M7 10l-5 1 4-5 5-1 M14 17l-1 5 5-4 1-5 M7 17l-4 4 M14 8l2 2'],
 flag:['夺旗追逐','金旗在手累计 20 秒获胜。击毁掉旗，2 秒后重生。','#ffcf55','M5 22V3m0 1c6-5 9 5 16 0v10c-7 5-10-5-16 0'],
 teams:['团队对战','2 对 2 或 3 对 3，电脑补位。按编号交替分队，注意友伤。','#65edbd','M12 2 3 5v6q0 6 9 11 9-5 9-11V5z M12 3v18 M4 10l8-3 8 3'],
 sniper:['一发入魂','每辆坦克只能有一枚炮弹在场。无补给，看准再打。','#ff7588','M12 4a8 8 0 1 1-.01 0 M12 1v6m0 10v6M1 12h6m10 0h6 M11 12h2'],
 lab:['疯狂实验室','每轮抽取一条规则。迷你坦克、墙体消失、只能倒车或无限反弹。','#cd9bff','M8 3h8m-6 0v7L3 20q0 1 2 1h14q2 0 2-1l-7-10V3M7 14h10 M10 17h1']
}
export const experiments={mini:'迷你坦克',collapse:'墙体消失',eternal:'普通弹无限反弹',reverse:'只能倒车'}
export function chooser(key){
 const buttons=Object.entries(rules).map(([id,[name,,color,icon]])=>
  `<button data-cmd="rule" data-rule="${id}" aria-pressed="${id===key}" style="--accent:${color}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icon}"/></svg>${name}</button>`).join('')
 return `<div class="rulegrid">${buttons}</div><div class="ruleinfo" style="--accent:${rules[key][2]}">${rules[key][1]}</div>`
}
export function status(t,g){
 if(t.respawn)return Math.ceil(t.respawn/60)+' 秒重生'
 if(!t.alive)return !t.death?'已出局':t.death.owner===t.id?'回弹自毁':'被 P'+(t.death.owner+1)+' 击中'
 if(t.charge)return '穿墙蓄力'
 if(t.guiding)return '导弹制导'
 if(g.mode==='sniper')return g.bullets.some(b=>b.owner===t.id)?'弹在途中':'已装填'
 const labels={normal:'弹射炮',laser:'激光',spread:'霰弹',rapid:'连射',missile:'遥控导弹',gravity:'黑洞弹',rail:'穿墙炮'}
 const power=t.shield?'盾':t.cloak?'隐':''
 return (g.flag?.carrier===t.id?'⚑ ':'')+(power?power+' · ':'')+labels[t.weapon]+(t.ammo?' ×'+t.ammo:'')
}
