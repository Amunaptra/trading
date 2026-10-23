"""Cold, delta-only heartbeat review. Never imports an exchange client."""
import hashlib
import json
from pathlib import Path
from datetime import datetime, timezone
from tools.analyze_successor_post_clock_epoch_20261017 import analyze

BASE = Path('data_lake/research/successor_post_clock_delta_20261018_v1')


def main():
    old = json.loads((BASE / 'followup_20261018_v3.json').read_text())
    raw = (BASE / 'heartbeat_20261018T0245_v1.json').read_bytes()
    current = json.loads(raw)
    done = {r['candidate'] for r in old['owners'] if r['state'] == 'CLOSED'}
    rows = [r for r in current['owners'] if r['state'] == 'CLOSED' and r['candidate'] not in done]
    result = analyze(dict(current, owners=rows), expected_count=len(rows))
    result['capture_sha256'] = hashlib.sha256(raw).hexdigest()
    result['previous_boundary'] = 'followup_20261018_v3.json'
    result['captured_at'] = current['captured_at']
    result['open_and_unknown_retained_in_capture'] = True
    result['original_sources_pending'] = True
    with (BASE / 'heartbeat_20261018T0245_analysis_v1.json').open('x') as f:
        json.dump(result, f, indent=2, sort_keys=True)
    for day in sorted({datetime.fromtimestamp(r['owner']['signal_plan']['close_time']/1000, timezone.utc).date().isoformat() for r in rows}):
        selected = [r for r in rows if datetime.fromtimestamp(r['owner']['signal_plan']['close_time']/1000, timezone.utc).date().isoformat() == day]
        with (BASE / ('heartbeat_delta_' + day + '.json')).open('x') as f:
            json.dump(dict(current, owners=selected), f, sort_keys=True, indent=2)
    print(json.dumps({'new_closed': len(rows), 'summary': result['all_post_repair_account_cash']}))


if __name__ == '__main__':
    main()
