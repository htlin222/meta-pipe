import csv,sys
ids=set(sys.argv[1].split(','))
for r in csv.DictReader(open('../../03_screening/round-01/enriched_all.csv')):
    if r['pmid'] in ids:
        print('=====',r['pmid'],r['record_id'],r['journal'],r['year']); print(r['title']); print(r['abstract']); print()
