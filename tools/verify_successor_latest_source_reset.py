"""Require whole-result equality and clock tests, retain input/version hashes."""
import argparse
import hashlib
import json
from pathlib import Path
import unittest
from tools.analyze_successor_latest_source_reset import FILES


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--folder', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    names = ['successor_latest_source_reset_20261013_local_v2.json',
             'successor_latest_source_reset_20261013_v2.json']
    results = [json.loads((args.folder / name).read_bytes()) for name in names]
    if results[0] != results[1]:
        raise ValueError('full_platform_disagreement')
    result = results[0]
    for key, name in FILES.items():
        if sha(args.folder / name) != result['input_hashes'][key]:
            raise ValueError('input_hash_drift')
    tests = unittest.defaultTestLoader.loadTestsFromName('tools.test_successor_latest_source_reset')
    run = unittest.TextTestRunner().run(tests)
    if not run.wasSuccessful() or run.testsRun != 4:
        raise ValueError('clock_test_failure')
    proof = dict(all_parsed_platform_fields_exact=True,
                 byte_equal=(args.folder/names[0]).read_bytes() == (args.folder/names[1]).read_bytes(),
                 input_hashes=result['input_hashes'],
                 result_hashes={name:sha(args.folder/name) for name in names},
                 clock_tests=run.testsRun, actual_scope=len(result['actual_closures']),
                 economic_cure_demonstrated=False, live_financial_changes=0)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(proof, stream, sort_keys=True, indent=2)
    print('PROOF_OK_FULL_PARSED_EQUAL')


if __name__ == '__main__':
    main()
