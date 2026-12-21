"""Loopback-only application server. Never logs requests, file names, or keys."""
from __future__ import annotations
import contextlib
import platform_io as host
import hmac
import http.client
import json
import os
import secrets
import re
import stat
import sys
import subprocess
import threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit,parse_qs
import time

os.umask(0o077)
PARENT_PID=os.getppid()
START_FAILED='本机拾题服务未能启动，请检查应用及资料目录权限后重试。'
try:
    import engine as eng
    import archive_guard
    import scan_recovery
    import backup
    import cloud_account
    import cloud_vault
    import page_tx
    import paper_history
    import trash
    import batch
    import teacher_batch
    import pairing
    from engine import HERE, HOME, BASE, read, write
except Exception:
    if __name__=='__main__':
        sys.exit(START_FAILED)
    raise

STATE = HOME/'archive.json'
SESSION = HOME/'session.json'
MUTEX=threading.RLock()
ORIGINAL_PREVIEWS=threading.BoundedSemaphore(2)
SCANNER_QUERY=threading.Lock()
TOKEN=secrets.token_urlsafe(32)
jobs={}
current=None
key_channel=None

def webapp():
    demo=BASE/'demo'
    def content(file):return file.read_text(encoding='utf-8')
    styles='\n'.join(content(f) for f in [demo/'design.css',demo/'scrollbars.css',demo/'print.css',HERE/'live.css',HERE/'exam.css',HERE/'sources.css',HERE/'practice.css',HERE/'mix.css',HERE/'quiz-view.css',HERE/'quiz-list.css',HERE/'more.css'])
    desktop=[f for f in (HERE/'print-native.js',HERE/'desktop.js') if f.is_file()]
    scripts='\n;\n'.join(content(f) for f in [demo/'scrollbars.js',demo/'print.js',demo/'picker.js',*desktop,HERE/'study.js',HERE/'app.js',HERE/'exam.js',HERE/'sources.js',HERE/'original-print.js',HERE/'source-review.js',HERE/'practice.js',HERE/'ai-print.js',HERE/'typeset.js',HERE/'mix.js',HERE/'quiz-review.js',HERE/'print-check.js',HERE/'quiz-list.js',HERE/'quiz-view.js',HERE/'more.js',HERE/'backup.js',HERE/'recovery.js',HERE/'live.js'])
    return content(HERE/'shell.html').replace('@STYLE@',styles).replace('@ART@',content(demo/'hero.svg')).replace('@CODE@',scripts)

def archive():
    return archive_guard.load(STATE)

def save(payload,backups=None):
    with MUTEX:
        old=archive()
        operation=payload.get('operationId')
        if operation is not None and (not isinstance(operation,str) or not re.fullmatch('[0-9a-f]{32}',operation)):
            raise ValueError('保存请求标识无效。')
        base=payload.get('rev')
        if operation and operation==old.get('lastSave'):
            # The receipt and the content share one atomic replacement. Compare
            # the exact visible payload, including types (False is not 0).
            if (type(base) is int and base+1==old['rev'] and
                    json.dumps(payload.get('data'),sort_keys=True)==json.dumps(paper_history.visible_data(old),sort_keys=True)):
                return dict(rev=old['rev'])
            raise Conflict('保存请求与已有记录不一致，已保留原记录。')
        if type(base) is not int or old['rev']!=base:
            raise Conflict('其他窗口已更新错题本，请刷新后继续。本次更改未覆盖磁盘记录。')
        data=payload['data']
        if not isinstance(data,dict) or not all(isinstance(data.get(k),dict) for k in ['pages','notes','corrections']):
            raise ValueError('错题本格式不正确。')
        rev=old['rev']+1
        merged=paper_history.merge_save(old,data)
        archive_guard.check(dict(old,data=merged))
        if (not any(archive_guard.issues(old['data'])) and not archive_guard.receipt_matches(old)):
            raise Conflict('磁盘中的错题或核对记录有变化，请先留存本地编辑并核对索引历史。')
        with page_tx.LOCK:
            eng.validate_edits(old['data'],merged)
        archive_guard.validate_removals(old['data'],merged,payload.get('edits',[]))
        updated=dict(old,rev=rev,data=merged)
        # Only attest a complete, validated index. Never bless damaged, isolated
        # pages simply because the user edited another paper.
        if not any(archive_guard.issues(merged)):
            updated['selectionDigest']=archive_guard.content_digest(archive_guard.selection_keys(merged))
        updated.pop('lastSave',None)
        if operation:updated['lastSave']=operation
        write(STATE,updated)
        archive_guard.remember(STATE)
        if backups:backups.changed()
        return dict(rev=rev)


