import csv,re,sys
rows=list(csv.DictReader(open('03_screening/round-01/enriched_all.csv')))
print(rows[0].keys(), len(rows))
trials=list(csv.DictReader(open('04_fulltext/trials_for_fulltext.csv')))
ids=[]
for t in trials:
    for m in re.finditer(r'(\S+) \(PMID ([^,]+), DOI ([^)]+)\)', t['records']):
        ids.append((t['trial'],m.group(1),m.group(2),m.group(3)))
out=open('05_extraction/extractor_1/abstracts.txt','w')
idcol=[k for k in rows[0] if 'id' in k.lower()]
for tr,rid,pm,doi in ids:
    hit=[r for r in rows if rid in r.values() or (pm!='NA' and r.get('pmid')==pm) or r.get('doi','').lower()==doi.lower()]
    for r in hit[:1]:
        out.write(f"\n===== {tr} | {rid} | PMID {pm}\nTITLE: {r.get('title')}\n{r.get('abstract')}\n")
    if not hit: out.write(f"\n===== {tr} | {rid} NOT FOUND\n")
