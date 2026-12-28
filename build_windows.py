"""Build the Windows x64 portable version in an isolated Python environment."""
from pathlib import Path
from importlib.metadata import distribution
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parent
NAME = 'RicochetArena-Windows-x64'
PACKAGES = ('aiohttp', 'aiohappyeyeballs', 'aiosignal', 'attrs', 'frozenlist',
            'idna', 'multidict', 'propcache', 'yarl', 'pyinstaller')


def main():
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    notices = dist / 'ThirdPartyNotices.txt'
    text = ['Python ' + sys.version.split()[0],
            (Path(sys.base_prefix)/'LICENSE.txt').read_text(encoding='utf-8')]
    for package in PACKAGES:
        d = distribution(package)
        for f in d.files:
            if '.dist-info/licenses/' in str(f):
                text.extend((package + ' ' + d.version, Path(d.locate_file(f)).read_text('utf-8')))
    notices.write_text('\n\n'.join(text), encoding='utf-8')
    args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--noupx',
            '--log-level', 'WARN', '--onefile', '--console', '--name', NAME,
            '--add-data', 'dist/ThirdPartyNotices.txt:.']
    for asset in ('index.html','app.js','arena.js','modes.js','fx.js','theme.css','mark.svg','cover.png'):
        args.extend(['--add-data', 'web/' + asset + ':web'])
    subprocess.run([*args, 'server.py'], cwd=ROOT, check=True)
    with zipfile.ZipFile(dist/(NAME+'.zip'),'w',zipfile.ZIP_DEFLATED) as z:
        for p in (dist/(NAME+'.exe'), notices, ROOT/'README.md'):
            z.write(p,p.name)


if __name__ == '__main__':
    main()
