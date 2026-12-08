import csv,sys
P='/home/user/meta-pipe/projects/tdxd-neoadjuvant-bc/'
ab={r['record_id']:r for r in csv.DictReader(open(P+'03_screening/round-01/enriched_all.csv'))}
for rid in sys.argv[1:]:
    r=ab[rid]; print('==',rid,r['pmid'],r['title']); print(r['abstract']); print()
