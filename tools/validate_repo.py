#!/usr/bin/env python3
import glob, json, os, sys
def main():
    for p in glob.glob('**/*.json', recursive=True):
        json.load(open(p, encoding='utf-8-sig'))
        print('json ok', p)
    required = ['README.md','CHANGELOG.md','LICENSE.txt','source/kytyps5-ufc6-rdna1.patch',
                'jogar.ps1','precarregar-cache.ps1','ufc6-visual-01.004.json',
                'ufc6-visual-01.004.performance.json','ufc6-visual-01.004.quality08.json','ufc6-visual-01.004.quality09.json','ufc6-visual-01.004.quality10.json','docs/media/fight.webp','rdna1/ufc6_barycentric_layer.cpp']
    for p in required:
        assert os.path.exists(p), f'missing {p}'
    if os.path.isdir('shaders'):
        assert len(glob.glob('shaders/*.spv')) == len(glob.glob('shaders/*.meta'))
    patch = open('source/kytyps5-ufc6-rdna1.patch', encoding='utf-8', errors='ignore').read()
    assert 'ResourceMaterialization.cpp' in patch and 'pipelineCache.cpp' in patch
    print('repo checks ok')
    return 0
if __name__ == '__main__':
    sys.exit(main())
