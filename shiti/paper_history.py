"""The archive owns deletion markers. A normal editor save sees only active records."""
import re
from datetime import datetime


_TEXT = ('title', 'subject', 'date', 'deletedAt')
_RECORDS = (('pages', None), ('notes', '/'), ('corrections', ':'))


def hidden_ids(snapshot):
    groups = snapshot.get('deleted', {})
    if not isinstance(groups, dict):
        raise ValueError('已删除试卷记录格式不正确。')
    hidden = set()
    for group, entry in groups.items():
        ids = entry.get('ids') if isinstance(entry, dict) else None
        if (not isinstance(ids, list) or group not in ids
                or any(not isinstance(i, str) or not re.fullmatch('[0-9a-f]{20}', i) for i in ids)
                or len(set(ids)) != len(ids) or not hidden.isdisjoint(ids)
                or not all(isinstance(entry.get(k), str) for k in _TEXT)
                or type(entry.get('count')) is not int or not 0 < entry['count'] <= len(ids)
                or type(entry.get('wrong')) is not int or entry['wrong'] < 0):
            raise ValueError('已删除试卷的记录不完整或有重复。')
        try:
            if datetime.fromisoformat(entry['deletedAt']).tzinfo is None:
                raise ValueError
        except ValueError:
            raise ValueError('试卷删除时间格式不正确。') from None
        hidden.update(ids)
    return frozenset(hidden)


def summaries(snapshot):
    items = [dict(group=group, **{k: entry[k] for k in (*_TEXT, 'count', 'wrong')})
             for group, entry in snapshot.get('deleted', {}).items()]
    return sorted(items, key=lambda row: datetime.fromisoformat(row['deletedAt']), reverse=True)


def _belongs(key, separator, hidden):
    return (key.partition(separator)[0] if separator else key) in hidden


def visible_data(snapshot):
    hidden = hidden_ids(snapshot)
    data = snapshot['data'].copy()
    if hidden:
        for field, sep in _RECORDS:
            if field in data:
                data[field] = {k: v for k, v in data[field].items() if not _belongs(k, sep, hidden)}
    return data


def merge_save(snapshot, data):
    """Retain hidden records in their original fields, even after a save with no visible exams."""
    hidden = hidden_ids(snapshot)
    if not hidden:
        return data
    result = data.copy()
    for field, sep in _RECORDS:
        if any(_belongs(k, sep, hidden) for k in data[field]):
            raise ValueError('试卷已删除，请先在「历史已删除」中恢复。')
        kept = {k: v for k, v in snapshot['data'].get(field, {}).items() if _belongs(k, sep, hidden)}
        result[field] = {**data[field], **kept}
    return result
