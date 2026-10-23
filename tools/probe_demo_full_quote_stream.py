"""Bounded read-only comparison of full Demo subscriptions and a small shard."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json
from pathlib import Path
import time

from websockets.sync.client import connect


def probe(symbols, seconds):
    begin = time.monotonic()
    counts = Counter()
    age_min = None
    age_max = None
    sample = None
    error = None
    try:
        with connect('wss://demo-fstream.binance.com/public/ws', open_timeout=7,
                     ping_interval=20, ping_timeout=20,
                     max_queue=max(32, len(symbols))) as ws:
            pending = set(range(1, (len(symbols)+63)//64+1))
            for index, start in enumerate(range(0, len(symbols), 64)):
                if index:
                    time.sleep(.25)
                ws.send(json.dumps(dict(method='SUBSCRIBE',
                    params=[s.lower()+'@bookTicker' for s in symbols[start:start+64]],
                    id=index+1)))
            while time.monotonic()-begin < seconds:
                try:
                    event = json.loads(ws.recv(timeout=2))
                except TimeoutError:
                    counts['idle'] += 1
                    continue
                if 'id' in event:
                    pending.discard(event['id'])
                    counts['ack' if event.get('result', 'BAD') is None else 'bad_ack'] += 1
                    continue
                event = event.get('data', event)
                counts['events'] += 1
                if sample is None:
                    sample = {k:event.get(k) for k in ('e','s','E','T','u','b','a')}
                if isinstance(event.get('E'), int):
                    age = int(time.time()*1000)-event['E']
                    counts['fresh' if 0 <= age <= 2000 else 'stale'] += 1
                    age_min = age if age_min is None else min(age_min, age)
                    age_max = age if age_max is None else max(age_max, age)
    except Exception as exc:
        error = dict(type=type(exc).__name__, text=str(exc))
    return dict(symbols=len(symbols), seconds=round(time.monotonic()-begin, 3),
                counts=dict(counts), min_age=age_min, max_age=age_max, sample=sample,
                error=error)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=45)
    args = parser.parse_args()
    if not 5 <= args.seconds <= 55:
        raise ValueError('bounded_probe_duration')
    root = Path('/srv/ai-server/trading')
    member = json.loads((root/'research_lab/config/cpc_successor_coverage_membership_full_universe.json').read_text())
    symbols = sorted(member['demo_compatible_symbols'])
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(lambda group:probe(group,args.seconds), (symbols, symbols[:60])):
            print(json.dumps(result), flush=True)


if __name__ == '__main__':
    main()
