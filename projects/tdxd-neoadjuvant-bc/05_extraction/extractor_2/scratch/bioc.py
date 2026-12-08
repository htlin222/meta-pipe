import json,sys,re,subprocess
pmc=sys.argv[1]; pats=sys.argv[2:]
fn=f'dl/{pmc}.json'
import os
if not os.path.exists(fn):
    subprocess.run(['curl','-s',f'https://www.ncbi.nlm.nih.gov/research/bionlp/RESTful/pmcoa.cgi/BioC_json/{pmc}/unicode','-o',fn])
try: d=json.load(open(fn))
except Exception as e: print('FAIL',open(fn).read()[:300]); sys.exit()
for doc in d[0]['documents']:
  for p in doc['passages']:
    t=p.get('text',''); ty=p['infons'].get('type','')
    if any(re.search(x,t,re.I) for x in pats):
      print(f'[{ty}]',t[:3000]);print('---')
