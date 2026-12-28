"""弹道迷城：本机启动器、临时局域网房间与固定步长对局。"""

from __future__ import annotations

import argparse
import asyncio
from collections import deque
from contextlib import suppress
import http.client
import ipaddress
import json
import logging
import math
from pathlib import Path
import secrets
import socket
import sys
import time
import webbrowser

from rules import MODES
from aiohttp import WSMsgType, web


ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
LOCAL = "127.0.0.1"
DEFAULT_PORT = 8765
APP_TAG = "ricochet-arena-v5"
IS_LOCAL = web.RequestKey("local", bool) if hasattr(web, "RequestKey") else "local"
LAN_NETS = tuple(ipaddress.ip_network(cidr) for cidr in
                 ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12", "100.64.0.0/10", "169.254.0.0/16"))


def private_ip(host):
    try:
        ip = ipaddress.ip_address(host)
        return any(ip in net for net in LAN_NETS)
    except ValueError:
        return False


def lan_addresses():
    """Include shared campus IPv4 space, never bind all interfaces or a public IP."""
    try:
        info = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return []
    addresses = {addr[0] for *_, addr in info if private_ip(addr[0])}
    return sorted(addresses, key=lambda ip: (
        next(i for i, net in enumerate(LAN_NETS) if ipaddress.ip_address(ip) in net), ip))


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


class InvalidCommand(Exception):
    """Only these messages are safe to display on the client."""


def validate_controls(values, mode):
    if (not isinstance(values, list) or not 1 <= len(values) <= 3
            or any(c not in ("keys1", "keys2", "mouse", "touch", "pad1", "pad2", "pad3") for c in values)
            or len(set(values)) != len(values)):
        raise InvalidCommand("请选择 1 至 3 套不同的操作方式。")
    if mode == "solo" and len(values) != 1:
        raise InvalidCommand("单人模式只能选择一套操作方式。")
    if mode == "local" and len(values) < 2:
        raise InvalidCommand("同屏对战至少需要两位玩家。")
    return values


def clean_input(data, control):
    if not isinstance(data, dict):
        raise InvalidCommand("操作格式无效。")
    fire = bool(data.get("s"))
    if control in ("mouse", "touch") and ("x" in data or "y" in data):
        x, y = data.get("x"), data.get("y")
        if not all(type(v) in (float, int) and -1000 <= v <= 1000 and math.isfinite(v)
                   for v in (x, y)):
            raise InvalidCommand("鼠标位置无效。")
        return {"x": x, "y": y, "s": fire}
    f, t = data.get("f", 0), data.get("t", 0)
    if f not in (-1, 0, 1) or t not in (-1, 0, 1):
        raise InvalidCommand("方向按键无效。")
    return {"f": int(f), "t": int(t), "s": fire}


class Peer:
    """One screen. One ordered writer per socket, independent of the game clock."""

    def __init__(self, ws):
        self.ws = ws
        self.room = None
        self.device = 0
        self.ids = []
        self.controls = []
        self.queue = deque()
        self.ready = asyncio.Event()
        self.closing = False
        self.reset_input()

    def reset_input(self):
        self.last_input = 0
        self.inputs = {}
        self.taps = set()

    def read_input(self, values):
        if not isinstance(values, list) or len(values) != len(self.ids):
            raise InvalidCommand("玩家数量与操作不匹配。")
        inputs = {pid: clean_input(data, control)
                  for pid, data, control in zip(self.ids, values, self.controls)}
        self.inputs = inputs
        self.last_input = time.monotonic()
        self.taps.update(pid for pid, keys in inputs.items() if keys["s"])

    def poll(self, now):
        if now - self.last_input > 0.55:
            self.reset_input()
            return {}
        if not self.taps:
            return self.inputs
        # A down/up pair received between ticks still fires once.
        result = self.inputs.copy()
        for pid in self.taps:
            result[pid] = dict(result[pid], s=True)
        self.taps.clear()
        return result

    def put(self, kind, text):
        if self.closing:
            return
        if self.queue and self.queue[-1][0] == "frame" and kind in ("frame", "room"):
            self.queue.pop()  # Don't send obsolete positions to slow screens.
        if len(self.queue) >= 32:
            self.queue.clear()
            kind = "closed"
            text = encode({"type": "closed", "message": "连接过慢，请重新加入房间。"})
        self.closing = kind == "closed"
        self.queue.append((kind, text))
        self.ready.set()

    def send(self, kind, **fields):
        self.put(kind, encode({"type": kind, **fields}))

    async def write(self):
        try:
            while not self.ws.closed:
                await self.ready.wait()
                while self.queue:
                    kind, text = self.queue.popleft()
                    await asyncio.wait_for(self.ws.send_str(text), 3)
                    if kind == "closed":
                        return
                self.ready.clear()
        except (ConnectionError, TimeoutError, RuntimeError):
            pass
        finally:
            await self.ws.close()


class Room:
    """All room mutations run synchronously within a single event loop."""

    def __init__(self, mode, host, engine):
        self.mode = mode
        self.rules = "classic"
        self.host = host
        self.engine = engine
        self.token = secrets.token_urlsafe(18)
        self.links = []
        self.peers = []
        self.game = None
        self.paused = self.finished = False
        self.scores = {}
        self.bots = {1} if mode == "solo" else set()
        self.last_frame = None

    def seats(self, peer, controls):
        if self.game is not None:
            raise InvalidCommand("对局已开始，请等房主回到大厅。")
        taken = {pid for client in self.peers for pid in client.ids} | self.bots
        available = [i for i in range(6) if i not in taken]
        extra = max(0, len(controls) - len(peer.ids))
        if extra > len(available):
            if not available:
                raise InvalidCommand("房间已满，最多 6 人。")
            raise InvalidCommand(f"只剩 {len(available)} 个空位，请减少人数后重试。")
        if peer not in self.peers:
            peer.device = min(set(range(1, 7)) - {client.device for client in self.peers})
            self.peers.append(peer)
            peer.room = self
        for pid in peer.ids[len(controls):]:
            self.scores.pop(pid, None)
        peer.ids = peer.ids[:len(controls)] + available[:extra]
        peer.controls = controls
        peer.reset_input()

    def announce(self, notice=""):
        scores = self.game.scores if self.game is not None else self.scores
        players = [{"id": pid, "device": p.device, "control": c, "score": scores.get(pid, 0)}
                   for p in self.peers for pid, c in zip(p.ids, p.controls)]
        for bid in sorted(self.bots):
            players.append({"id": bid, "device": 1, "control": "bot", "score": scores.get(bid, 0)})
        for p in self.peers:
            p.send("room", host=p is self.host, mode=self.mode, rules=self.rules, mine=p.ids,
                   links=self.links if p is self.host else [], players=players,
                   state="playing" if self.game else "lobby", paused=self.paused, notice=notice)

    def start(self, restart=False):
        if self.game is not None and not restart:
            raise InvalidCommand("对局已开始。")
        humans = {pid for p in self.peers for pid in p.ids}
        if self.rules=='teams':
            count = 4 if len(humans)<=4 else 6
            self.bots = set(sorted(set(range(6))-humans)[:count-len(humans)])
        ids = sorted(humans | self.bots)
        if len(ids) < 2:
            raise InvalidCommand("至少需要两名玩家才能开始。")
        for peer in self.peers:
            peer.reset_input()
        if restart or max(self.scores.values(), default=0) >= (20 if self.rules=="flag" else 5):
            self.scores = {}
        self.game = self.engine(ids, self.bots.copy(), {i: self.scores.get(i, 0) for i in ids},mode=self.rules)
        self.finished = self.paused = False
        self.last_frame = None
        self.announce()
        self.broadcast()

    def lobby(self, notice=""):
        if self.game is not None:
            self.scores = self.game.scores.copy()
        if self.rules=='teams':
            self.scores = {}
            self.bots = {1} if self.mode=='solo' else set()
        self.game = self.last_frame = None
        self.paused = self.finished = False
        for peer in self.peers:
            peer.reset_input()
        self.announce(notice)

    def handle(self, peer, msg):
        op = msg.get("op")
        if op == "input":
            if self.game and not self.paused and not self.finished:
                peer.read_input(msg.get("keys"))
        elif op == "controls":
            self.seats(peer, validate_controls(msg.get("controls"), self.mode))
            self.announce()
        elif peer is not self.host:
            raise InvalidCommand("只有房主可以执行此操作。")
        elif op == "rules":
            if self.game or msg.get("rules") not in MODES:
                raise InvalidCommand("请在大厅选择有效玩法。")
            if self.rules != msg["rules"]:
                self.rules = msg["rules"]
                self.scores.clear()
            self.announce()
        elif op in ("start", "restart"):
            self.start(op == "restart")
        elif op == "lobby":
            self.lobby()
        elif op == "pause":
            if self.mode == "lan" or not self.game or self.finished:
                raise InvalidCommand("当前对局不支持暂停。")
            self.paused = bool(msg.get("value"))
            for client in self.peers:
                client.reset_input()
            self.announce()
        else:
            raise InvalidCommand("未知操作。")

    def tick(self, now, publish):
        if self.game is None or self.paused or self.finished:
            return
        inputs = {}
        for p in self.peers:
            inputs.update(p.poll(now))
        self.game.tick(inputs)
        if publish:
            self.broadcast()

    def broadcast(self):
        snapshot = self.game.snapshot()
        self.finished = snapshot["phase"] == "finished"
        text = encode({"type": "frame", "game": snapshot})
        if text != self.last_frame:
            self.last_frame = text
            for peer in self.peers:
                peer.put("frame", text)

    def remove_guest(self, peer):
        self.peers.remove(peer)
        peer.room = None
        for pid in peer.ids:
            self.scores.pop(pid, None)
            if self.game:
                self.game.scores.pop(pid, None)
        note = f"设备 {peer.device} 已离开。"
        if self.game is not None:
            note += "队伍变化，团队比分已重置。" if self.rules=="teams" else "已返回大厅，保留已结算的分数。"
        self.lobby(note)


class Server:
    def __init__(self, engine=None, *, loopback_only=False, auto_exit=False):
        if engine is None:
            from game import Game
            engine = Game
        self.engine = engine
        self.loopback_only = loopback_only
        self.auto_exit = auto_exit
        self.port = 0
        self.lan_sites = {}
        self.lan_lock = asyncio.Lock()
        self.rooms = {}
        self.connections = set()
        self.last_visit = time.monotonic()
        self.idle = asyncio.Event()
        self.clock = None
        app = web.Application(middlewares=[self.check_host])
        app.router.add_get("/", self.index)
        app.router.add_get("/health", self.health)
        app.router.add_get("/ws", self.websocket)
        app.router.add_static("/", str(WEB), show_index=False)
        self.runner = web.AppRunner(app, access_log=None, shutdown_timeout=2)

    @web.middleware
    async def check_host(self, request, handler):
        addr, port = request.transport.get_extra_info("sockname")[:2]
        local = addr == LOCAL and request.remote == LOCAL
        if not local and (addr not in self.lan_sites or not private_ip(request.remote)):
            raise web.HTTPForbidden()
        accepted = {f"{addr}:{port}"}
        if local:
            accepted.add(f"localhost:{port}")
        if request.host not in accepted:
            raise web.HTTPForbidden()
        origin = request.headers.get("Origin")
        if origin and origin != "http://" + request.host:
            raise web.HTTPForbidden()
        request[IS_LOCAL] = local
        if local:
            self.last_visit = time.monotonic()
        response = await handler(request)
        if not response.prepared:
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Frame-Options"] = "DENY"
        return response

    async def index(self, request):
        return web.FileResponse(WEB / "index.html")

    async def health(self, request):
        return web.Response(text=APP_TAG)

    async def start(self, port=0):
        await self.runner.setup()
        site = web.TCPSite(self.runner, LOCAL, port, reuse_address=False)
        try:
            await site.start()
        except OSError:
            await self.runner.cleanup()
            raise
        self.port = self.runner.addresses[0][1]
        self.clock = asyncio.create_task(self.run_clock())
        return self.port

    async def open_lan(self):
        if not self.lan_sites and not self.loopback_only:
            for ip in await asyncio.to_thread(lan_addresses):
                site = web.TCPSite(self.runner, ip, self.port, reuse_address=False)
                try:
                    await site.start()
                except OSError:
                    await site.stop()
                    continue
                self.lan_sites[ip] = site

    async def stop_lan(self):
        for site in self.lan_sites.values():
            await site.stop()
        self.lan_sites.clear()

    async def enter(self, peer, msg, local):
        if msg.get("op") == "join":
            token = msg.get("token")
            room = self.rooms.get(token) if isinstance(token, str) else None
            if room is None or room.mode != "lan":
                raise InvalidCommand("房间不存在或链接已失效。")
            room.seats(peer, validate_controls(msg.get("controls"), "lan"))
            room.announce()
            return
        mode = msg.get("mode")
        if not local or msg.get("op") != "open" or mode not in ("solo", "local", "lan"):
            raise InvalidCommand("请通过房主分享的局域网链接加入。")
        controls = validate_controls(msg.get("controls"), mode)
        room = Room(mode, peer, self.engine)
        if msg.get("rules","classic") not in MODES:
            raise InvalidCommand("未知玩法。")
        room.rules = msg.get("rules","classic")
        room.seats(peer, controls)
        if mode == "lan":
            async with self.lan_lock:
                await self.open_lan()
                self.rooms[room.token] = room
                addresses = list(self.lan_sites) or [LOCAL]
                room.links = [f"http://{ip}:{self.port}/#join={room.token}" for ip in addresses]
                room.announce("" if self.lan_sites else "没有可用的局域网地址，目前仅能在本机加入。")
        else:
            self.rooms[room.token] = room
            room.start()

    async def leave(self, peer):
        room = peer.room
        if room is None:
            return
        if room.host is not peer:
            room.remove_guest(peer)
            return
        self.rooms.pop(room.token, None)
        for other in room.peers:
            other.room = None
            if other is not peer:
                other.send("closed", message="房主已关闭房间。")
        if room.mode == "lan":
            async with self.lan_lock:
                if not any(r.mode == "lan" for r in self.rooms.values()):
                    await self.stop_lan()

    async def websocket(self, request):
        ws = web.WebSocketResponse(heartbeat=8, compress=False, timeout=2, max_msg_size=4096)
        await ws.prepare(request)
        peer = Peer(ws)
        self.connections.add(peer)
        writer = asyncio.create_task(peer.write())
        try:
            async for message in ws:
                if peer.closing or message.type != WSMsgType.TEXT:
                    break
                try:
                    msg = json.loads(message.data)
                    if not isinstance(msg, dict):
                        raise InvalidCommand("请求格式错误。")
                    if msg.get("op") == "leave":
                        break
                    if peer.room is None:
                        await self.enter(peer, msg, request[IS_LOCAL])
                    else:
                        peer.room.handle(peer, msg)
                except InvalidCommand as error:
                    peer.send("error", message=str(error))
                except (ValueError, RecursionError):
                    peer.send("error", message="请求格式错误。")
        finally:
            self.connections.discard(peer)
            if request[IS_LOCAL]:
                self.last_visit = time.monotonic()
            await self.leave(peer)
            writer.cancel()
            with suppress(asyncio.CancelledError):
                await writer
            await ws.close()
        return ws

    async def run_clock(self):
        step = 1 / 60
        deadline = time.monotonic()
        frame = 0
        while True:
            now = time.monotonic()
            if not self.rooms:
                if self.auto_exit and now - self.last_visit > 90:
                    self.idle.set()
                    return
                await asyncio.sleep(0.05)
                deadline = time.monotonic()
                continue
            # Do not try to replay minutes of ticks after resuming from sleep.
            deadline = max(now - step * 4, deadline)
            while deadline <= now:
                frame += 1
                for room in self.rooms.values():
                    try:
                        room.tick(now, frame % 2 == 0)
                    except Exception:
                        logging.exception("Game tick failed")
                        room.lobby("本局已中断，请重新开始。")
                deadline += step
            await asyncio.sleep(max(0, deadline - time.monotonic()))

    async def close(self):
        if self.clock is not None:
            self.clock.cancel()
            with suppress(asyncio.CancelledError):
                await self.clock
        await asyncio.gather(*(peer.ws.close(code=1001, message=b"Server stopped")
                               for peer in list(self.connections)), return_exceptions=True)
        await self.runner.cleanup()


def already_running(port):
    conn = http.client.HTTPConnection(LOCAL, port, timeout=0.6)
    try:
        conn.request("GET", "/health")
        response = conn.getresponse()
        return response.status == 200 and response.read(64) == APP_TAG.encode()
    except (OSError, http.client.HTTPException):
        return False
    finally:
        conn.close()


async def launch(args):
    port = DEFAULT_PORT if args.port is None else args.port
    if not args.no_browser and port and await asyncio.to_thread(already_running, port):
        webbrowser.open_new_tab(f"http://{LOCAL}:{port}/")
        return
    server = Server(loopback_only=args.loopback_only, auto_exit=not args.no_browser)
    try:
        await server.start(port)
    except OSError:
        if args.port is not None:
            raise
        server = Server(loopback_only=args.loopback_only, auto_exit=not args.no_browser)
        await server.start(0)
    url = f"http://{LOCAL}:{server.port}/"
    print(f"弹道迷城   {url}\n游戏期间请保留这个窗口。按 Ctrl+C 可关闭服务。", flush=True)
    try:
        if not args.no_browser:
            await asyncio.to_thread(webbrowser.open_new_tab, url)
        await server.idle.wait()
    finally:
        await server.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="弹道迷城 · 本地游戏")
    parser.add_argument("--port", type=int, help="指定端口，0 为自动选择")
    parser.add_argument("--no-browser", action="store_true", help="不打开浏览器，保持运行")
    parser.add_argument("--loopback-only", action="store_true", help="仅监听本机，用于联机测试")
    try:
        asyncio.run(launch(parser.parse_args()))
    except KeyboardInterrupt:
        pass
    except OSError as exc:
        print(f"启动失败，无法监听本机端口。{exc}", file=sys.stderr)
        sys.exit(1)