def preserve_edits(payload):
    """An explicit conflict export, separate from the primary and its rotation."""
    if payload.get('rev')==archive()['rev']:
        raise ValueError('资料版本未改变，请重新保存。')
    copy=archive_guard.check(dict(rev=payload.get('rev'),data=payload.get('data')))
    folder=STATE.parent/'未同步编辑'
    folder.mkdir(mode=0o700,exist_ok=True)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError('请检查未同步编辑目录。')
    target=folder/(time.strftime('%Y%m%d-%H%M%S-')+secrets.token_hex(8)+'.json')
    write(target,copy)
    page_tx.sync(folder)
    return dict(path=str(target))

class Conflict(Exception):pass

class StoreLease:
    """Keep the service lock attached to the directory that receives scans."""
    def __init__(self,lock,info):
        self.lock=lock
        self.info=info

    def owns_path(self):
        try:
            return os.path.samefile(self.lock.fileno(),HOME/'service.lock')
        except FileNotFoundError:
            return False

    def check(self):
        # A lock on a moved folder no longer protects the current path.
        # Only repair an empty data root. Never adopt another library in place.
        if not self.owns_path():
            if eng.REQUIRE_HOME:
                raise Conflict('所选资料库已移动，请重新打开拾题并选择原目录。')
            if STATE.exists() or any(eng.LIB.glob('*/page.json')):
                raise Conflict('拾题资料目录已更换，请退出后重新打开，以载入当前资料。')
            eng.ensure_storage()
            path=HOME/'service.lock'
            fd=host.open_regular(path,os.O_CREAT|os.O_WRONLY)
            new=os.fdopen(fd,'a')
            try:
                host.exclusive(new)
                if not os.path.samefile(new.fileno(),path) or STATE.exists() or any(eng.LIB.glob('*/page.json')):
                    raise Conflict('资料目录已变化，请退出后重新打开拾题。')
                write(SESSION,self.info)
            except BlockingIOError:
                new.close()
                raise Conflict('另一个拾题窗口正在使用资料目录，请从该窗口继续。') from None
            except Exception:
                new.close()
                raise
            self.lock.close()
            self.lock=new
        else:
            if eng.REQUIRE_HOME:eng.ensure_storage()
            if not SESSION.is_file():write(SESSION,self.info)

    def close(self):
        try:
            if self.owns_path() and SESSION.exists() and read(SESSION)==self.info:
                SESSION.unlink(missing_ok=True)
        finally:
            self.lock.close()

def friendly(e):
    if isinstance(e,subprocess.TimeoutExpired):return '本机任务超时，请确认扫描仪和 OCR 状态。'
    if isinstance(e,PermissionError):return '无法访问本机文件，请检查「拾题」资料目录的读写权限。'
    if isinstance(e,FileNotFoundError):
        if not eng.LIB.is_dir():return '本机试卷目录已移走，请检查资料位置后重试扫描。'
        return '未找到所需的试卷文件，请在「试卷管理」检查原件是否还在。'
    if isinstance(e,(RuntimeError,ValueError,Conflict)):return str(e)[:250] or '参数无效。'
    if isinstance(e,OSError):return '本机读写失败，请检查可用空间及权限。'
    return '无法完成本机处理，请检查文件。错误类型为 '+type(e).__name__

