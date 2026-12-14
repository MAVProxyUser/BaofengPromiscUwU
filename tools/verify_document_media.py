#!/usr/bin/env python3
"""Check all local guide media and the repository-visible spectrogram copies."""
import hashlib,json,re,subprocess,sys
from pathlib import Path
from urllib.parse import unquote,urlsplit
from markdown_it import MarkdownIt

ROOT=Path(__file__).resolve().parents[1]
subprocess.run([sys.executable,str(ROOT/'tools/verify_markdown_links.py')],check=True)
media=set()
for name in ('README.md','MOAN.md'):
    path=ROOT/name;text=path.read_text()
    for token in MarkdownIt('commonmark').enable('table').parse(text):
        for child in token.children or []:
            value=child.attrGet('src') if child.type=='image' else child.attrGet('href') if child.type=='link_open' else None
            if value:media.add((name,value))
    media.update((name,value) for value in re.findall(r'<img\b[^>]*\bsrc=["\']([^"\']+)',text))
checked=0
for name,value in sorted(media):
    url=urlsplit(value)
    if url.scheme or url.netloc or not url.path:continue
    p=ROOT/unquote(url.path)
    if p.suffix.lower() not in ('.png','.jpg','.jpeg','.gif','.svg','.wav','.pdf'):continue
    assert p.is_file(),f'{name}: missing {value}'
    if p.suffix.lower() in ('.png','.jpg','.jpeg','.gif'):
        from PIL import Image
        with Image.open(p) as image:image.verify()
    checked+=1
waves=ROOT/'build/release/waveforms'
for row in json.loads((waves/'manifest.json').read_text()):
    name=row['name']+'.png'
    assert (ROOT/'images/waveforms'/name).read_bytes()==(waves/name).read_bytes(),name
assert (ROOT/'PromiscUwU-Guide.pdf').read_bytes()==(ROOT/'build/release/PromiscUwU-Guide.pdf').read_bytes()
print('PASS:',checked,'local document media links and',len(json.loads((waves/'manifest.json').read_text())),'repository-visible spectrograms')
