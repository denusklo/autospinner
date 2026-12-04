"""Evaluate reviewed names, not copy identity. Do not fit the threshold on these queries."""
from collections import Counter
import json

from build_portrait_dataset import DATA, normalize
from match_portrait import gallery, nearest, THRESHOLD
from portrait_archive import FULL,D8,CARDS,CARDS2


def evaluate(rows, query_run, reference_runs):
    queries=[r for r in rows if r['run']==query_run]; details=[]
    if not queries: raise ValueError('Build the archive gallery first.')
    for q in queries:
        train=[r for r in rows if r['gallery'] and r['run'] in reference_runs and r['grid']!=q['grid']
               and r['slot']!=q['slot'] and r['detail']!=q['detail'] and r['crop_hash']!=q['crop_hash']]
        pred,d=nearest(q['vector'],train)
        details.append(dict(slot=q['slot'],truth=q['name'],prediction=pred,distance=d,
                            known=any(r['name']==q['name'] for r in train),reference_count=len(train)))
    score=Counter('unknown' if r['prediction']=='unknown' else 'correct' if r['prediction']==r['truth'] else 'wrong' for r in details)
    n=len(details); correct=score['correct']; unknown=score['unknown']; known=sum(r['known'] for r in details)
    print(f'{query_run} vs {reference_runs}: correct {correct}/{n} ({correct/n:.1%}), unknown {unknown}/{n} ({unknown/n:.1%}), wrong {score["wrong"]}, covered {known}/{n}')
    return dict(query=query_run,references=reference_runs,correct=correct,unknown=unknown,wrong=score['wrong'],covered=known,rows=details)


def main():
    rows=gallery(); output=[]
    for run,refs in [(FULL,[FULL]),(D8,[FULL]),(CARDS,[FULL,CARDS2]),(CARDS2,[FULL,CARDS]),(CARDS2,[CARDS2])]:
        output.append(evaluate(rows,run,refs))
    for run in (FULL,CARDS,CARDS2):
        rr=[r for r in rows if r['run']==run]; hits=sum(normalize(r['ocr_name'] or '')==normalize(r['name']) for r in rr)
        print(f'{run}: exact normalized OCR names {hits}/{len(rr)}; readable No. {sum(r["ocr_no"] is not None for r in rr)}, Lv {sum(r["ocr_lv"] is not None for r in rr)}')
    (DATA/'evaluation.json').write_text(json.dumps(dict(threshold=THRESHOLD,tests=output),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__': main()