def perform(kind,params,raw,progress):
    if kind=='recoverScan':
        progress('正在核对原件并恢复扫描页')
        return scan_recovery.process(params)
    if kind in ('scan','import'):
        return eng.scan(params,raw if kind=='import' else None,progress)
    if kind=='recognizeGroup':
        return batch.identify_group(params,progress,key_channel=key_channel)
    if kind=='linkPDF':
        return teacher_batch.attach(params,raw,progress)
    if kind=='matchPDF':
        import source_ai
        return source_ai.run(params,archive(),progress,key_channel)
    ident=params['id']
    root=eng.get_root(ident)
    if kind=='repairPage':
        progress('正在使用本机识别记录重建校对页')
        return eng.repair_page(ident,archive()['data'])
    if kind=='crop':
        progress('本地 OCR 正在重新识别正文' if host.WINDOWS else 'Apple Vision 正在重新识别正文')
        return eng.prepare(root,params.get('rect'),params.get('angle',0))
    if kind=='recognize':
        return eng.identify(ident,params['sha'],progress,key_channel=key_channel,retry=params.get('retry'),
                            local_only=params.get('recoverAI',False),
                            original_version=params.get('originalVersion'),original_sha=params.get('originalSha'))
    if kind=='pdf':
        if not raw and not params.get('version'):
            raise ValueError('原版试卷已变化，请重新打开。')
        progress('正在本机读取原版试卷、匹配印刷行和表格位置')
        return eng.attach_pdf(ident,params.get('number',1),params.get('half','full'),params.get('rect'),raw,
                              params.get('rotation',0),version=params.get('version'))
    if kind=='detach':return eng.detach_pdf(ident)
    if kind=='rename':return eng.rename(ident,params['title'])
    raise ValueError('不支持的任务')

def start_job(kind,params,raw,backups=None):
    global current
    with MUTEX:
        if current and current['status']=='busy':raise Conflict('已有任务正在进行，请等待完成。')
        hidden=eng.hidden_pages()
        if any(params.get(field) in hidden for field in ('id','group')):
            raise ValueError('试卷已删除，请先在「历史已删除」中恢复。')
        if kind=='scan' and SCANNER_QUERY.locked():raise Conflict('正在检测扫描仪，请稍后再开始扫描。')
        jid=secrets.token_hex(12)
        job=dict(job=jid,kind=kind,status='busy',message='准备本机任务',started=int(time.time()*1000))
        if kind in ('scan','import'):
            job['part']=eng.next_part(params.get('group'))
        if kind=='recognizeGroup':
            job['group']=params.get('group')
        current=jobs[jid]=job
        if len(jobs)>30:jobs.pop(next(iter(jobs)))
    def report(update):
        if isinstance(update,dict):
            job.update({k:update[k] for k in ('stage','part','total','completed','message') if k in update})
        else:
            job.update(message=str(update),stage=getattr(update,'stage',None),percent=getattr(update,'percent',None))
    def work():
        try:
            result=perform(kind,params,raw,report)
            finished=dict(result=result,status='done')
        except Exception as exc:
            finished=dict(status='error',message=friendly(exc))
        with MUTEX:
            # A partially completed multi-page job can leave valid pages too.
            if backups:backups.changed()
            job.update(finished)
    threading.Thread(target=work,daemon=True).start()
    return dict(job=jid)

ACCOUNT_OPS = {'cloudLogin', 'cloudLogout', 'cloudChange', 'cloudReset', 'cloudDevices', 'cloudRevoke'}


def backup_status(server, status=None):
    if status is None:
        status = server.backups.status() if getattr(server, 'backups', None) else backup.unavailable()
    if getattr(server, 'accounts', False):
        user = (server.cloud_session or {}).get('username', '')
        status['account'] = dict(available=True, username=user, legacy=not user and status['configured'],
                                 destinationId=server.destination_id)
        if server.account_error:
            status['error'] = server.account_error
    return status


