"""Bounded cold-path income pagination; injectable GET, no credentials or writes.

Keep start/end fixed across pages. A full final page, failed read, repeated page
or elapsed budget is never evidence of complete income history.
"""
import time


def query_income(get, *, start_ms, end_ms, max_pages=4, budget_seconds=12,
                 clock=time.monotonic):
    if (type(start_ms) is not int or type(end_ms) is not int
            or not 0 < start_ms <= end_ms):
        raise ValueError('valid_income_window_required')
    if type(max_pages) is not int or not 1 <= max_pages <= 16:
        raise ValueError('bounded_page_count_required')
    if (type(budget_seconds) not in (int, float)
            or not 0 < budget_seconds <= 15):
        raise ValueError('bounded_income_budget_required')
    deadline = clock() + budget_seconds
    rows = []; seen = set()
    for page in range(1, max_pages + 1):
        if clock() >= deadline:
            raise ValueError('income_page_budget_exhausted')
        response = get('/fapi/v1/income', dict(incomeType='FUNDING_FEE',
            startTime=start_ms, endTime=end_ms, limit=1000, page=page))
        if clock() >= deadline:
            raise ValueError('income_page_budget_exhausted')
        if (not isinstance(response, dict) or response.get('ok') is not True
                or not isinstance(response.get('data'), list)):
            raise ValueError('authenticated_income_page_unavailable')
        data = response['data']
        if len(data) > 1000:
            raise ValueError('income_page_exceeds_limit')
        for row in data:
            if not isinstance(row, dict):
                raise ValueError('income_row_required')
            identity = row.get('tranId'); stamp = row.get('time')
            if (type(identity) is not int or identity <= 0
                    or type(stamp) is not int or not start_ms <= stamp <= end_ms
                    or row.get('incomeType') != 'FUNDING_FEE'
                    or row.get('asset') != 'USDT'):
                raise ValueError('income_page_identity_invalid')
            if identity in seen:
                # Shifting/repeated pages can omit events despite a short tail.
                raise ValueError('income_pages_overlap')
            seen.add(identity)
        rows.extend(data)
        if len(data) < 1000:
            return rows, dict(query_complete=True, pages_read=page,
                rows_read=len(rows), request_weight_upper_bound=30*page,
                exchange_writes=0)
    raise ValueError('income_page_cap_incomplete')
