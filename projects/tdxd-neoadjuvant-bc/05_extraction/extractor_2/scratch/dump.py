import csv,re,sys
P='/home/user/meta-pipe/projects/tdxd-neoadjuvant-bc/'
trials=list(csv.DictReader(open(P+'04_fulltext/trials_for_fulltext.csv')))
ab={r['record_id']:r for r in csv.DictReader(open(P+'03_screening/round-01/enriched_all.csv'))}
out=open('abstracts.txt','w')
for t in reversed(trials):
    out.write('#'*20+' '+t['trial']+'\n')
    for rid in re.findall(r'(\S+) \(PMID',t['records']):
        r=ab.get(rid)
        if not r: out.write(f'-- {rid}: NOT IN CSV\n');continue
        out.write(f"-- {rid} | {r['pmid']} | {r['doi']} | {r['journal']} | {r['title']}\n{r['abstract']}\n\n")
print(len(trials))