def open_backups(server):
    server.accounts = os.environ.get('SHITI_ACCOUNT') == '1'
    server.account_busy = False
    server.account_error = ''
    server.destination_id = secrets.token_hex(16)
    server.cloud_session = None
    if server.accounts:
        cloud_vault.set_channel(key_channel)
        try:
            session = cloud_vault.read_session()
            if session is not None:
                server.cloud_session = cloud_account.check_session(session)
        except RuntimeError as exc:
            # A locked Keychain must never silently switch the upload destination.
            server.account_error = str(exc)
            return
    server.backups = backup.Backups(HOME, MUTEX, strict=eng.REQUIRE_HOME, session=server.cloud_session)


def account_action(server, op, params):
    with MUTEX:
        if not getattr(server, 'accounts', False) or not isinstance(params, dict):
            raise ValueError('请在正式版中管理云端账号。')
        server.lease.check()
        if getattr(server, 'stopping', False) or server.account_busy or (current and current['status']=='busy'):
            raise Conflict('请等待当前任务结束后再操作账号。')
        if server.backups and server.backups.status()['phase'] != 'idle':
            raise Conflict('请等待备份或恢复结束后再操作账号。')
        previous = server.cloud_session
        if not previous and op not in ('cloudLogin', 'cloudReset'):
            raise ValueError('请先登录云端。')
        user = params.get('username')
        if previous and op in ('cloudLogin', 'cloudReset') and user != previous['username']:
            raise ValueError('请先退出当前账号。')
        server.account_busy = True
    session = None
    try:
        if op == 'cloudDevices':
            return cloud_account.devices(previous)
        if op == 'cloudRevoke':
            if not params.get('id'):
                raise ValueError('请选择登录设备。')
            return cloud_account.devices(previous, params['id'])
        if op == 'cloudLogin':
            session = cloud_account.login(user, params.get('password'))
        elif op == 'cloudChange':
            cloud_account.change(previous, params.get('password'), params.get('newPassword'))
        elif op == 'cloudReset':
            cloud_account.reset(user, params.get('recovery'), params.get('newPassword'))
        elif op == 'cloudLogout':
            cloud_account.logout(previous)
        with MUTEX:
            server.lease.check()
            target = backup.Backups(HOME, MUTEX, strict=eng.REQUIRE_HOME, session=session)
            if session and not target.ready:
                raise RuntimeError('请检查安装包中的云端备份工具。')
            if target.enabled:
                target.action('backupToggle', {'enabled': False})
            if session:
                cloud_vault.save_session(session)
            else:
                cloud_vault.clear_session()
            server.cloud_session, server.backups = session, target
            server.destination_id = secrets.token_hex(16)
            server.account_error = ''
        if session and previous:
            with contextlib.suppress(RuntimeError):
                cloud_account.logout(previous)
        with MUTEX:
            return backup_status(server)
    finally:
        if session and server.cloud_session is not session:
            with contextlib.suppress(RuntimeError):
                cloud_account.logout(session)
        with MUTEX:
            server.account_busy = False


def begin_shutdown(server):
    # Serialize the last write and the change to "stopping" with job admission.
    with MUTEX:
        if getattr(server,'stopping',False):return
        if current and current['status']=='busy':
            raise Conflict('任务进行中，请稍后再退出。')
        if getattr(server,'account_busy',False):
            raise Conflict('正在处理云端账号，请稍后再退出。')
        backups=getattr(server,'backups',None)
        if backups and backups.phase=='restore':
            raise Conflict('正在恢复资料，请稍后再退出。')
        server.stopping=True

