"""Explainable record checks. These are documentation checks, not equipment diagnoses."""
from datetime import datetime, timezone
import re

STATUSES = ('Open', 'In progress', 'Blocked', 'Ready for review', 'Closed')
FIELDS = ('id', 'title', 'site', 'asset', 'status', 'priority', 'owner', 'due_at', 'evidence', 'note')
DEMO_CLOCK = '2026-12-09T15:00:00+00:00'


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError as exc:
        raise ValueError('Use an ISO timestamp with a timezone, such as 2026-12-09T15:00:00+00:00.') from exc
    if parsed.tzinfo is None:
        raise ValueError('Timestamps must include a timezone.')
    return parsed.astimezone(timezone.utc)


def validate(row, enforce_close=True):
    for name in FIELDS:
        value = row.get(name, '')
        if name == 'priority':
            if type(value) not in (str, int):
                raise ValueError('Priority must be a number or CSV integer.')
        elif not isinstance(value, str):
            raise ValueError(f'{name} must be text.')
    item = {name: str(row.get(name, '')).strip() for name in FIELDS}
    if not re.fullmatch(r'WO-[A-Z0-9-]{1,20}', item['id']):
        raise ValueError('Record ID must start WO- and contain uppercase letters, numbers or hyphens.')
    for name in ('title', 'site', 'asset'):
        if not item[name] or len(item[name]) > 180:
            raise ValueError(f'{name} is required and must be at most 180 characters.')
    for name in ('owner', 'evidence', 'note'):
        if len(item[name]) > (1200 if name == 'note' else 400):
            raise ValueError(f'{name} is too long.')
    if item['status'] not in STATUSES:
        raise ValueError('Choose a supported record status.')
    try:
        item['priority'] = int(item['priority'])
    except ValueError as exc:
        raise ValueError('Priority must be 1, 2 or 3.') from exc
    if item['priority'] not in (1, 2, 3):
        raise ValueError('Priority must be 1, 2 or 3.')
    item['due_at'] = timestamp(item['due_at']).isoformat()
    if enforce_close and item['status'] == 'Closed' and (not item['owner'] or not item['evidence']):
        raise ValueError('Closing a record requires an owner and an evidence reference.')
    return item


def flags(item, as_of):
    result = []
    def add(code, title, detail):
        result.append({'code': code, 'title': title, 'detail': detail})
    closed = item['status'] == 'Closed'
    if not item['owner']:
        add('owner', 'Missing owner', 'Assign a person or team responsible for the next action.')
    if closed and not item['evidence']:
        add('evidence', 'Closure lacks evidence', 'A closed label does not establish that a supporting record exists.')
    if not closed and timestamp(item['due_at']) < as_of:
        add('overdue', 'Past due', 'The recorded due time is earlier than the analysis clock.')
    age = (as_of - timestamp(item['updated_at'])).total_seconds() / 3600
    if age < 0:
        add('future', 'Future update time', 'The update is later than the analysis clock. Check dates or advance the clock.')
    elif not closed and age > 48:
        add('stale', 'No recent update', f'Last update was {age:.0f} hours before this handover.')
    if item['status'] == 'Blocked' and not item['note'].strip():
        add('blocked_reason', 'Blocked without a reason', 'Record the dependency or missing information.')
    return result
