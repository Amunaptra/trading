"""Fixed own-only vs own+peer information, never signal admission or PnL."""
import argparse
from collections import defaultdict, Counter
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import Bar,FIVE

ARCHIVE='a4d35e7f12be630e4c9c41488937fa766179944be8effdf192b3be50c157b433'
COLUMNS=('symbol','close_time','forecast_asof','own_previous','own_current','peer_direction',
         'own_counts','augmented_counts','target_direction','target_received_at','status')


def sign(value):return (value>0)-(value<0)


def peer_directions(ratios):
    if len(ratios)<3:raise ValueError('peer_members_required')
    ordered=sorted((value,symbol) for symbol,value in ratios.items());n=len(ordered)-1
    output={}
    for removed,(_,symbol) in enumerate(ordered):
        def value(index):return ordered[index+int(removed<=index)][0]
        median_sign=sign(value(n//2)-1) if n%2 else sign(value(n//2-1)*value(n//2)-1)
        output[symbol]=median_sign
    return output


def probabilities(counts):
    return tuple(Fraction(2*c+1,2*sum(counts)+3) for c in counts)


class Core:
    def __init__(self,symbols):
        symbols=tuple(symbols)
        if len(symbols)<3 or len(set(symbols))!=len(symbols):raise ValueError('fixed_unique_peer_universe')
        self.symbols=tuple(sorted(symbols));self.previous={};self.previous_directions=None
        self.last_close=None;self.last_asof=None;self.pending={};self.records=[]
        self.own={s:defaultdict(lambda:[0,0,0]) for s in self.symbols}
        self.augmented={s:defaultdict(lambda:[0,0,0]) for s in self.symbols}

    def consume(self,frame):
        if set(frame)!=set(self.symbols):raise ValueError('fixed_membership_incomplete')
        bars={};received={}
        for symbol,raw in frame.items():
            bars[symbol]=Bar.parse(raw);received[symbol]=raw['received_at_ms']
            if raw.get('closed') is not True or raw.get('symbol')!=symbol or raw.get('market_environment')!='binance_usdm_public':
                raise ValueError('original_closed_public_required')
            if type(received[symbol]) is not int or received[symbol]<=bars[symbol].close_time:
                raise ValueError('original_receipt_clock')
        clocks={b.close_time for b in bars.values()}
        if len(clocks)!=1:raise ValueError('simultaneous_close_required')
        close=next(iter(clocks));at=max(received.values())
        if self.last_close is not None and close-self.last_close!=FIVE:raise ValueError('cohort_gap_or_duplicate')
        if self.last_asof is not None and at<self.last_asof:raise ValueError('cohort_receipt_rewind')
        ratios={s:Fraction(str(bars[s].close))/Fraction(str(self.previous[s].close)) for s in self.symbols} if self.previous else None
        directions={s:sign(v-1) for s,v in ratios.items()} if ratios else None
        peer=peer_directions(ratios) if ratios else None
        # Complete all prior labels before ANY current forecast, not per-symbol
        # fit/predict interleaving within a simultaneous cross-section.
        if directions:
            for s,old in self.pending.items():
                y=directions[s];index=y+1
                if close<=old[2]:
                    old[10]='PRE_VISIBLE_TARGET_CLOCK_UNKNOWN'
                else:
                    old[8]=y;old[9]=received[s];old[10]='KNOWN_NEXT_DIRECTION'
                    key=(old[3],old[4]);self.own[s][key][index]+=1
                    self.augmented[s][(*key,old[5])][index]+=1
        pending={};added=[]
        for s in self.symbols:
            if self.previous_directions is None:
                row=[s,close,at,None,directions[s] if directions else None,
                     peer[s] if peer else None,None,None,None,None,'WARMUP_PRICE_HISTORY']
            else:
                key=(self.previous_directions[s],directions[s])
                row=[s,close,at,*key,peer[s],list(self.own[s][key]),list(self.augmented[s][(*key,peer[s])]),
                     None,None,'RIGHT_CENSORED_NEXT_DIRECTION']
                pending[s]=row
            added.append(row)
        self.records.extend(added);self.pending=pending;self.previous=bars
        self.previous_directions=directions;self.last_close=close;self.last_asof=at
        return added


def summarize(records):
    known=[r for r in records if r[10]=='KNOWN_NEXT_DIRECTION']
    groups=defaultdict(list)
    for row in known:groups[row[1]].append(row)
    def scores(rows):
        values={'own':[],'augmented':[]}
        for row in rows:
            y=row[8]+1
            for name,column in (('own',6),('augmented',7)):
                p=tuple(map(float,probabilities(row[column])))
                values[name].append((-math.log(p[y]),math.fsum((v-int(j==y))**2 for j,v in enumerate(p))))
        return {name:dict(log_loss=math.fsum(x[0] for x in vals)/len(vals),
                          brier=math.fsum(x[1] for x in vals)/len(vals)) if vals else None
                for name,vals in values.items()}
    return dict(source_rows=len(records),status_counts=dict(Counter(r[10] for r in records)),
        known_targets=len(known),class_counts=dict(Counter(str(r[8]) for r in known)),scores=scores(known),
        per_close=[dict(close_time=at,n=len(rows),scores=scores(rows)) for at,rows in sorted(groups.items())],
        independent_sample_count_not_established=True,confidence_interval_not_estimated=True,
        economic_decision='NOT_PROVIDED',PnL_or_fee_forecast=None)


def analyze(archive):
    histories=archive['histories'];symbols=tuple(sorted(histories))
    if len(symbols)!=522 or archive['unavailable']:raise ValueError('frozen522_required')
    clocks=None
    for symbol,history in histories.items():
        current=tuple(r['close_time'] for r in history)
        if clocks is None:clocks=current
        if current!=clocks or len(current)!=87:raise ValueError('frozen_synchronized_history')
        if any(r['received_at_ms']>archive['saved_at_ms'] for r in history):raise ValueError('future_archive_receipt')
    core=Core(symbols)
    for i in range(len(clocks)):core.consume({s:histories[s][i] for s in symbols})
    result=dict(columns=COLUMNS,records=core.records,summary=summarize(core.records),symbols=len(symbols),
                closed_snapshots=len(clocks),universe_role='FIXED_RETAINED_COHORT_NOT_ASOF_GLOBAL_UNIVERSE_RECONSTRUCTION',
                entry_or_exit_policy_implemented=False,economic_validation=False,
                runtime_authority='NONE',execution_authority='NONE',market_requests=0,financial_changes=0)
    if len(core.records)!=45414:raise ValueError('whole_source_count')
    return result


def main():
    parser=argparse.ArgumentParser()
    for key in ('archive','contract','output'):parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    if args.archive.stat().st_size>64*1024**2:raise ValueError('archive_bound')
    raw=args.archive.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ARCHIVE:raise ValueError('original_archive_pin')
    result=analyze(json.loads(raw));result.update(archive_sha256=ARCHIVE,
        contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x',encoding='utf-8',newline='\n') as out:
        json.dump(result,out,sort_keys=True,separators=(',',':'))
    print(json.dumps({k:v for k,v in result.items() if k not in ('records','summary')}))
    print(json.dumps({k:v for k,v in result['summary'].items() if k!='per_close'}))


if __name__=='__main__':main()
