#!/usr/bin/env python3
"""Publish only completed, hash-bound physical DBG2 receiver tests."""
import argparse, json, shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
A='<!-- promiscuwu-hardware-matrix:start -->'
B='<!-- promiscuwu-hardware-matrix:end -->'
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--matrix',type=Path,required=True)
args=p.parse_args()
rows=json.loads((args.matrix/'matrix.json').read_text())
passed=[dict(x,attempts=[a for a in x['attempts'] if a['passed']]) for x in rows if x['passed']]
dest=ROOT/'build/release/hardware-proof/stock-matrix'
dest.mkdir(parents=True,exist_ok=True)
for row in passed:
    name=row['stock_version']+'-'+row['stock_sha256'][:12]
    source=args.matrix/name/row['mode']
    target=dest/name/row['mode'];target.mkdir(parents=True,exist_ok=True)
    (target/'result.json').write_text(json.dumps(row,indent=2)+'\n')
    for attempt in row['attempts']:
        if attempt['passed']:
            src=source/('attempt-%02d'%attempt['number'])
            shutil.copytree(src,target/src.name,dirs_exist_ok=True)
(dest/'matrix.json').write_text(json.dumps(passed,indent=2)+'\n')
by_version={}
for row in passed:by_version.setdefault((row['stock_version'],row['stock_sha256'][:12]),set()).add(row['mode'])
lines=['## Physical receiver results','',
 'These runs use the actual PromiscUwU sender and a stock-derived, recoverable DBG2 receiver over the bench RF path. The receiver monitor observes memory and registers; the payload is delivered by radio. Each receiver image first passes its QEMU recovery and payload tests. A blank cell means no completed physical confirmation for that combination. The separate stock-image QEMU matrices above remain the complete sixteen-version comparison.','',
 '| Receiver lineage | Stock hash | Moan freeze | Groan red/green |',
 '| --- | --- | --- | --- |']
for (version,sha),modes in sorted(by_version.items()):
    lines.append(f'| `{version}` | `{sha}` | '+('Confirmed' if 'moan' in modes else '—')+' | '+('Confirmed' if 'groan' in modes else '—')+' |')
lines+=['','The saved results under `build/release/hardware-proof/stock-matrix/` include the exact monitor and sender identities, accepted-header/copy counters, CPU registers, and fault or LED samples.']
section=A+'\n'+'\n'.join(lines)+'\n'+B
for name in ('README.md','MOAN.md'):
    path=ROOT/name;s=path.read_text()
    if A in s:
        head,tail=s.split(A,1);_,tail=tail.split(B,1);s=head+section+tail
    else:
        marker='<!-- promiscuwu-groan-matrix:end -->';s=s.replace(marker,marker+'\n\n'+section)
    path.write_text(s)
print('Published',len(passed),'physical payload confirmations')
