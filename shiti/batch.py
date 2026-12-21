"""Recognize one explicitly reviewed set of page crops in reading order."""
import re

import engine as eng


def _checked_pages(params):
    group = params.get('group') if isinstance(params, dict) else None
    if not isinstance(group, str) or not re.fullmatch('[0-9a-f]{20}', group):
        raise ValueError('请选择要识别的整份试卷。')
    supplied = params.get('pages')
    if not isinstance(supplied, list) or not supplied:
        raise ValueError('请核对整卷的每一页正文后再识别。')
    approved = {}
    for item in supplied:
        ident = item.get('id') if isinstance(item, dict) else None
        if not isinstance(ident, str) or not re.fullmatch('[0-9a-f]{20}', ident) or ident in approved:
            raise ValueError('试卷页编号重复或无效，请重新核对。')
        approved[ident] = item

    pages = [p for p in eng.catalog(group) if p['stage'] != 'new']
    if len(pages) != len(approved) or {p['id'] for p in pages} != set(approved):
        raise ValueError('试卷页数或所属试卷已变化，请重新核对整卷。')
    if (any(type(p.get('part')) is not int or p['part'] < 1 for p in pages)
            or len({p['part'] for p in pages}) != len(pages)):
        raise ValueError('试卷页码无效或有重复，请先检查页码。')
    pages.sort(key=lambda p: p['part'])

    # Check the entire approved set before the first paid request. identify()
    # rechecks the individual crop again when its turn arrives.
    for page in pages:
        part = page['part']
        if page['stage'] not in ('prepared', 'ready'):
            raise ValueError(f'第 {part} 页尚未完成正文裁切，请先检查扫描件。')
        item = approved[page['id']]
        sha = item.get('sha')
        if not isinstance(sha, str) or not re.fullmatch('[0-9a-f]{64}', sha) or page.get('body') != sha:
            raise ValueError(f'第 {part} 页正文已变化，请重新核对。')
        try:
            root = eng.get_root(page['id'])
            body, ocr = root/'body.png', root/'body-ocr.json'
            if (root.is_symlink() or body.is_symlink() or eng.read(root/'page.json') != page
                    or eng.analyze.digest(body) != sha or eng.read(ocr).get('sha256') != sha):
                raise ValueError
        except (OSError, ValueError, AttributeError):
            raise ValueError(f'第 {part} 页正文或本地 OCR 已变化，请重新检查本页。') from None
        if page['stage'] == 'prepared':
            eng.check_original(root,page,item.get('originalVersion'),item.get('originalSha'))
            eng.check_retry(root,page,item.get('retry'),item.get('recoverAI'))
    return pages, approved


def _failure(exc):
    # Never relay unknown exception text (including remote responses) to the UI.
    message = str(exc)
    if '已取消' in message:
        return '已取消识别。'
    if '余额不足' in message:
        return 'DeepSeek 余额不足，请检查账户余额。'
    if 'API Key' in message or '拒绝访问' in message:
        return '请在「系统设置」检查 DeepSeek API Key 和权限。'
    if '连接失败' in message or '超时' in message:
        return '连接 DeepSeek 失败或超时，请检查网络。'
    if '正文' in message or 'OCR' in message:
        return '正文已变化，请重新检查本页。'
    if isinstance(exc, OSError):
        return '无法读写本机试卷，请检查可用空间和文件权限。'
    if isinstance(exc, ValueError):
        return '识别结果未通过检查，请核对本页方向、清晰度和题目范围。'
    return '识别未完成，请检查本页和识别记录后再试。'


def identify_group(params, progress, key_channel=None):
    pages, approved = _checked_pages(params)
    total = len(pages)
    completed = sum(p['stage'] == 'ready' for p in pages)
    key = None

    def notify(message):
        progress(dict(stage=getattr(message,'stage','recognize'), message=message, part=page['part'],
                      total=total, completed=completed))

    def get_key():
        nonlocal key
        if key is None:
            key = eng.recognition_key(notify, key_channel)
        return key

    try:
        for page in pages:
            if page['stage'] == 'ready':
                continue
            notify('正在核对本页正文')
            try:
                item = approved[page['id']]
                eng.identify(page['id'], page['body'], notify, key_provider=get_key,retry=item.get('retry'),
                             local_only=item.get('recoverAI',False),
                             original_version=item.get('originalVersion'), original_sha=item.get('originalSha'))
            except Exception as exc:
                detail = _failure(exc)
                raise RuntimeError(f'第 {page["part"]} 页处理已停止。{detail}'
                                   f'已完成 {completed}/{total} 页，下次将跳过已完成页。') from None
            completed += 1
            notify('本页识别结果已保存')
        notify('整卷识别已完成')
        return dict(id=pages[0]['id'], completed=completed, total=total)
    finally:
        key = None
