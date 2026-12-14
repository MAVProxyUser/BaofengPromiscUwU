#!/usr/bin/env python3
"""Verify every repository Markdown link against files that will ship in Git."""
import argparse,re,subprocess
from pathlib import Path
from urllib.parse import unquote,urlsplit
from markdown_it import MarkdownIt
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);p.add_argument('--tracked-only',action='store_true');a=p.parse_args();r=a.root.resolve()
cmd=['git','-C',str(r),'ls-files','--cached']
if not a.tracked_only:cmd+=['--others','--exclude-standard']
names={s.decode() for s in subprocess.check_output(cmd+['-z']).split(b'\0') if s};errors=[];checked=0
for name in sorted(x for x in names if x.endswith('.md')):
 f=r/name
 if not f.is_file():continue
 text=f.read_text();refs=re.findall(r'<(?:img|a)\b[^>]*\b(?:src|href)=["\']([^"\']+)',text)
 for t in MarkdownIt('commonmark').enable('table').parse(text):
  for c in t.children or []:
   u=c.attrGet('src') if c.type=='image' else c.attrGet('href') if c.type=='link_open' else None
   if u:refs.append(u)
 for value in refs:
  u=urlsplit(value)
  if u.scheme or u.netloc or not u.path:continue
  q=(f.parent/unquote(u.path)).resolve();checked+=1
  if not q.is_relative_to(r):errors.append(f'{name}: escapes repository: {value}');continue
  rel=q.relative_to(r).as_posix()
  if not q.exists():errors.append(f'{name}: missing: {value}')
  elif q.is_file() and rel not in names:errors.append(f'{name}: omitted from Git source: {value}')
  elif q.is_dir() and not any(n.startswith(rel.rstrip('/')+'/') for n in names):errors.append(f'{name}: empty/untracked directory: {value}')
if errors:raise SystemExit('\n'.join(errors))
print(f'PASS: {checked} repository Markdown references')
