# 弹道迷城 · 模块约定

## 对局引擎 game.py

Python 3.14，坐标单位为迷宫格，左上原点，右为 x 正向，下为 y 正向。朝右角度 0，顺时针增加，使用弧度。玩家 ID 为整数 0 至 5，贯穿一场比赛。房主的第一人为 0。单机 AI 使用 1。

- `Game(ids: list[int], bots: set[int], scores: dict[int,int] | None = None, seed: int | None = None)` 自动创建首轮。用 `game.tick(inputs)` 推进固定 1/60 秒。inputs 是 id 到操作字典的映射，未传代表无输入。键盘操作 `{"f":1,"t":-1,"s":true}`，f 前进 1 后退 -1，t 右转 1 左转 -1，静止 0，s 开火。鼠标操作 `{"x":4.2,"y":1.3,"s":true}` 为地图目标。按住支持连续发射。机器人由引擎控制。
- `game.scores` 是整数 id 到整数得分的字典。game.tick 自动切换 round，结束停留在 finished。服务器处理暂停和重开。断线保留已结算的 game.scores。
- `game.snapshot()` 返回可直接 JSON 序列化的字典，字段如下。所有列表即使空也要提供，time 是当前阶段剩余秒数，live 时为 0。墙为格子边缘线段，外框也提供。hit 等视觉特效覆盖最近 0.45 秒，事件 id 单调递增。

```json
{"phase":"countdown","round":1,"time":2.5,"winner":null,"w":13,"h":8,"walls":[[0,0,1,0]],"tanks":[{"id":0,"x":0.5,"y":0.5,"a":1.57,"alive":true,"weapon":"normal","ammo":0,"score":0}],"bullets":[{"x":4,"y":3,"id":1,"owner":0,"a":0,"kind":"normal"}],"items":[{"x":3.5,"y":4.5,"kind":"laser"}],"events":[{"id":1,"kind":"shot","x":1,"y":1,"owner":0,"age":0.1}]}
```

phase 为 countdown/live/settle/result/finished，winner 为胜者 id 或 null。weapon 和 kind 为 normal/laser/spread/rapid，拾取无 normal。事件 kind 为 shot/bounce/explosion/pickup/laser。laser 事件须有 x2,y2。坦克半径约 0.21，墙厚由绘图决定。地图尽量接近 1.65:1。第一轮倒计时 3 秒，后续倒计时 1.5 秒，settle 一秒，result 1.5 秒，先得 5 分获胜。

## 房主程序 server.py 和浏览器

- `python server.py --no-browser --port 8765`，默认无参数时自动开浏览器，优先用可用端口。静态文件从 web/ 以根路径提供，index.html 作为入口。单机仅回环。仅开房时绑定局域网。房主访问 http://127.0.0.1:端口/ ，朋友用返回的 http://内网地址:端口/#join=令牌 。浏览器 WebSocket 同源 /ws 。仅本机可当房主，拒绝跨站 Origin。无全局依赖安装。
- 浏览器打开连接后首次命令 `{"op":"open","mode":"solo","controls":["keys1"]}`，mode 为 solo/local/lan，或 `{"op":"join","token":"...","controls":["keys1","mouse"]}`。允许同机通过 token 作为客机。controls 为不重复的 keys1/keys2/mouse/touch/pad1/pad2/pad3 子集，选择次序决定 id 分配顺序。solo 一人加电脑，local 两到三人，二者直接自动开始。lan 先到大厅。每台可用 `{"op":"controls","controls":[...]}` 在大厅改本机席位。房主发 `{"op":"start"}` 开始或断线恢复，`{"op":"restart"}` 清零重开，`{"op":"lobby"}` 退大厅，`{"op":"pause","value":true}` 只对单机有效，`{"op":"leave"}` 退出（也可直接关闭连接）。`{"op":"input","keys":[{"f":1,"t":0,"s":false}]}` 按本机 controls 顺序，输入变化、拖动触屏摇杆时及每 150ms 保活发送，服务器应防止漏掉短按开火。
- 服务端发 `{"type":"room","host":true,"mode":"lan","links":["http://.../#join=..."],"players":[{"id":0,"device":1,"control":"keys1","score":0}],"mine":[0],"state":"lobby","paused":false,"notice":""}` 。device 是从 1 开始的电脑序号，bot 的 control 为 bot。state 为 lobby/playing，对局中包括 finished 都是 playing，状态变化和人员变化时发 room，必须在第一帧之前。mine 按本机 controls 顺序。guest 不需收到 links。发 `{"type":"frame","game":...}` 约 30Hz，game 为完整 snapshot。仅发送变化，finished 后发送最终状态即可。
- 错误 `{"type":"error","message":"中文原因"}`，房主离开等永久退出为 `{"type":"closed","message":"中文原因"}`。新加入失败后可断开。断线未结算作废，剩余人回大厅保留比分。不同浏览器各自可同时发起独立本机游戏。


## 弹道回放

每个 tank 的 death 为 null 或 {owner, bounces}。result 和 finished 阶段的 replay 是最后一次发生命中的物理帧中全部命中的数组，每条含 owner、target、kind、path。path 按发射点、各反弹点、命中点排列，坐标使用 [x,y]。其他阶段 replay 为空数组。最终局的浏览器先展示弹道 1.5 秒，再显示最终排名。

## 扩展玩法

open 的 rules 可选 classic、arsenal、flag、teams、sniper、lab，默认 classic。局域网大厅允许房主发送 {"op":"rules","rules":"flag"} 切换并清空比分。room.mode 保留连接类型，room.rules 为玩法。teams 在开始时补齐 AI 并在回大厅时撤销。

快照 game.mode 为玩法，experiment 为当前实验规则，feature 为军火库首发装备。flag 包含 x、y、carrier（地面时为 null）。fields 为引力场。team 是分队编号，shield、cloak、charge、respawn 是剩余物理帧数，guiding 标记导弹制导。夺旗时 score 为持旗整秒。replay 的 banks 记录实际反弹点的路径索引，其他拐点可能来自引力场或导弹转向。
