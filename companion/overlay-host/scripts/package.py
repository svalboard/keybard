"""Build a runtime-free Windows test ZIP containing the exact web build."""
from pathlib import Path
import hashlib
import json
import os
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[3]
HOST = ROOT / 'companion' / 'overlay-host'
DIST = ROOT / 'dist'
PARANOID = ROOT / 'dist-paranoid' / 'keybard-paranoid.html'

def build_json():
    """The release tag (KEYBARD_HOST_VERSION) and the commit of the Keybard being bundled."""
    commit = os.environ.get('KEYBARD_COMMIT')
    if not commit:
        try: commit = subprocess.run(['git', 'rev-parse', '--short=7', 'HEAD'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError): commit = None
    # A test build (VITE_TEST_BANNER set, as for the yellow banner) says so in the tray menu and on the controls page.
    test = bool(os.environ.get('VITE_TEST_BANNER') or os.environ.get('KEYBARD_TEST_BUILD'))
    return json.dumps({'version': os.environ.get('KEYBARD_HOST_VERSION') or 'dev', 'keybardCommit': commit[:7] if commit else None, 'testBuild': test})

def base_path_problem(index_html):
    """Why a web build can't be served from the Host's root, or None. Git Bash rewrites
    VITE_BASE_PATH=/ into its own folder (/Program Files/Git/), which leaves the overlay blank."""
    scripts = re.findall(r'<script[^>]*\ssrc="([^"]+)"', index_html)
    if not scripts or any(not s.startswith('/assets/') for s in scripts):
        return f'index.html loads {scripts}, not /assets/: build with VITE_BASE_PATH=/ (in Git Bash, also MSYS_NO_PATHCONV=1)'
    return None

def package():
    if not (DIST / 'index.html').exists(): raise SystemExit('Build Keybard with VITE_BASE_PATH=/ first')
    problem = base_path_problem((DIST / 'index.html').read_text(encoding='utf-8'))
    if problem: raise SystemExit(problem)
    if not PARANOID.exists(): raise SystemExit('Build Keybard Paranoid first (npm run build:paranoid)')
    web_files = [p for p in DIST.rglob('*') if p.is_file() and p.suffix != '.zip']
    destination = DIST / 'KeybardOverlay-Windows.zip'
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as archive:
        for folder in ('keybard_host', 'scripts', 'tests'):
            for path in (HOST / folder).rglob('*'):
                if path.is_file() and '__pycache__' not in path.parts:
                    archive.write(path, Path('KeybardOverlay') / path.relative_to(HOST))
        archive.writestr('KeybardOverlay/keybard_host/build.json', build_json())
        for name in ('Start-Windows.cmd', 'Start-Paranoid.cmd', 'Open-Paranoid.cmd', 'README.md', 'RELEASE-NOTES.md', 'requirements.txt', 'toggle.py'):
            archive.write(HOST / name, Path('KeybardOverlay') / name)
        # Linux and macOS scripts: LF line endings and the executable bit, whatever the build machine is.
        for source, name in ((HOST / 'start-linux.sh', 'start-linux.sh'), (HOST / 'start-macos.sh', 'start-macos.sh'),
                             (HOST / 'packaging' / 'linux' / '60-svalboard.rules', '60-svalboard.rules'),
                             (HOST / 'packaging' / 'linux' / 'install-udev-rule.sh', 'install-udev-rule.sh')):
            info = zipfile.ZipInfo(f'KeybardOverlay/{name}', (2026, 1, 1, 0, 0, 0))
            info.external_attr = (0o755 if name.endswith('.sh') else 0o644) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # Unix, so the mode above applies when extracted on Linux
            archive.writestr(info, source.read_bytes().replace(b'\r\n', b'\n'))
        for path in web_files:
            archive.write(path, Path('KeybardOverlay/web') / path.relative_to(DIST))
        # Paranoid mode serves the single-file build; it is also usable on its own.
        archive.write(PARANOID, Path('KeybardOverlay/web-paranoid/index.html'))
        archive.writestr('KeybardOverlay/web-paranoid/SHA256SUMS.txt', f'{hashlib.sha256(PARANOID.read_bytes()).hexdigest()}  index.html\n')
        archive.write(PARANOID, Path('KeybardOverlay') / PARANOID.name)
    print(destination)

if __name__ == '__main__': package()
