"""Integration tests use real WebSockets. The default fixture listens only on loopback."""
import asyncio
import os
import unittest
from urllib.parse import urlsplit
from aiohttp import ClientSession, WSServerHandshakeError
from server import Server


def controls(n):
    return ['keys1','keys2','mouse'][:n]


async def receive(ws, kind):
    async with asyncio.timeout(3):
        while True:
            data=await ws.receive_json()
            if data['type']==kind:
                return data
            if data['type']!='frame':
                raise AssertionError(data)


class Connections(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.lan=bool(os.getenv('TEST_PRIVATE_INTERFACE'))
        self.server=Server(loopback_only=not self.lan)
        self.session=ClientSession(trust_env=False)
        self.url=f'http://127.0.0.1:{await self.server.start()}'
        self.clients=[]

    async def asyncTearDown(self):
        for ws in reversed(self.clients):
            await ws.close()
        await self.session.close()
        await self.server.close()

    async def connect(self, addr=None):
        url=addr or self.url
        ws=await self.session.ws_connect(url+'/ws', origin=url)
        self.clients.append(ws)
        return ws

    async def group(self,a,b):
        host=await self.connect()
        await host.send_json(dict(op='open',mode='lan',controls=controls(a)))
        data=await receive(host,'room')
        link=urlsplit(data['links'][0])
        if self.lan:
            self.assertNotEqual(link.hostname,'127.0.0.1')
        url=f'{link.scheme}://{link.netloc}'
        async with self.session.get(url+'/') as response:
            self.assertEqual(response.status,200)
        guest=await self.connect(url)
        token=link.fragment.split('=')[1]
        await guest.send_json(dict(op='join',controls=controls(b),token=token))
        h,g=await receive(host,'room'),await receive(guest,'room')
        self.assertEqual(h['players'],g['players'])
        self.assertEqual(len(g['players']),a+b)
        self.assertEqual(len(set(h['mine']+g['mine'])),a+b)
        self.assertFalse(g['links'])
        return host,guest,self.server.rooms[token]

    async def test_seats_and_roles(self):
        host,guest,room=await self.group(2,2)
        await guest.send_json(dict(op='start'))
        await receive(guest,'error')
        await guest.send_json(dict(op='controls',controls=['mouse','mouse']))
        await receive(guest,'error')
        await guest.send_json(dict(op='controls',controls=controls(1)))
        await receive(host,'room')
        await receive(guest,'room')
        await host.send_json(dict(op='controls',controls=controls(3)))
        h,g=await receive(host,'room'),await receive(guest,'room')
        self.assertEqual(len(h['mine']),3)
        self.assertEqual(len(g['mine']),1)
        await host.send_json(dict(op='start'))
        for ws in (host,guest):
            await receive(ws,'room')
            await receive(ws,'frame')
        await guest.send_json(dict(op='input',keys=[{'f':1,'t':-1,'s':True}]))
        # A frame may already be in flight when the input is sent.
        async with asyncio.timeout(3):
            while not room.peers[1].inputs:
                await asyncio.sleep(.005)
        self.assertEqual(list(room.peers[1].inputs),g['mine'])
        self.assertTrue(room.peers[1].inputs[g['mine'][0]]['s'])
        await host.close()
        msg=await receive(guest,'closed')
        self.assertIn('房主',msg['message'])

    async def test_settle_disconnect(self):
        host,guest,room=await self.group(3,3)
        late=await self.connect()
        await late.send_json(dict(op='join',token=room.token,controls=['keys1']))
        self.assertIn('房间已满',(await receive(late,'error'))['message'])
        await host.send_json(dict(op='start'))
        for ws in (host,guest):
            await receive(ws,'room')
        h,g=await receive(host,'frame'),await receive(guest,'frame')
        self.assertEqual(h['game']['walls'],g['game']['walls'])
        room.game.scores[0]=2
        room.game.phase='settle'
        room.game.remaining=55
        for tank in room.game.tanks[1:]:
            tank.alive=False
        await guest.close()
        data=await receive(host,'room')
        self.assertEqual(data['state'],'lobby')
        self.assertEqual([p['score'] for p in data['players']],[2,0,0])
        await late.send_json(dict(op='join',token=room.token,controls=controls(2)))
        self.assertEqual(len((await receive(host,'room'))['players']),5)
        await host.send_json(dict(op='start'))
        await receive(host,'room')
        tanks=(await receive(host,'frame'))['game']['tanks']
        self.assertEqual(len(tanks),5)
        self.assertEqual(tanks[0]['score'],2)

    async def test_rules_and_team_cleanup(self):
        host,guest,room=await self.group(3,2)
        await guest.send_json(dict(op='rules',rules='teams'))
        await receive(guest,'error')
        await host.send_json(dict(op='rules',rules='unknown'))
        await receive(host,'error')
        for op in ('rules','start','lobby'):
            await host.send_json(dict(op=op,rules='teams'))
            for ws in (host,guest):
                data=await receive(ws,'room')
                self.assertEqual(data['rules'],'teams')
                self.assertEqual(len(data['players']),6 if op=='start' else 5)
                if op=='start':
                    tanks=(await receive(ws,'frame'))['game']['tanks']
                    self.assertEqual(sum(t['team'] for t in tanks),3)
        self.assertFalse(room.bots)
        await host.send_json(dict(op='rules',rules='flag'))
        await receive(host,'room')
        await receive(guest,'room')
        await host.send_json(dict(op='start'))
        await receive(host,'room')
        await receive(guest,'room')
        room.game.scores[0]=8
        await guest.close()
        await receive(host,'room')
        await host.send_json(dict(op='start'))
        await receive(host,'room')
        self.assertEqual(room.game.held[0],480)

    async def test_room_link_and_origin(self):
        self.assertFalse(self.server.lan_sites)
        ws=await self.connect()
        await ws.send_json(dict(op='join',token='wrong',controls=['keys1']))
        await receive(ws,'error')
        with self.assertRaises(WSServerHandshakeError):
            await self.session.ws_connect(self.url+'/ws',origin='http://example.org')
        await ws.send_json(dict(op='open',mode='local',controls=controls(2)))
        await receive(ws,'room')
        self.assertFalse(self.server.lan_sites)
