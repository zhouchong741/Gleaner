"""Production inference. Only the approved PNG body is transmitted."""
from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile
import time
import unicodedata

from PIL import Image

import analyze
import cloud
import deepseek
import editor
import registration
import ai_tasks

SUBJECTS = ('数学', '语文', '英语')
STUDY = {'topic': cloud.s, 'answer': cloud.s, 'explain': cloud.s}
SCHEMA = cloud.obj(questions=cloud.array(cloud.obj(**cloud.question['properties'], **STUDY)))
PROMPT = cloud.PROMPT.replace(
    '不要解答或泄漏答案。', '题干、表格及公共说明中绝对不要包含作答内容或解析。'
) + """
题号 id 用唯一的字符串，只保留数字、大题的中文序号和半角短横线。独立题写 "5"，第 3 题（2）写 "3-2"。各大题重新编号时加上大题号前缀，例如第二大题第 1 小题写 "二-1"。不要把题型名称、括号、选项或分值放入 id。
在有足够信息时把公共材料和依赖它的阅读、完形填空等作为一题。英语保留原文及大小写，语文保留原字、拼音、标点。遇插画或缺失上下文请在 doubt 提示核对。
任务4：在每道题独立的 topic、answer、explain 三个字符串字段提供复习资料。topic 为具体知识点，中文 2 到 10 字，相同考点用相同名称；answer 为根据印刷题面独立求得的简短参考答案，多个空依序列出，explain 给小学生看的简明中文思路，不超过 60 字。无法确定、开放题、缺插图或上下文时答案与解析留空，绝不抄写学生作答。解答不能影响题面重建或教师红笔判定。只输出 JSON 对象，不要 Markdown。"""


def _comparison(line):
    """Check plain integer addition/subtraction comparisons after local OCR fixes."""
    expr = re.sub(r'\s+', '', unicodedata.normalize('NFKC', line)).replace('−', '-')
    sides = re.split('[○〇◯]', expr)
    if len(sides) != 2 or any(not re.fullmatch(r'[0-9]{1,8}(?:[+-][0-9]{1,8})*', s)
                              for s in sides):
        return None
    left, right = (sum(int(x) for x in re.findall(r'[+-]?[0-9]+', s)) for s in sides)
    sign = '＞' if left > right else '＜' if left < right else '＝'
    return sign, f'左边是 {left}，右边是 {right}，因此填“{sign}”。'


def _study(item, source, subject):
    topic = source.get('topic', '').strip()
    if not topic or len(topic) > 40 or re.search('[<>\r\n]', topic):
        topic = {'comparison': '比较大小', 'table': '读表填空'}.get(item['kind'], subject)
    answer = source.get('answer', '').strip()
    explain = source.get('explain', '').strip()
    checks = item['operatorChecks']
    if checks:
        # A correction can invalidate a solution based on the pre-correction operands.
        answer = explain = ''
        if subject == '数学' and item['kind'] != 'comparison':
            expr = unicodedata.normalize('NFKC', ''.join(item['lines'])).replace('−', '-')
            signs = set(re.findall(r'(?<=\d)\s*([+-])\s*(?=\d)', expr))
            if all(change['applied'] for change in checks) and len(signs) == 1:
                topic = ('口算' if '口算' in expr else '') + ('加法' if '+' in signs else '减法')
            else:
                topic = '运算符核对'
    if (subject == '数学' and item['kind'] == 'comparison'
            and all(change['applied'] for change in checks)):
        verified = _comparison(''.join(item['lines']))
        if verified:
            topic = '比较大小'
            answer, explain = verified
    return dict(topic=topic, answer=answer, explain=explain)


_NUMBER = re.compile(r'(?:[0-9]{1,8}|[一二三四五六七八九十]{1,8})(?:[-.][0-9]{1,4}){0,5}')
_TEMP = re.compile(r'0-0-[0-9]+')


def _number(value):
    """Keep valid IDs stable. Separate circled subparts *before* NFKC joins digits."""
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str) or not value.strip() or len(value) > 96:
        raise ValueError('AI 返回的题号缺失或异常，已保留本页扫描件。')
    if _NUMBER.fullmatch(value):
        return value
    value = re.sub(r'[①-⑳❶-❿]', lambda m: '(%d)' % unicodedata.numeric(m[0]), value)
    value = unicodedata.normalize('NFKC', value).strip()
    if re.search(r"""[<>&"'`\\\x00-\x08\x0a-\x1f]""", value):
        raise ValueError('AI 返回的题号含无效字符，已保留本页扫描件。')
    value = re.sub(r'第|大题|小题|题', '', value)
    value = re.sub(r'[ \t()\[\]【】.、:·_—–−‑‐﹣-]+', '-', value).strip('-')
    value = re.sub(r'(?<=[一二三四五六七八九十])(?=[0-9])', '-', value)
    return value if _NUMBER.fullmatch(value) else None


def _normalize_numbers(items):
    # A repeated number can be genuine when a new section restarts from 1.
    # Never use a guessed printed number for OCR anchoring, or merge question boxes.
    groups = {}
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise ValueError('识别响应结构异常')
        number = _number(item.get('id'))
        item['id'] = number if number and not _TEMP.fullmatch(number) else f'0-0-{i}'
        groups.setdefault(item['id'], []).append((i, item))
    return groups


