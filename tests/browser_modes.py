"""Exercise the mode selector, art, real room changes and LAN client."""
import asyncio
import sys
from pathlib import Path
from playwright.async_api import async_playwright, expect
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import Server
from game import Item


async def main():
    server=Server(loopback_only=True)
    url=f'http://127.0.0.1:{await server.start()}/'
    out=Path(__file__).parent/'screens'
    out.mkdir(exist_ok=True)
    errors=[]

    async def shot(name):
        await asyncio.sleep(.35)
        await p.screenshot(path=str(out/(name+'.png')),animations='disabled')

    async def click(key):
        await p.locator(f'[data-cmd="{key}"]:visible').first.click()

    try:
        async with async_playwright() as pw:
            browser=await pw.chromium.launch(channel='chrome',headless=True)
            p=await browser.new_page(viewport=dict(width=1366,height=768))
            p.set_default_timeout(5000)
            p.on('pageerror',lambda e:errors.append(str(e)))
            await p.goto(url)
            await click('guide')
            await expect(p.locator('.supplygrid canvas')).to_have_count(8)
            await shot('manual')
            await click('back')
            for mode in ('teams','arsenal','lab','sniper','flag'):
                await click('solo')
                await p.locator(f'[data-rule="{mode}"]').click()
                if mode=='arsenal':
                    await shot('modes')
                await click('connect')
                await expect(p.locator('.scorecard')).to_have_count(4 if mode=='teams' else 2)
                g=next(iter(server.rooms.values())).game
                assert g.mode==mode
                if mode=='arsenal':
                    g.items=[Item(1.5+i,2.5,k) for i,k in enumerate(['laser','spread','rapid','rail','gravity','shield','cloak','missile'])]
                    g.tanks[0].shield=120
                    g.tanks[1].charge=45
                    g.fields=[dict(x=4.5,y=4.5,until=400)]
                await shot(mode)
                await click('esc')
                await click('exit')
            await click('lan')
            await click('connect')
            link=await p.locator('.url input').input_value()
            guest=await browser.new_page(viewport=dict(width=844,height=390),has_touch=True,is_mobile=True)
            guest.on('pageerror',lambda e:errors.append(str(e)))
            await guest.goto(link)
            await guest.locator('[data-cmd=connect]').tap()
            await expect(p.locator('.seat')).to_have_count(2)
            await p.locator('[data-rule=teams]').click()
            await expect(guest.locator('#panelBody')).to_contain_text('团队对战')
            await click('start')
            await expect(guest.locator('.scorecard')).to_have_count(4)
            await expect(guest.locator('#stick')).to_be_visible()
            await click('esc')
            await click('lobby')
            await expect(guest.locator('.seat')).to_have_count(2)
            await p.locator('[data-rule=flag]').click()
            await expect(guest.locator('#panelBody')).to_contain_text('夺旗追逐')
            await click('start')
            await expect(guest.locator('.scorecard')).to_have_count(2)
            await expect(guest.locator('#banner')).to_be_hidden()
            await guest.screenshot(path=str(out/'flag-mobile.png'))
            await guest.close()
            await expect(p.locator('.seat')).to_have_count(1)
            await click('exit')
            await browser.close()
            assert not errors,errors
            print('PASS: all new rules, arsenal effects, LAN team fill + switch to flag, phone')
    finally:
        await server.close()
        if errors:print(errors)

if __name__=='__main__':
    asyncio.run(main())