def backup_timer(server):
    while not server.stop_backups.wait(2):
        with MUTEX:
            if getattr(server,'stopping',False):return
            if current and current['status']=='busy':continue
            if server.account_busy or not server.backups:continue
            try:
                if not server.lease.owns_path():continue
                server.backups.tick()
            except Exception:
                server.backups.error='自动备份暂时不可用，请检查资料位置与磁盘权限。'

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def send(self,body=b'',mime='application/json; charset=utf-8',status=200):
        if host.WINDOWS and isinstance(body,dict) and isinstance(body.get('error'),str):
            body=dict(body,error=body['error'].replace('「图像捕捉」','Windows 扫描应用').replace('这台 Mac','本机').replace('钥匙串','凭据存储'))
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.send_header('Content-Security-Policy',"default-src 'none'; img-src 'self' data: blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-src 'self' about: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)
    def library_snapshot(self,known):
        if not isinstance(known,dict):raise ValueError('试卷目录版本无效。')
        with MUTEX, page_tx.LOCK:
            if hasattr(self.server,'lease'):self.server.lease.check()
            if getattr(self.server,'recovery',False):
                return dict(recovery=True)
            trash.recover(STATE)
            state=archive()
            data=state['data']
            invalid={re.split('[:/]',key,1)[0] for _,key in eng.page_health.invalid_records(data)}
            unfinished=[]
            pages,issues=eng.library_pages(data.get('pages',{}),known,invalid=invalid,unfinished=unfinished,
                                          corrections=archive_guard.corrections_by_page(data))
            return dict(rev=state['rev'],data=paper_history.visible_data(state),
                        deleted=paper_history.summaries(state),library=pages,issues=issues,unfinished=unfinished,
                        job=current if current and current['status']=='busy' else None)

    def handle_call(self):
        host='127.0.0.1:'+str(self.server.server_port)
        if self.headers.get('Host')!=host or self.headers.get('Origin') not in (None,'http://'+host):
            return self.send({},status=403)
        url=urlsplit(self.path)
        parts=url.path.strip('/').split('/')
        if self.command=='GET' and url.path=='/':
            return self.send(webapp().encode(),'text/html; charset=utf-8')
        if url.path=='/favicon.ico':return self.send(status=204)
        if len(parts)<2 or not hmac.compare_digest(parts[0].encode(),TOKEN.encode()):
            return self.send({'error':'访问凭证已失效，请双击「拾题」重新打开。'},status=403)
        op=parts[1]
        if getattr(self.server,'recovery',False) and op not in ('ping','library','localHistory','restoreIndex','quit'):
            raise Conflict('当前资料索引异常，已暂停写入和自动备份。')
        if self.command=='GET':
            if op=='localHistory':
                with MUTEX:
                    return self.send([item for item,_ in archive_guard.snapshots(STATE.parent)])
            if op=='backupStatus':
                with MUTEX:
                    status=backup_status(self.server)
                return self.send(status)
            if op=='library':return self.send(self.library_snapshot({}))
            if op=='aiTasks' and len(parts)==3:
                with MUTEX:
                    return self.send(eng.ai_tasks.summary(eng.get_root(parts[2])))
            if op=='ping':return self.send({'ok':not getattr(self.server,'stopping',False)})
            if op=='job' and len(parts)==3:
                with MUTEX:
                    job=jobs.get(parts[2])
                    if job:job=job.copy()
                if job:return self.send(job)
            if op=='editor' and len(parts)==3:
                with page_tx.LOCK:
                    html=eng.editor_doc(parts[2])[0]
                return self.send({'html':html})
            if op=='typeset' and len(parts)==3:
                import print_layout
                ident=parts[2]
                with MUTEX, page_tx.LOCK:
                    root=eng.get_root(ident)
                    meta=read(root/'page.json')
                    version=eng.page_version(root)
                    if meta['stage']!='ready':raise ValueError('请先识别试卷。')
                    saved=archive().get('data',{}).get('pages',{}).get(ident,{})
                    boxes=saved.get('draft')
                    if boxes is None:boxes=saved.get('boxes',[])
                result=print_layout.layout(root,meta,boxes)
                with MUTEX, page_tx.LOCK:
                    if eng.page_version(eng.get_root(ident))!=version:
                        raise Conflict('试卷已更新，请重新打开。')
                return self.send(result)
            if op=='file' and len(parts)==4:
                root=eng.get_root(parts[2])
                name=parts[3]
                if name in ('original.jpg','preview.jpg','body.png','pdf.png','aligned.png'):
                    with page_tx.LOCK:
                        image=(root/name).read_bytes()
                    return self.send(image,'image/png' if name.endswith('.png') else 'image/jpeg')
            return self.send({},status=404)
        if self.headers.get('X-Shiti')!='1':return self.send({},status=403)
        length=int(self.headers.get('Content-Length','-1'))
        if op in ACCOUNT_OPS and length>8192:
            raise ValueError('账号参数无效。')
        if op=='previewOriginal' and length>4096:
            raise ValueError('预览参数过长。')
        upload=op in ('pdf','import','inspectPDF','linkPDF','originalImages') and self.headers.get_content_type()=='application/octet-stream'
        if length<0 or length>(100 if upload else 12)*1024**2:raise ValueError('文件过大或无效。')
        raw=self.rfile.read(length)
        if upload:
            params=json.loads(parse_qs(url.query)['options'][0])
            if not raw:raise ValueError('选择的文件为空。')
        else:
            params=json.loads(raw)
            raw=None
        if op in ACCOUNT_OPS:
            return self.send(account_action(self.server,op,params))
        if op in ('inspectPDF','linkPDF','originalImages') and (not upload or not isinstance(params,dict)):
            raise ValueError('请选择原版 PDF 或图片。')
        if op=='library':
            return self.send(self.library_snapshot(params['known']))
        if op=='previewScan':
            with MUTEX:
                if current and current['status']=='busy':raise Conflict('请等待当前任务完成。')
                if hasattr(self.server,'lease'):self.server.lease.check()
            with ORIGINAL_PREVIEWS:
                return self.send(scan_recovery.process(params,preview=True))
        if op=='layers':
            with MUTEX, page_tx.LOCK:
                layers=eng.page_layers(params['pages'])
            return self.send(layers)
        if op in ('scanners','checkScanner'):
            if not isinstance(params,dict):raise ValueError('扫描仪参数无效。')
            target=eng._scanner_id(params.get('scanner')) if op=='checkScanner' else None
            # Do not hold the library mutex while waiting for Bonjour or a driver.
            with MUTEX:
                if getattr(self.server,'stopping',False):raise Conflict('拾题正在退出。')
                if current and current['status']=='busy' and current['kind']=='scan':
                    raise Conflict('正在扫描，请稍后再检测设备。')
                if not SCANNER_QUERY.acquire(blocking=False):raise Conflict('正在检测扫描仪，请稍后重试。')
            try:
                if op=='scanners':
                    result=eng.scanner_query(preferred=params.get('preferred'))
                else:
                    result=eng.scanner_query(target)
            finally:
                SCANNER_QUERY.release()
            return self.send(result)
        if op=='originalImages':
            return self.send(teacher_batch.images_pdf(raw,params.get('sizes')),'application/pdf')
        if op=='previewOriginal':
            if not ORIGINAL_PREVIEWS.acquire(timeout=2):
                raise Conflict('正在生成原卷预览，请稍后重试。')
            try:
                result=teacher_batch.preview_original(params)
            finally:
                ORIGINAL_PREVIEWS.release()
            return self.send(result)
        if op=='inspectPDF':
            # A read-only preview. The file stays in the chooser until the user confirms.
            inspection=teacher_batch.inspect_pdf(raw)
            inspection['suggestion']=pairing.suggest(params.get('id'),inspection)
            return self.send(inspection)
        if op in ('matchReport','previewSources'):
            import source_ai
            with MUTEX:
                if current and current['status']=='busy':raise Conflict('请等待当前任务结束。')
                state=archive()
            if op=='previewSources':
                if not isinstance(params,dict) or type(params.get('rev')) is not int or params['rev']!=state['rev']:
                    raise Conflict('选框已更新，请重新打开预览。')
                result=source_ai.preview_sources(params,state)
                with MUTEX:
                    if archive()['rev']!=state['rev'] or (current and current['status']=='busy'):
                        raise Conflict('试卷已更新，请重新打开预览。')
                return self.send(result)
            report=source_ai.run(params,state,lambda event:None,None,cached_only=True)
            return self.send(dict(report=report))
        if op=='quit':
            begin_shutdown(self.server)
            try:self.send({'ok':True})
            finally:threading.Thread(target=self.server.shutdown).start()
            return
        with MUTEX:
            if getattr(self.server,'stopping',False):
                raise Conflict('拾题正在退出，请重新打开。')
            if hasattr(self.server,'lease'):self.server.lease.check()
            backups=getattr(self.server,'backups',None)
            if op=='restoreIndex':
                if current and current['status']=='busy' or backups and backups.phase=='restore':
                    raise Conflict('请等待当前任务完成。')
                return self.send(backup.restore_history(STATE.parent,params.get('id'),backup.RESTORE_ROOT))
            trash.recover(STATE)
            if op=='save':
                result=save(params,backups)
            elif op=='preserveEdits':
                result=preserve_edits(params)
            elif op in ('backupToggle','backupNow','backupHistory','backupRestore'):
                if getattr(self.server,'account_busy',False):raise Conflict('正在处理云端账号，请稍后重试。')
                if not backups:raise RuntimeError('请在正式版中配置本机备份。')
                if current and current['status']=='busy' and op in ('backupNow','backupRestore'):
                    raise Conflict('请等待当前试卷任务完成。')
                # Another window can change account between the prompt and submission.
                if (getattr(self.server,'accounts',False) and op in ('backupNow','backupToggle')
                        and (not isinstance(params,dict) or params.get('destinationId')!=self.server.destination_id)):
                    raise Conflict('备份账号已变化，请重新确认。')
                result=backup_status(self.server,backups.action(op,params))
            elif op in ('deletePaper','restorePaper'):
                if current and current['status']=='busy':
                    raise Conflict('已有任务正在进行，请等待完成后再操作。')
                state=archive()
                if type(params.get('rev')) is not int or params['rev']!=state['rev']:
                    raise Conflict('错题本已更新，请重新核对后再操作。')
                change=trash.delete_paper if op=='deletePaper' else trash.restore_paper
                result=change(STATE,state,params)
                # Completed jobs may still contain page data from the old catalog.
                if op=='deletePaper':jobs.clear()
                if backups:backups.changed()
            elif op=='trashScan':
                if current and current['status']=='busy':raise Conflict('请等待当前任务完成。')
                result=scan_recovery.trash(params.get('id'),params.get('trashed'))
                if backups:backups.changed()
            elif op in ['scan','crop','recognize','recognizeGroup','import','pdf','linkPDF','matchPDF','detach','rename','repairPage','recoverScan']:
                if op=='import' and not upload:raise ValueError('请选择图片。')
                if getattr(self.server,'account_busy',False):raise Conflict('正在处理云端账号，请稍后重试。')
                result=start_job(op,params,raw,backups)
            else:
                return self.send({},status=404)
        self.send(result)
    def do_GET(self):
        try:self.handle_call()
        except (ConnectionResetError,BrokenPipeError):pass
        except Exception as exc:
            with contextlib.suppress(OSError):
                self.send({'error':friendly(exc)},status=409 if isinstance(exc,Conflict) else 400)
    do_POST=do_GET

def existing_session():
    """A lock file alone does not prove that a previous service still responds."""
    try:
        info=read(SESSION)
        port,token,pid=info['port'],info['token'],info['pid']
        if not (type(port) is int and 1<=port<=65535 and type(pid) is int and pid>1
                and isinstance(token,str) and re.fullmatch('[a-zA-Z0-9_-]{43}',token)):
            return None
        host.require_process(pid)
        with contextlib.closing(http.client.HTTPConnection('127.0.0.1',port,timeout=.65)) as conn:
            conn.request('GET','/'+token+'/ping')
            resp=conn.getresponse()
            if resp.status==200 and json.loads(resp.read(512)).get('ok') is True:
                return dict(pid=pid,port=port,token=token)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,http.client.HTTPException):
        pass
    return None

