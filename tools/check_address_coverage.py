"""Validate exact-process sampler CSV without assigning state to excluded bytes.

API-domain completeness is deliberately distinct from literal lower-2-GiB
coverage. Largest free span is an observation, never an allocation guarantee.
"""
import argparse
import csv
import json
import ntpath
from pathlib import Path

REQUESTED = 0x80000000


def summarize(path, expected_exe=None):
    with Path(path).open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    if not rows or len({row['pid'] for row in rows}) != 1:
        raise ValueError('Missing or ambiguous process samples')
    paths = {ntpath.normcase(ntpath.normpath(row['exe_path'])) for row in rows}
    if len(paths) != 1 or (expected_exe is not None and
                         paths != {ntpath.normcase(ntpath.normpath(expected_exe))}):
        raise ValueError('Exact executable path mismatch')
    live = [row for row in rows if row['exited'] == '0']
    valid, failures = [], []
    for index, row in enumerate(live):
        n = lambda key: int(row[key])
        try:
            limit = n('query_limit_exclusive')
            if not (0 < limit <= REQUESTED and n('domain_complete') == 1 and
                    n('query_error') == 0 and n('query_failure_address') == 0 and
                    n('domain_unobserved_bytes') == 0 and n('unknown_bytes') == 0):
                raise ValueError('Incomplete or erroneous in-domain query')
            if not (n('observed_bytes') == limit and
                    n('unobserved_bytes') == REQUESTED - limit and
                    n('excluded_tail_bytes') == REQUESTED - limit and
                    sum(n(k) for k in ('free_bytes', 'reserved_bytes', 'committed_bytes', 'unknown_bytes')) == limit and
                    all(0 <= n(k) <= limit for k in ('free_bytes', 'reserved_bytes', 'committed_bytes', 'largest_free_bytes')) and
                    n('largest_free_bytes') <= n('free_bytes') and
                    n('complete') == int(limit == REQUESTED)):
                raise ValueError('Inconsistent byte accounting or literal completeness')
            if limit != REQUESTED:
                if not (n('excluded_tail_confirmed') == 1 and
                        0 <= n('system_min_address') <= n('system_max_address') and
                        n('system_max_address') + 1 == limit and
                        n('page_size') > 0 and limit % n('page_size') == 0 and
                        n('max_probe_address') == n('system_max_address') and
                        n('max_probe_returned') == 28 and n('max_probe_error') == 0 and
                        n('boundary_probe_address') == limit and
                        n('boundary_probe_returned') == 0 and n('boundary_probe_error') == 87 and
                        n('tail_probe_returned') == 0 and n('tail_probe_error') == 87):
                    raise ValueError('Excluded tail lacks explicit OS-bound and query-probe evidence')
            valid.append(row)
        except (KeyError, ValueError) as exc:
            failures.append({'live_row': index, 'reason': str(exc)})
    minimum = lambda key: min((int(row[key]) for row in valid), default=None)
    maximum = lambda key: max((int(row[key]) for row in valid), default=None)
    return {
        'scope': 'Read-only exact-process API-domain observations. Excluded tail remains unobserved, never free. Non-atomic samples and largest free span do not guarantee allocation success. Timing runs omit the observer.',
        'rows': len(rows), 'live_rows': len(live), 'exit_rows': len(rows) - len(live),
        'pid': rows[0]['pid'], 'exe_path': rows[0]['exe_path'],
        'domain_complete_live_rows': len(valid),
        'literal_full_lower2g_complete_live_rows': sum(row['complete'] == '1' for row in live),
        'query_limits_exclusive': sorted({int(row['query_limit_exclusive']) for row in valid}),
        'excluded_tail_bytes': sorted({int(row['excluded_tail_bytes']) for row in valid}),
        'memory_gate_passed': bool(live) and len(valid) == len(live),
        'failures': failures,
        'min_largest_free_bytes': minimum('largest_free_bytes'),
        'min_free_bytes': minimum('free_bytes'),
        'max_committed_bytes': maximum('committed_bytes'),
        'max_working_set_bytes': maximum('working_set_bytes'),
        'max_reported_private_bytes': maximum('private_bytes'),
        'memory_counter_failures': sum(row['memory_ok'] != '1' for row in valid),
        'private_counter_note': 'Wine may report zero PrivateUsage; zero is not proof of zero private memory.',
        'max_scan_ms': max((int(row['scan_ms']) for row in live), default=None),
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--exe')
    args = parser.parse_args()
    report = summarize(args.csv, args.exe)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['memory_gate_passed'] else 1)
