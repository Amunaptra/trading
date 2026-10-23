from __future__ import annotations
import json
from pathlib import Path

root = Path('/srv/ai-server/trading')
want = {'SIRENUSDT', 'SWARMSUSDT', 'BSBUSDT', 'BCHUSDT', 'XRPUSDT', 'ETHUSDT'}
paths = [
    root/'signal_layer/data/decisions.jsonl',
    root/'signal_layer/runtime/latest_signals.json',
    root/'signal_layer/runtime/signals.json',
]
for path in paths:
    print('###', path)
    if not path.exists():
        print('missing')
        continue
    matches = []
    if path.suffix == '.jsonl':
        lines = path.read_text(encoding='utf-8-sig', errors='replace').splitlines()[-20000:]
        for i, line in enumerate(lines):
            try:
                row = json.loads(line)
            except Exception:
                continue
            sym = str(row.get('symbol') or row.get('coin') or '').upper()
            if sym in want:
                matches.append(row)
    else:
        d = json.loads(path.read_text(encoding='utf-8-sig'))
        rows = d.get('signals') or d.get('plans') or d.get('rows') or ([] if not isinstance(d, list) else d)
        for row in rows:
            if isinstance(row, dict) and str(row.get('symbol') or row.get('coin') or '').upper() in want:
                matches.append(row)
    print('matches', len(matches))
    for r in matches[-20:]:
        print(json.dumps({
            'symbol': r.get('symbol') or r.get('coin'),
            'engine': r.get('engine'),
            'tf': r.get('timeframe') or r.get('tf'),
            'side': r.get('side'),
            'state': r.get('state'),
            'created_at': r.get('created_at') or r.get('generated_at') or r.get('updated_at'),
            'source_candle_open': r.get('source_candle_open_at') or r.get('candle_open_at'),
            'decision_cycle_started_at': r.get('decision_cycle_started_at'),
            'shadow_only': r.get('shadow_only'),
            'tradeable': r.get('tradeable'),
            'reason': r.get('reason'),
        }, ensure_ascii=False))
