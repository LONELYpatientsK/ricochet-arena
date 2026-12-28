"""End-to-end offline tests. Uses real Chromium and independent browser contexts."""
import asyncio
import sys
from pathlib import Path

from playwright.async_api import async_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import Server


async def main():
    server = Server(loopback_only=True)
    port = await server.start()
    url = f'http://127.0.0.1:{port}/'
    errors = []
    images = Path(__file__).parent / 'screens'
    images.mkdir(exist_ok=True)

    async def tab(link=url):
        p = await b.new_page(viewport={'width':1366, 'height':768})
        p.set_default_timeout(5500)
        p.on('pageerror', lambda err: errors.append(str(err)))
        p.on('request', lambda req: errors.append(req.url) if not req.url.startswith(url) else None)
        await p.goto(link)
        return p

    async def shot(p, name):
        await p.screenshot(path=str(images / (name+'.png')))

    def cmd(p, action):
        return p.locator(f'button[data-cmd="{action}"]:visible').first

    async def seats(p,n):
        await p.locator(f'.segment button[data-n="{n}"]').click()
        await cmd(p,'connect').click()

    try:
        async with async_playwright() as pw:
            b = await pw.chromium.launch(channel='chrome',headless=True)
            host = await tab()
            await shot(host,'menu')
            await cmd(host,'settings').click()
            await cmd(host,'bind').click()
            await host.keyboard.press('r')
            await expect(cmd(host,'bind')).to_have_text('R')
            await cmd(host,'defaults').click()
            await cmd(host,'back').click()
            await cmd(host,'solo').click()
            await cmd(host,'connect').click()
            await expect(host.locator('#match')).to_be_visible()
            await expect(host.locator('#banner')).to_be_hidden()
            g = next(iter(server.rooms.values())).game
            before = g.tanks[0].a
            await host.keyboard.down('a')
            await asyncio.sleep(.18)
            await host.keyboard.up('a')
            assert g.tanks[0].a != before
            await host.keyboard.press('q')
            await asyncio.sleep(.12)
            assert any(e['kind']=='shot' and e['owner']==0 for _,e in g.events)
            await shot(host,'solo')
            await host.keyboard.press('Escape')
            await expect(host.locator('#panelTitle')).to_have_text('已暂停')
            await asyncio.sleep(.1)
            tick = g.frame
            await asyncio.sleep(.2)
            assert g.frame == tick
            await cmd(host,'back').click()
            await asyncio.sleep(.2)
            assert g.frame != tick
            await cmd(host,'esc').click()
            await cmd(host,'restart').click()
            await expect(host.locator('#veil')).to_be_hidden()
            await expect(host.locator('#banner')).to_be_visible()
            await host.evaluate('window.dispatchEvent(new Event("blur"))')
            await expect(host.locator('#panelTitle')).to_have_text('已暂停')
            # A real four-bank shot on a fixed map, ending the match.
            from game import Game
            from math import tau
            room=next(iter(server.rooms.values()))
            room.game=g=Game([0,1],set(),{0:4},seed=18)
            g.phase='live'
            g.tanks[0].a=49*tau/72
            g.tick({0:{'s':True}})
            for _ in range(265):
                if g.phase=='settle':break
                g.tick({})
            await cmd(host,'back').click()
            await expect(host.locator('#banner')).to_contain_text('4 次反弹')
            await asyncio.sleep(.89)
            await shot(host,'replay')
            await expect(host.locator('#panelTitle')).to_contain_text('赢得比赛')
            await expect(host.locator('#panelBody')).to_contain_text('5 分')
            await cmd(host,'restart').click()
            await expect(host.locator('#veil')).to_be_hidden()
            await expect(host.locator('.pts').first).to_have_text('0')
            await cmd(host,'esc').click()
            await cmd(host,'exit').click()
            await cmd(host,'local').click()
            await shot(host,'choose')
            await seats(host,3)
            await expect(host.locator('.scorecard')).to_have_count(3)
            await shot(host,'opening')
            await host.locator('canvas.aim').hover()
            await asyncio.sleep(.12)
            assert 'x' in next(iter(server.rooms.values())).host.inputs[2]
            await cmd(host,'esc').click()
            await cmd(host,'exit').click()
            await cmd(host,'lan').click()
            await seats(host,3)
            link = await host.locator('.url input').input_value()
            guest = await tab(link)
            await seats(guest,3)
            await expect(host.locator('.seat')).to_have_count(6)
            await shot(host,'lobby')
            late = await tab(link)
            await seats(late,1)
            await expect(late.locator('#panelBody')).to_contain_text('房间已满')
            await late.close()
            await cmd(host,'start').click()
            await expect(guest.locator('.scorecard')).to_have_count(6)
            await expect(guest.locator('#banner')).to_be_hidden()
            await shot(guest,'six')
            for size in [(1366,768),(1024,768),(1920,1080),(850,520),(390,844)]:
                await guest.set_viewport_size({'width':size[0],'height':size[1]})
                assert await guest.locator('.scorecard').last.evaluate('(el)=>el.getBoundingClientRect().right<=innerWidth')
            await guest.set_viewport_size({'width':1366,'height':768})
            await guest.keyboard.down('w')
            await host.keyboard.down('ArrowUp')
            await asyncio.sleep(.14)
            r=next(iter(server.rooms.values()))
            assert len(r.peers)==2
            assert r.peers[1].inputs[3]['f']==1 and r.peers[0].inputs[1]['f']==1
            await guest.close()
            await expect(host.locator('.seat')).to_have_count(3)
            guest = await tab(link)
            await seats(guest,2)
            await expect(host.locator('.seat')).to_have_count(5)
            await cmd(host,'exit').click()
            await expect(guest.locator('#panelBody')).to_contain_text('房主已关闭')
            await guest.close()
            await cmd(host,'lan').click()
            await seats(host,1)
            link=await host.locator('.url input').input_value()
            phone=await b.new_page(has_touch=True,is_mobile=True,viewport={'width':844,'height':390})
            phone.on('pageerror', lambda err: errors.append(str(err)))
            await phone.goto(link)
            await expect(phone.locator('select')).to_have_value('touch')
            await cmd(phone,'connect').tap()
            await cmd(host,'start').click()
            await expect(phone.locator('#stick')).to_be_visible()
            await expect(phone.locator('#banner')).to_be_hidden()
            await shot(phone,'phone')
            client=await phone.context.new_cdp_session(phone)
            points=[]
            for idx,selector in enumerate(['#stick','#trigger']):
                box=await phone.locator(selector).bounding_box()
                points.append(dict(id=idx,x=box['x']+box['width']*(.8 if idx==0 else .5),
                                   y=box['y']+box['height']/2))
                await client.send('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=points))
            await asyncio.sleep(.16)
            peer=next(iter(server.rooms.values())).peers[1]
            assert peer.inputs[1]['s'] and 'x' in peer.inputs[1]
            await client.send('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
            await asyncio.sleep(.15)
            assert not peer.inputs[1]['s'] and 'x' not in peer.inputs[1]
            await phone.set_viewport_size({'width':390,'height':844})
            await shot(phone,'portrait')
            await phone.close()
            await expect(host.locator('.seat')).to_have_count(1)
            await cmd(host,'exit').click()
            await host.bring_to_front()
            await host.evaluate("""() => {
                window.fakePad={axes:[-1,-1],buttons:[{pressed:true}]}
                navigator.getGamepads=()=>[window.fakePad]
            }""")
            await cmd(host,'solo').click()
            await host.locator('select').select_option('pad1')
            await cmd(host,'connect').click()
            await expect(host.locator('.scorecard')).to_have_count(2)
            await asyncio.sleep(.2)
            peer=next(iter(server.rooms.values())).host
            assert peer.inputs[0]==dict(f=1,t=-1,s=True),peer.inputs
            await host.evaluate('window.fakePad=null')
            await asyncio.sleep(.18)
            assert peer.inputs[0]==dict(f=0,t=0,s=False)
            print('PASS: mobile LAN multitouch, simulated controller and disconnect')
            await cmd(host,'esc').click()
            await cmd(host,'exit').click()
            await host.close()
            await b.close()
            assert not errors, errors
            print('PASS: controls, solo, pause, match point, rematch, local mouse, LAN 3+3 / full / 3+2 / close, no external requests')
    finally:
        await server.close()
        if errors: print(errors)

if __name__ == '__main__':
    asyncio.run(main())
