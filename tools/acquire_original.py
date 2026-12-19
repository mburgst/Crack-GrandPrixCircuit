"""Acquire identified original-media evidence, retaining immutable input bytes."""
from pathlib import Path
import concurrent.futures
import datetime
import hashlib
import json
import urllib.parse
import urllib.request
import re
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / 'original'
HEADERS = {'User-Agent': 'GrandPrixCircuit-original-preservation/1.0'}

def get(url, destination):
    destination = Path(destination)
    if destination.exists():
        data = destination.read_bytes()
    else:
        with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=50) as response:
            data = response.read()
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    return {'path': str(destination.relative_to(ROOT)), 'url': url, 'bytes': len(data),
            'sha1': hashlib.sha1(data).hexdigest(), 'sha256': hashlib.sha256(data).hexdigest()}

def metadata():
    names = ['File:Streams GrandPrixCircuit tnt.zip', 'File:GrandPrixCircuit tnt s0.g64',
             'File:Streams GrandPrixCircuit rakki.zip', 'File:GrandPrixCircuit rakki s0.g64',
             'File:Streams GrandPrixCircuit Accolade stefanh.zip', 'File:GrandPrixCircuit Accolade stefanh s0.g64',
             'File:Streams Accolade GrandPrixCircuit CZ.zip', 'File:Accolade GrandPrixCircuit CZ s0.g64']
    query = urllib.parse.urlencode({'action':'query', 'format':'json', 'prop':'imageinfo',
          'iiprop':'url|size|sha1|timestamp', 'titles':'|'.join(names)})
    receipt = get('https://preservation64.de/api.php?' + query, ORIGINAL/'preservation64-imageinfo.json')
    print(json.dumps(receipt))
    get('https://preservation64.de/api.php?' + urllib.parse.urlencode({'action':'parse','page':'Grand_Prix_Circuit','prop':'wikitext','format':'json'}), ORIGINAL/'preservation64-page.json')
    data = json.loads((ORIGINAL/'preservation64-imageinfo.json').read_bytes())
    def download(page):
        if 'imageinfo' not in page:
            return {'title':page['title'],'status':'missing'}
        info=page['imageinfo'][0]
        try:
            rec = get(info['url'], ORIGINAL/'preservation64'/page['title'][5:])
            rec.update({'catalogue_title':page['title'], 'expected_sha1':info['sha1'], 'sha1_match':rec['sha1']==info['sha1']})
            return rec
        except Exception as e:
            return {'title':page['title'],'url':info['url'],'status':'download_failed','error':str(e)}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(download, data['query']['pages'].values()))
    (ORIGINAL/'preservation64-downloads.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
    for rec in records: print(json.dumps(rec))

if __name__=='__main__':
    metadata()
    indexurl = 'https://archive.org/download/C64_Preservation_Project_10th_Anniversary_Collection/C64_Preservation_Project_10th_Anniversary_Collection_G64.zip/'
    get(indexurl, ORIGINAL/'c64pp-g64-member-index.html')
    html = (ORIGINAL/'c64pp-g64-member-index.html').read_text(encoding='utf-8')
    urls = ['https:' + x for x in re.findall(r'href="([^"]+)"', html) if 'grand_prix_circuit' in x.lower()]
    def archive_download(url):
        name=urllib.parse.unquote(url.rsplit('%2F',1)[-1])
        destination=ORIGINAL/'c64pp'/name
        rec=get(url,destination)
        with zipfile.ZipFile(destination) as z:
            rec['members']=[]
            for info in z.infolist():
                target=ORIGINAL/'c64pp'/Path(info.filename).name
                if target.exists() and target.read_bytes()!=z.read(info): raise ValueError('Existing member mismatch')
                target.write_bytes(z.read(info))
                rec['members'].append({'path':str(target.relative_to(ROOT)),'bytes':info.file_size,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'sha1':hashlib.sha1(target.read_bytes()).hexdigest()})
        return rec
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(archive_download,urls))
    (ORIGINAL/'c64pp-g64-provenance.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
    for rec in records: print(json.dumps(rec))
    nbzindex = 'https://archive.org/download/C64_Preservation_Project_10th_Anniversary_Collection/C64_Preservation_Project_10th_Anniversary_Collection.zip/'
    get(nbzindex, ORIGINAL/'c64pp-nbz-member-index.html')
    html=(ORIGINAL/'c64pp-nbz-member-index.html').read_text(encoding='utf-8')
    urls=['https:'+x for x in re.findall(r'href="([^"]+)"',html) if 'grand_prix_circuit' in x.lower()]
    def raw_download(url):
        name=urllib.parse.unquote(url.rsplit('%2F',1)[-1])
        return get(url,ORIGINAL/'c64pp'/name)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        records=list(pool.map(raw_download,urls))
    (ORIGINAL/'c64pp-nbz-provenance.json').write_text(json.dumps(records,indent=2)+'\n',encoding='utf-8')
    for rec in records: print(json.dumps(rec))
