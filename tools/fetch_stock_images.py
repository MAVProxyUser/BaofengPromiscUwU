#!/usr/bin/env python3
"""Fetch hash-pinned stock DM32 images and audit the public Baofeng S3 bucket."""
import argparse,datetime,hashlib,io,json,re,urllib.parse,urllib.request,xml.etree.ElementTree as ET,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CATALOG=ROOT/'firmware/stock-provenance.json'
BUCKET='https://baofeng.s3.amazonaws.com/'

def sums(b):
    return {n:hashlib.new(n,b).hexdigest() for n in ('md5','sha1','sha256')}

def get(url,cache,refresh=False):
    key=hashlib.sha256(url.encode()).hexdigest();p=cache/key
    if refresh or not p.exists():
        cache.mkdir(parents=True,exist_ok=True)
        with urllib.request.urlopen(url,timeout=90) as r:b=r.read()
        tmp=p.with_suffix('.part');tmp.write_bytes(b);tmp.replace(p)
    return p.read_bytes()

def members(data,name,depth=0):
    if depth>3:raise ValueError('archive nesting too deep')
    if zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for info in z.infolist():
                if info.is_dir() or info.file_size>64*1024*1024:continue
                if info.filename.lower().endswith(('.bin','.zip')):
                    yield from members(z.read(info),name+'!'+info.filename,depth+1)
    elif name.lower().endswith('.bin'):
        yield name,data

def listing():
    ns={'s':'http://s3.amazonaws.com/doc/2006-03-01/'};token=None;objects=[];pages=[]
    while True:
        q={'list-type':'2'}
        if token:q['continuation-token']=token
        with urllib.request.urlopen(BUCKET+'?'+urllib.parse.urlencode(q),timeout=60) as r:raw=r.read()
        pages.append(raw.decode());root=ET.fromstring(raw)
        for x in root.findall('s:Contents',ns):
            objects.append({k:x.findtext('s:'+n,namespaces=ns) for k,n in [('key','Key'),('etag','ETag'),('bytes','Size'),('last_modified','LastModified')]})
        if root.findtext('s:IsTruncated',namespaces=ns)!='true':break
        token=root.findtext('s:NextContinuationToken',namespaces=ns)
        if not token:raise ValueError('truncated listing without continuation token')
    return objects,pages

def version_listing():
    ns={'s':'http://s3.amazonaws.com/doc/2006-03-01/'};q={'versions':''};objects=[];pages=[]
    while True:
        with urllib.request.urlopen(BUCKET+'?'+urllib.parse.urlencode(q),timeout=60) as r:raw=r.read()
        pages.append(raw.decode());root=ET.fromstring(raw)
        for x in root.findall('s:Version',ns):
            objects.append({k:x.findtext('s:'+n,namespaces=ns) for k,n in [('key','Key'),('etag','ETag'),('bytes','Size'),('version_id','VersionId'),('last_modified','LastModified')]})
        if root.findtext('s:IsTruncated',namespaces=ns)!='true':break
        q['key-marker']=root.findtext('s:NextKeyMarker',namespaces=ns)
        q['version-id-marker']=root.findtext('s:NextVersionIdMarker',namespaces=ns)
        if not q['key-marker']:raise ValueError('truncated version listing without marker')
    return objects,pages

def verify(data,row):
    return len(data)==row['bytes'] and all(sums(data)[k]==row[k] for k in ('md5','sha1','sha256'))

def fetch_one(row,dest,cache):
    p=dest/row['file']
    if p.exists():
        if not verify(p.read_bytes(),row):raise ValueError('Existing image differs: '+str(p))
        return 'existing'
    urls=[x['url'] for x in row['official_matches']]+row['mirror_urls'];errors=[]
    for u in dict.fromkeys(urls):
        try:
            for member,b in members(get(u,cache),urllib.parse.unquote(u.split('?',1)[0])):
                if verify(b,row):
                    dest.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
                    return {'url':u,'member':member}
        except Exception as e:errors.append(str(e))
    raise ValueError('No exact source for '+row['file']+': '+'; '.join(errors))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--catalog',type=Path,default=CATALOG);p.add_argument('--stock-dir',type=Path,default=ROOT/'build/release/standalone/stock-images')
    p.add_argument('--support-dir',type=Path,default=ROOT/'build/release/standalone/fixtures')
    p.add_argument('--cache',type=Path,default=ROOT/'build/vendor-downloads');p.add_argument('--refresh-vendor',action='store_true');p.add_argument('--download-all',action='store_true')
    p.add_argument('--report',type=Path,default=ROOT/'build/release/stock-provenance-audit.json');a=p.parse_args();cat=json.loads(a.catalog.read_text());report={'time_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'images':[]}
    if a.refresh_vendor:
        objects,pages=listing();versions,vpages=version_listing()
        versions=[x for x in versions if x.get('version_id') not in (None,'null')]
        candidates=[x for x in objects+versions if re.search(r'dm.?32',x['key'],re.I) and 'firmware' in x['key'].lower() and x['key'].lower().endswith(('.zip','.bin'))]
        report['vendor_listing']={'complete':True,'objects':len(objects),'non_null_versions':len(versions),'pages_sha256':[hashlib.sha256(x.encode()).hexdigest() for x in pages],'version_pages_sha256':[hashlib.sha256(x.encode()).hexdigest() for x in vpages],'candidates':candidates}
        byhash={r['sha256']:r for r in cat['images']};unknown=[]
        for o in candidates:
            url=BUCKET+urllib.parse.quote(o['key'],safe='/')
            if o.get('version_id'):url+='?'+urllib.parse.urlencode({'versionId':o['version_id']})
            blob=get(url,a.cache,refresh=True);container=sums(blob)
            for member,b in members(blob,o['key']):
                h=sums(b);record={'url':url,'member':member,'archive':container,'s3_etag':o['etag'],'image':h}
                if h['sha256'] in byhash:
                    r=byhash[h['sha256']];assert verify(b,r)
                    if record not in r['official_matches']:r['official_matches'].append(record)
                else:unknown.append(record)
        report['unmatched_vendor_members']=unknown;cat['vendor_audit']=report['vendor_listing']
        a.catalog.write_text(json.dumps(cat,indent=2)+'\n')
    for row in cat['images']:
        origin=fetch_one(row,a.stock_dir,a.cache) if a.download_all else None
        f=a.stock_dir/row['file'];ok=f.exists() and verify(f.read_bytes(),row)
        report['images'].append({'file':row['file'],'verified':ok,'official_match':bool(row['official_matches']),'fetched_from':origin,**{k:row[k] for k in ('md5','sha1','sha256')}})
        print(row['version'],'OK' if ok else 'MISSING/MISMATCH','vendor-exact' if row['official_matches'] else 'pinned-mirror',flush=True)
    report['supporting_images']=[]
    for row in cat.get('supporting_images',[]):
        origin=fetch_one(row,a.support_dir,a.cache) if a.download_all else None
        f=a.support_dir/row['file'];ok=f.exists() and verify(f.read_bytes(),row)
        report['supporting_images'].append({'file':row['file'],'verified':ok,'fetched_from':origin,'sha256':row['sha256']})
    a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(report,indent=2)+'\n')
    return 0 if all(x['verified'] for x in report['images']+report['supporting_images']) else 1
if __name__=='__main__':raise SystemExit(main())
