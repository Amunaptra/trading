"""Exact process ownership evidence; no signals, config writes or exchange calls."""
import json
import ast
import inspect
from pathlib import Path


def inventory():
    from tools.deploy_successor_quote_shards import ROOT,refresh
    expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
    rows=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:
            parts=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
            if 'execution_layer_v4.successor_demo_consumer_v2' not in parts:continue
            status=(proc/'status').read_text().splitlines()
            ownership=[s for s in status if s.startswith(('Uid:','PPid:','State:'))]
            rows.append(dict(pid=int(proc.name),exact=parts==expected,ownership=ownership,
                argv0=parts[0],argc=len(parts),root_matches=parts[-1]==str(ROOT)))
        except (OSError,UnicodeError):continue
    delimiters=[dict(length=len(v),character_codes=[ord(c) for c in v])
        for v in refresh.__code__.co_consts if isinstance(v,str) and v in ('\0','\\0')]
    parsed=ast.parse(inspect.getsource(refresh))
    source_delimiters=[dict(length=len(n.args[0].value),character_codes=[ord(c) for c in n.args[0].value])
        for n in ast.walk(parsed) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
        and n.func.attr in ('split','rstrip') and n.args and isinstance(n.args[0],ast.Constant)
        and isinstance(n.args[0].value,str)]
    return dict(expected=expected,matches=rows,exact_count=sum(r['exact'] for r in rows),
        refresh_process_delimiters=delimiters,refresh_source_delimiters=source_delimiters)


if __name__=='__main__':print(json.dumps(inventory()))