def announce(info,owned,desktop):
    if not desktop:
        print('拾题已启动，本机端口',info['port'],flush=True)
        return
    # One private line for NSTask. Close the pipe so normal output cannot leak
    # across the handshake or cause SIGPIPE after the host stops reading.
    print(json.dumps(dict(**info,owned=owned),separators=(',',':')),flush=True)
    with open(os.devnull,'w') as sink:
        os.dup2(sink.fileno(),sys.stdout.fileno())

def watch_parent(server):
    """An unexpected window-host exit must not interrupt a scan or a paid request."""
    while host.parent_alive(PARENT_PID):
        time.sleep(.5)
    while True:
        try:
            begin_shutdown(server)
            break
        except Conflict:
            time.sleep(.5)
    server.shutdown()

def main():
    global key_channel
    desktop='--desktop' in sys.argv
    with open(HOME/'service.lock','a',opener=lambda p,flags:host.open_regular(p,flags)) as lock,contextlib.ExitStack() as resources:
        key_channel=None
        if desktop and '--host-pipe' in sys.argv:
            key_channel=resources.enter_context(contextlib.closing(host.HostPipe()))
        elif desktop and '--key-socket' in sys.argv:
            # The parent passes a private socket as stdin. Move it to a non-inheritable
            # descriptor before launching any scanner, OCR or PDF subprocesses.
            if not stat.S_ISSOCK(os.fstat(0).st_mode):
                raise RuntimeError('无法连接拾题密钥输入框，请重新打开应用。')
            key_channel=resources.enter_context(os.fdopen(os.dup(0),'r+b',buffering=0))
            with open(os.devnull,'rb') as source:
                os.dup2(source.fileno(),0)
        deadline=time.monotonic()+6
        while True:
            try:
                host.exclusive(lock)
                break
            except BlockingIOError:
                active=existing_session()
                if active:
                    announce(active,False,desktop)
                    return
                if time.monotonic()>=deadline:
                    raise RuntimeError('原有拾题服务尚未就绪。')
                time.sleep(.12)
        page_tx.recover(HOME)
        try:
            saved=archive()
            # Keep the existing per-page quarantine for malformed entries. If
            # a well-formed index lost records, don't promote it into history.
            recovery=not any(archive_guard.issues(saved['data'])) and not archive_guard.receipt_matches(saved)
        except eng.page_health.BROKEN:
            recovery=True
        if not recovery:
            trash.recover(STATE)
            archive_guard.remember(STATE)
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as srv:
            info=dict(pid=os.getpid(),port=srv.server_port,token=TOKEN)
            write(SESSION,info)
            srv.lease=StoreLease(lock,info)
            srv.recovery=recovery
            srv.backups=None
            srv.stop_backups=threading.Event()
            try:
                if not recovery and desktop and key_channel is not None and os.environ.get('SHITI_DESKTOP_BACKUP')=='1':
                    try:
                        open_backups(srv)
                    except (OSError,ValueError,RuntimeError):
                        # A missing/invalid backup configuration must not block local use.
                        srv.backups=None
                    if srv.accounts or (srv.backups and srv.backups.ready):
                        threading.Thread(target=backup_timer,args=(srv,),daemon=True).start()
                announce(info,True,desktop)
                if desktop:threading.Thread(target=watch_parent,args=(srv,),daemon=True).start()
                srv.serve_forever(poll_interval=.15)
            except KeyboardInterrupt:pass
            finally:
                srv.stop_backups.set()
                try:
                    with MUTEX:
                        if (srv.backups and srv.lease.owns_path()
                                and not (current and current['status']=='busy')):
                            srv.backups.tick(exiting=True)
                finally:srv.lease.close()

if __name__=='__main__':
    try:
        main()
    except Exception:
        sys.exit(START_FAILED)
