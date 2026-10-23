"""Compact read-only acceptance view; no runtime mutation or exchange writes."""
import json
from pathlib import Path
from tools.verify_successor_full_universe import verify, account_evidence

def main():
    root=Path('/srv/ai-server/trading')
    evidence=verify(root)
    current=dict(accepted=evidence['accepted'],checks=evidence['checks'],
        monitored=evidence['monitored_count'],context_ready=evidence['context_ready_count'],
        pending_history=len(evidence.get('pending_history_repairs') or {}),
        source_health=evidence['source_health_state'],close_processing=evidence['close_processing'],
        account=account_evidence(root))
    print(json.dumps(current))

if __name__=='__main__':main()
