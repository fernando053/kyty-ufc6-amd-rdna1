#!/usr/bin/env python3
"""Maintainer tool: build the runtime release ZIP from this working folder.

The public repo is lightweight; binary/shaders/FSR payload is kept out of Git and combined here
with tracked files (README/docs/configs/source) for the GitHub Release asset.
"""
import hashlib, os, subprocess, sys, zipfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAYLOAD = [
    'UFC6-Launcher.exe', 'kyty_emulator.exe', 'ufc6_menu_config.exe', 'ufc6_menu_icons.exe',
    'ufc6_menu_restart.exe', 'ufc6_menu_layer.dll', 'ufc6_menu_layer.json', 'ufc6_pthread_original.dll',
    'version.dll', 'winmm.dll', 'libwinpthread-1.dll', 'msvcp140.dll', 'msvcp140_atomic_wait.dll',
    'msvcp140_codecvt_ids.dll', 'vcruntime140.dll', 'vcruntime140_1.dll',
    'parsectagon-overlay-kyty-changes.patch', 'parsectagon.png',
    'shader_map.json', 'shaders', 'fsr', 'dlss', 'rdna1/ufc6_barycentric_layer.dll',
]
TOP = ['kyty-ufc6-amd-rdna1']
def walk(rel):
    p = os.path.join(ROOT, rel)
    if os.path.isfile(p): return [rel]
    out = []
    for d, _, fs in os.walk(p):
        for f in fs:
            out.append(os.path.relpath(os.path.join(d, f), ROOT).replace('\\', '/'))
    return out
def main():
    tracked = subprocess.check_output(['git', 'ls-files'], cwd=ROOT, text=True).splitlines()
    payload = []
    for rel in PAYLOAD:
        if not os.path.exists(os.path.join(ROOT, rel)):
            print(f'missing payload: {rel}', file=sys.stderr); return 1
        payload += walk(rel)
    files = sorted(set(tracked) | set(payload))
    outdir = os.path.join(ROOT, 'dist'); os.makedirs(outdir, exist_ok=True)
    name = 'kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1.zip'
    zpath = os.path.join(outdir, name)
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in files:
            z.write(os.path.join(ROOT, f), 'kyty-ufc6-amd-rdna1-v1.3.5-AMD-RDNA1/' + f)
    h = hashlib.sha256(open(zpath, 'rb').read()).hexdigest()
    open(os.path.join(outdir, 'SHA256SUMS.txt'), 'w').write(f'{h}  {name}\n')
    print(f'{zpath} ({os.path.getsize(zpath)/1e6:.1f} MB, {len(files)} files)\nSHA256 {h}')
    return 0
if __name__ == '__main__':
    sys.exit(main())
