"""COLD original-context lookup with visibility, hash and identity checks."""
import base64
import gzip
import hashlib
import io
import json


class OriginalContextIndex:
    def __init__(self,source):
        self.contexts={};self.refs={};self.cache={}
        for row in source['contexts']:
            event=row['event'];key=(event['symbol'],event['decision_time'])
            if key in self.contexts:raise ValueError('ambiguous_original_context_variants')
            self.contexts[key]=event
        for row in source['frozen_reference_rows']:
            r=row['reference'];self.refs.setdefault((r['symbol'],r['side']),[]).append(row)

    def references(self,symbol,context,at):
        return [r['reference'] for side in ('long','short') for r in self.refs.get((symbol,side),[])
            if r['reference']['decision_time']<=context and r['recorded_at_ms']<=at
            and r['reference']['as_of_ms']<=at]

    def barriers(self,symbol,side,context,at,native):
        event=self.contexts.get((symbol,context))
        if native.get('decision_time') is None:
            return [],'ORIGINAL_CONTEXT_NOT_READY'
        if event is None:return [],'ORIGINAL_CONTEXT_NOT_IN_CAPTURE'
        if event['recorded_at_ms']>at or event['receipt_cutoff_ms']>at:
            return [],'ORIGINAL_CONTEXT_NOT_YET_VISIBLE'
        structure=event['structures'][side]
        if (structure['symbol']!=symbol or structure['side']!=side
                or structure['decision_time']!=context or structure['regime']!=native.get('regime_context')):
            raise ValueError('original_context_pattern_identity_conflict')
        key=(symbol,context)
        if key not in self.cache:
            with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(event['barriers_gzip_base64'],validate=True))) as stream:
                raw=stream.read(2000001)
            if len(raw)>2000000 or hashlib.sha256(raw).hexdigest()!=event['barriers_sha256']:
                raise ValueError('original_barrier_archive_integrity')
            inventory=json.loads(raw)
            for direction in ('long','short'):
                if len(inventory[direction])!=event['barrier_counts'][direction]:
                    raise ValueError('original_inventory_count_conflict')
                for r in inventory[direction]:
                    if r['side']!=direction or r['confirmed_at_ms']>context:
                        raise ValueError('future_or_foreign_context_pivot')
            self.cache[key]=inventory
        return self.cache[key][side],'ORIGINAL_FULL_CONTEXT_INVENTORY_VISIBLE'