def _validate(result, sha):
    run = result.get('run') if isinstance(result, dict) else None
    if not isinstance(run, dict) or run.get('provider') != 'deepseek' or run.get('sha256') != sha:
        raise ValueError('DeepSeek 识别结果与当前正文不匹配，请检查扫描件。')
    items = result.get('questions')
    if not isinstance(items, list) or not 0 < len(items) <= 250:
        raise ValueError('没有找到有效题目，请检查正文范围。')
    groups = _normalize_numbers(items)
    analyze.validate(result, cloud.SCHEMA)
    for ident, group in groups.items():
        if len(group) < 2:
            continue
        regions = set()
        for i, item in group:
            bounds = tuple(item[k] for k in ('left', 'top', 'right', 'bottom'))
            if bounds in regions:
                raise ValueError(f'AI 重复识别了同一区域，重复题号 {ident}。请核对题目范围。')
            regions.add(bounds)
            item['id'] = f'0-0-{i}'
    for item in result['questions']:
        ident = item['id']
        item.pop('numberPending', None)
        if _TEMP.fullmatch(ident):
            item['numberPending'] = True
            if not item['doubt'].startswith('题号待核对'):
                item['doubt'] = ('题号待核对。' + item['doubt'])[:2000]
        if item['right'] <= item['left'] or item['bottom'] <= item['top']:
            raise ValueError(f'第 {ident} 题坐标颠倒，请检查原图。')
        if not any(line.strip() for line in item['lines']):
            raise ValueError(f'第 {ident} 题没有完整题干，请检查原图。')
        for field in STUDY:
            if field in item:
                analyze.validate(item[field], cloud.s)


def _save(path, value):
    # Leave a usable response even if the app is interrupted while laying out a page.
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        file = Path(tmp) / path.name
        analyze.write_json(file, value)
        file.replace(path)


def recovery(root, sha, subject):
    """An unvalidated response is private. Never use one from a different crop."""
    path = root / 'deepseek' / 'response.json'
    if path.is_file() and not path.is_symlink():
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            if data['run']['subject'] == subject:
                _validate(data, sha)
                return path
        except (ValueError, KeyError, TypeError):
            pass
    return None


def run(root: Path, key: str, subject: str = '数学', cached: Path | None = None, *, destination: Path | None = None) -> Path:
    """Run once, or replay the exact input's saved response without making a request."""
    if subject not in SUBJECTS:
        raise ValueError('请选择数学、语文或英语。')
    root = Path(root)
    body = root / 'body.png'
    meta = json.loads((root / 'body-ocr.json').read_text(encoding='utf-8'))
    sha = analyze.digest(body)
    if meta.get('sha256') != sha:
        raise ValueError('正文已变化，请重新进行本地 OCR。')
    if cached is None:
        if not isinstance(key, str) or not key.strip():
            raise ValueError('请在本机输入 DeepSeek API Key。')
        usage = root / f'deepseek-usage-{time.time_ns()}.json'
        result = ai_tasks.submit(root,'recognize',ai_tasks.identity(sha,subject),
            lambda record: deepseek.predict(body, key=key, prompt=f'学科：小学{subject}。\n' + PROMPT,
                                             schema=SCHEMA, on_usage=record),usage)
    else:
        result = json.loads(Path(cached).read_text(encoding='utf-8'))
    if analyze.digest(body) != sha:
        raise ValueError('识别期间正文已变化，请重新选择正确页面。')
    out = root / 'deepseek'
    out.mkdir(exist_ok=True, mode=0o700)
    if cached is None and isinstance(result, dict) and isinstance(result.get('run'), dict):
        result['run']['subject'] = subject
        _save(out / 'response.json', result)
    _validate(result, sha)
    if cached is None:
        ai_tasks.mark(root,'recognize',ai_tasks.identity(sha,subject),'received',result['run'])
    if destination is not None:
        out = destination
        out.mkdir(mode=0o700)
    with Image.open(body) as original:
        page = original.convert('RGB')
    items, hits = analyze.decode(result, page, meta['rows'])
    raw = {q['id']: q for q in result['questions']}
    registration.adjust(items, hits, page, meta['rows'], raw)
    for item in items:
        # The editor and print template supply their own section numbers.
        instruction=item['instruction'].strip()
        item['instruction']=re.sub(r'^(?:[一二三四五六七八九十]+、|'+re.escape(item['id'].split('-')[0])+r'[.．、](?!\d))\s*', '', instruction)
        if (item['x'] < 0 or item['y'] < 0 or item['w'] <= 0 or item['h'] <= 0 or
                item['x'] + item['w'] > page.width or item['y'] + item['h'] > page.height):
            raise ValueError('本地复核后题框超出页边界，请检查扫描范围。')
        item.update(_study(item, raw[item['id']], subject))
    report = dict(run=result['run'], bounds=meta['bounds'], intersections=hits,
                  subject=subject,
                  questions=[{k:v for k,v in q.items() if k!='svg'} for q in items])
    _save(out / 'review.json', report)
    path = editor.build(page, items, out / 'AI实卷校对.html', deepseek.MODEL)
    _save(out / 'prediction.json', result)
    return path
