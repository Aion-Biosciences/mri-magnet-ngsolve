"""Small append-only progress CSVs, closed after every row for concurrent readers."""
import csv,json
def append_record(path,row,columns):
    exists=path.exists()
    with path.open('a',newline='',encoding='utf-8-sig' if not exists else 'utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=columns)
        if not exists:writer.writeheader()
        writer.writerow({k:json.dumps(row.get(k)) if isinstance(row.get(k),(list,dict)) else row.get(k) for k in columns})
        f.flush()
