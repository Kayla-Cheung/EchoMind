"""EchoMind Phase 1: cached baseline diagnostic and raw memory-log conversion.
Standard library only. No LLM calls. See --help. This is not the authors' scoring code.
"""
import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.request import urlretrieve

REPO = 'https://huggingface.co/datasets/LLM-Digital-Twin/Twin-2K-500/resolve/'
PREFIX = 'LLM_simulation_results/'
FOLDER = PREFIX + 'GPT4.1-mini-simulation-llm-vs-human/'
FILES = {'mapping': PREFIX + 'wave4_formatted_to_catalog_mapping.json',
         'llm': FOLDER + 'responses_llm_imputed_formatted.csv',
         'prior': FOLDER + 'responses_wave1_3_formatted.csv',
         'human': FOLDER + 'responses_wave4_formatted.csv'}

def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')

def normalize(s):
    s = str(s or '').strip()
    if s.lower() in {'', 'nan', 'null', 'none', 'na', 'n/a'}:
        return None
    try:
        n = Decimal(s)
        if n.is_finite():
            return format(n.normalize(), 'f')
    except InvalidOperation:
        pass
    return s

def read_table(path, cols):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        if len(headers) != len(set(headers)):
            raise ValueError(f'Duplicate headers in {path.name}')
        idcol = next((k for k in ['TWIN_ID', 'pid', 'PID'] if k in headers), None)
        if not idcol or set(cols) - set(headers):
            raise ValueError(f'ID or required columns missing: {path.name}')
        records = {}
        for row in reader:
            pid = normalize(row[idcol])
            if pid is None:
                continue
            if pid in records:
                raise ValueError(f'Duplicate participant ID in {path.name}')
            records[pid] = {col: normalize(row[col]) for col in cols}
        return records

def acquire(directory, revision):
    paths = {}
    directory.mkdir(parents=True, exist_ok=True)
    for key, remote in FILES.items():
        path = directory / Path(remote).name
        if not path.exists():
            tmp = path.with_suffix(path.suffix + '.part')
            urlretrieve(REPO + revision + '/' + remote, tmp)
            tmp.replace(path)
        paths[key] = path
    return paths

def score(args):
    directory = Path(args.data)
    paths = acquire(directory, args.revision) if args.download else {k: directory / Path(v).name for k,v in FILES.items()}
    mapping = json.loads(paths['mapping'].read_text(encoding='utf-8'))
    cols = [m['formatted_column'] for m in mapping if m['QuestionID'] == args.qid]
    if not cols or len(cols) != len(set(cols)):
        raise ValueError('Missing or duplicated mapped task columns')
    tables = {key: read_table(paths[key], cols) for key in ('human', 'llm', 'prior')}
    human = tables['human']
    eligible = [(pid,c,v) for pid,row in human.items() for c,v in row.items() if v is not None]
    if not eligible:
        raise ValueError('No observed human answers')
    allowed = {c: {v for _,k,v in eligible if c==k} for c in cols}
    if any(len(v)!=2 for v in allowed.values()):
        raise ValueError('Expected two observed response codes per item. Audit encoding and task first.')
    result = {'status':'cached exact-match diagnostic; not verified published metric',
              'qid':args.qid, 'revision_requested':args.revision,
              'source_sha256':{k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()},
              'columns':cols,'response_codes':{c:sorted(v) for c,v in allowed.items()},
              'row_counts':{k:len(t) for k,t in tables.items()},
              'human_observed_n':len(eligible), 'conditions':{}}
    for key in ('llm','prior'):
        other = tables[key]
        pairs = [(pid,c,v,other.get(pid,{}).get(c)) for pid,c,v in eligible]
        valid = [(pid,c,h,p) for pid,c,h,p in pairs if p in allowed[c]]
        correct = sum(h==p for _,_,h,p in valid)
        result['conditions'][key] = {'correct':correct,'valid_n':len(valid),
            'missing_or_invalid_n':len(pairs)-len(valid),
            'accuracy_valid_only':correct/len(valid) if valid else None,
            'accuracy_all_observed_human_items':correct/len(pairs),
            'per_item':{c:{'matched_n':sum(k==c for _,k,_,_ in valid),
                'human_counts':dict(Counter(h for _,k,h,p in valid if k==c)),
                'comparison_counts':dict(Counter(p for _,k,h,p in valid if k==c))} for c in cols}}
    write_json(args.out,result)
    print(json.dumps(result,indent=2))

def walk_questions(node, block=None):
    if isinstance(node, list):
        for x in node: yield from walk_questions(x,block)
    elif isinstance(node, dict):
        block = node.get('BlockName',block)
        if 'QuestionID' in node:
            yield block,node
        else:
            for v in node.values():
                if isinstance(v,(dict,list)): yield from walk_questions(v,block)

def logs(args):
    row = json.loads(Path(args.persona).read_text(encoding='utf-8'))
    # Accept an exported wave_split row, never full_persona.
    pid = str(row['pid'])
    source = row['wave1_3_persona_json']
    if isinstance(source,str): source=json.loads(source)
    mapping=json.loads(Path(args.mapping).read_text(encoding='utf-8'))
    forbidden={m['QuestionID'] for m in mapping} | set(args.exclude)
    persistent=set(args.persistent)
    if persistent & forbidden: raise ValueError('Persistent ID overlaps evaluation IDs')
    profile=[]; memory=[]; skipped=[]
    for block,q in walk_questions(source):
        qid=q['QuestionID']
        if qid in forbidden:
            skipped.append(qid); continue
        answer=q.get('Answers')
        if answer is None or answer=={} or answer==[] or answer=='': continue
        record={'memory_id':f'M{len(profile)+len(memory)+1:04d}', 'source':'wave1_3_persona_json',
                'block':block,'question_id':qid,'stimulus':{k:v for k,v in q.items() if k!='Answers'},'observed_response':answer}
        (profile if qid in persistent else memory).append(record)
    if not memory: raise ValueError('No eligible behavioral memories; inspect source schema')
    write_json(args.out,{'pid':pid,'persistent_profile':profile,'memory_logs':memory,
        'retrieval':False,'reflection':False,'excluded_question_ids':sorted(forbidden),
        'skipped_present_ids':sorted(set(skipped)),
        'warning':'Exact-ID exclusion only; manually audit equivalent questions, sensitive fields and answer encoding before inference.'})
    print(f'Wrote {len(profile)} persistent records and {len(memory)} logs. Semantic leakage review required.')

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(required=True)
    s=sub.add_parser('score',help='Compare cached published predictions with human records')
    s.add_argument('--data',default='data/twin_cached'); s.add_argument('--download',action='store_true'); s.add_argument('--revision',default='f883165'); s.add_argument('--qid',default='QID198'); s.add_argument('--out',default='results/cached_baseline.json'); s.set_defaults(fn=score)
    l=sub.add_parser('logs',help='Convert one exported wave_split row to observed logs')
    l.add_argument('--persona',required=True); l.add_argument('--mapping',required=True); l.add_argument('--persistent',nargs='*',default=[]); l.add_argument('--exclude',nargs='*',default=[]); l.add_argument('--out',required=True); l.set_defaults(fn=logs)
    args=p.parse_args(); args.fn(args)
if __name__=='__main__': main()
