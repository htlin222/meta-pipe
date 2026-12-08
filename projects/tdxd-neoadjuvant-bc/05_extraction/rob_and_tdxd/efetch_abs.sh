#!/bin/bash
# usage: efetch_abs.sh pmid,pmid
curl -s "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pubmed&id=$1&rettype=abstract&retmode=text"
