"""Desktop service checks with a disposable archive and no device or network inference."""
from contextlib import closing
import hashlib
import http.client
import json
from pathlib import Path
from select import select
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import unittest

SRC=Path(__file__).resolve().parent
APP=[sys.executable,'-B','server.py']


class DesktopBackend(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory(prefix='拾题 测试 ')
        self.addCleanup(folder.cleanup)
        self.home=Path(folder.name)/'档案 库'
        self.session=self.home/'session.json'
        self.env={'SHITI_HOME':str(self.home),'PYTHONUTF8':'1','PATH':'/usr/bin:/bin',
                  'HOME':folder.name,'TMPDIR':folder.name}

    def launch(self,command,stdin=subprocess.PIPE):
        proc=subprocess.Popen(command,env=self.env,cwd=SRC,stdin=stdin,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        def cleanup():
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=3)
            for stream in (proc.stdin,proc.stdout,proc.stderr):
                if stream is not None:stream.close()
        self.addCleanup(cleanup)
        return proc

    def hello(self,proc):
        self.assertTrue(select([proc.stdout],[],[],15)[0],'No startup handshake')
        line=proc.stdout.readline()
        self.assertTrue(line,'Handshake failed')
        info=json.loads(line)
        self.assertEqual(set(info),{'token','port','owned','pid'})
        self.assertTrue(select([proc.stdout],[],[],2)[0],'Startup pipe remained open')
        self.assertFalse(proc.stdout.read(1))
        return info

    def request(self,info,op,body=None,expected=200):
        with closing(http.client.HTTPConnection('127.0.0.1',info['port'],timeout=4)) as conn:
            conn.request('POST' if body is not None else 'GET','/'+info['token']+'/'+op,
                         json.dumps(body) if body is not None else None,{'X-Shiti':'1'})
            response=conn.getresponse()
            self.assertEqual(response.status,expected)
            return json.loads(response.read())

    def test_duplicate_close_and_restore(self):
        proc=self.launch(APP+['--desktop'])
        info=self.hello(proc)
        self.assertIs(info['owned'],True)
        self.assertEqual(info['pid'],proc.pid)
        self.assertTrue(self.request(info,'ping')['ok'])
        self.assertEqual(self.session.stat().st_mode&0o777,0o600)
        self.assertEqual(self.request(info,'library')['library'],[])
        second=self.launch(APP+['--desktop'])
        shared=self.hello(second)
        self.assertIs(shared['owned'],False)
        self.assertEqual(second.wait(timeout=4),0)
        self.assertEqual(shared['port'],info['port'])
        self.assertTrue(shared['token']==info['token'])
        no_open=self.launch(APP+['--no-open'])
        out,err=no_open.communicate(timeout=10)
        self.assertEqual(no_open.returncode,0)
        self.assertFalse(info['token'].encode() in out+err)
        payload={'data':{'pages':{},'notes':{},'corrections':{},'name':'本机测试'},'rev':0}
        self.request(info,'save',payload)
        self.request(info,'quit',{})
        self.assertEqual(proc.wait(timeout=4),0)
        self.assertFalse(info['token'].encode() in proc.stderr.read())
        self.assertFalse(self.session.exists())
        fresh=self.launch(APP+['--desktop'])
        restored=self.hello(fresh)
        self.assertTrue(restored['owned'])
        self.assertTrue(restored['token']!=info['token'])
        self.assertEqual(self.request(restored,'library')['data'],payload['data'])
        self.request(restored,'quit',{})
        self.assertEqual(fresh.wait(timeout=4),0)

    def test_local_history_recovers_a_broken_index_without_writing_the_source(self):
        self.env['HOME']=str(self.home.parent.resolve())
        proc=self.launch(APP+['--desktop'])
        info=self.hello(proc)
        for n in range(7):
            payload=dict(pages={},corrections={},notes={'legacy':dict(note=str(n))})
            self.request(info,'save',dict(rev=n,data=payload,operationId=f'{n:032x}'))
        self.request(info,'quit',{})
        self.assertEqual(proc.wait(timeout=5),0)
        files=sorted((self.home/'.archive-history').glob('*.json'),key=lambda p:p.stat().st_mtime_ns)
        self.assertEqual(len(files),5)
        files[0].write_bytes(b'{}')
        path=self.home/'archive.json'
        self.env['SHITI_REQUIRE_HOME']='1'
        for missing in (False,True):
            if missing:path.unlink()
            else:path.write_bytes(b'{')
            proc=self.launch(APP+['--desktop'])
            info=self.hello(proc)
            self.assertTrue(self.request(info,'library')['recovery'])
            self.request(info,'save',dict(rev=0,data=payload),expected=409)
            self.request(info,'backupNow',{},expected=409)
            versions=self.request(info,'localHistory')
            self.assertEqual([i['rev'] for i in versions],[7,6,5,4])
            self.request(info,'restoreIndex',{'id':'../bad'},expected=400)
            copy=self.request(info,'restoreIndex',{'id':versions[0]['id']})
            folder=Path(copy['path'])
            self.assertTrue(folder.is_relative_to(self.home.parent.resolve()))
            self.assertEqual(json.loads((folder/'archive.json').read_bytes())['data'],payload)
            self.assertFalse((folder/'session.json').exists())
            self.assertEqual(path.exists(),not missing)
            if not missing:self.assertEqual(path.read_bytes(),b'{')
            self.request(info,'quit',{})
            self.assertEqual(proc.wait(timeout=5),0)

    def test_scan_after_empty_folder_moves(self):
        # Exercise the real HTTP scan path, without touching the scanner.
        worker="""
import server
def acquire(root,upload=None,progress=None,scanner=None):
    assert scanner=="f"*64
    assert (root/'originals').is_dir()
    (root/'originals'/'check.tif').write_bytes(b'fixture')
server.eng.acquire=acquire
server.eng.prepare=lambda root:server.eng.set_meta(root,stage='local',source='test')
server.main()
"""
        proc=self.launch([sys.executable,'-B','-c',worker,'--desktop'])
        info=self.hello(proc)
        self.home.rename(self.home.with_name('previous'))
        def scan():
            job=self.request(info,'scan',{'subject':'数学','size':'A4','scanner':'f'*64})['job']
            for _ in range(120):
                step=self.request(info,'job/'+job)
                if step['status']!='busy':break
                time.sleep(.025)
            self.assertEqual(step['status'],'done',step.get('message'))
            self.assertTrue((self.home/'papers'/step['result']['id']/'originals/check.tif').is_file())
        scan()
        self.assertTrue(json.loads(self.session.read_text())['pid']==proc.pid)
        self.assertEqual(self.session.stat().st_mode&0o777,0o600)
        self.assertTrue((self.home/'tools').is_dir())
        other=self.launch(APP+['--desktop'])
        self.assertFalse(self.hello(other)['owned'])
        self.assertEqual(other.wait(timeout=4),0)
        (self.home/'papers').rename(self.home/'previous-papers')
        scan()
        self.assertEqual(len(self.request(info,'library')['library']),1)
        self.request(info,'quit',{})
        self.assertEqual(proc.wait(timeout=4),0)
        self.assertFalse(self.session.exists())

    def test_stale_service_cannot_take_another_service_lock(self):
        older=self.launch(APP+['--desktop'])
        old=self.hello(older)
        self.home.rename(self.home.with_name('moved'))
        newer=self.launch(APP+['--desktop'])
        new=self.hello(newer)
        self.assertTrue(new['owned'])
        self.request(old,'scan',{},409)
        self.request(old,'quit',{})
        self.assertEqual(older.wait(timeout=4),0)
        self.assertEqual(json.loads(self.session.read_text())['pid'],newer.pid)
        self.assertTrue(self.request(new,'ping')['ok'])
        self.request(new,'quit',{})
        self.assertEqual(newer.wait(timeout=4),0)

    def test_custom_home_is_never_recreated_after_move(self):
        self.env['SHITI_REQUIRE_HOME']='1'
        missing=self.launch(APP+['--desktop'])
        self.assertNotEqual(missing.wait(timeout=10),0)
        self.assertFalse(self.home.exists())
        (self.home/'papers').mkdir(parents=True)
        archive=self.home/'archive.json'
        archive.write_text('{"rev":0,"data":{}}')
        proc=self.launch(APP+['--desktop'])
        info=self.hello(proc)
        self.assertEqual(self.request(info,'library')['rev'],0)
        outside=self.home.parent/'external'
        outside.mkdir()
        (outside/'page.json').write_text('{"stage":"new","created":"2026","id":"aaaaaaaaaaaaaaaaaaaa"}')
        link=self.home/'papers'/('a'*20)
        link.symlink_to(outside,target_is_directory=True)
        self.request(info,'library',expected=400)
        link.unlink()
        self.assertEqual(self.request(info,'library')['library'],[])
        archive.rename(self.home/'old.json')
        self.request(info,'library',expected=400)
        self.assertFalse(archive.exists())
        self.home.rename(self.home.with_name('moved'))
        self.request(info,'library',expected=409)
        self.request(info,'save',{'rev':0,'data':{}},expected=409)
        self.assertFalse(self.home.exists())
        self.request(info,'quit',{})
        self.assertEqual(proc.wait(timeout=5),0)

    def test_unavailable_home_fails_privately(self):
        self.home.write_text('not a directory')
        proc=self.launch(APP+['--desktop'])
        out,err=proc.communicate(timeout=12)
        self.assertNotEqual(proc.returncode,0)
        self.assertFalse(out)
        self.assertIn('未能启动',err.decode())
        self.assertNotIn(str(self.home),err.decode())

    def test_backup_roundtrip_and_exit_worker(self):
        # Exercise actual child processes with a disposable home and offline transport.
        root=self.home.parent.resolve()
        self.env.update(HOME=str(root),SHITI_DESKTOP_BACKUP='1',SHITI_REQUIRE_HOME='1')
        (self.home/'papers').mkdir(parents=True)
        (self.home/'archive.json').write_text('{"rev":0,"data":{}}')
        tool=root/'.local/share/gleaner/restic'
        tool.parent.mkdir(parents=True)
        config=root/'.config/gleaner'
        config.mkdir(parents=True)
        (config/'primary-library').write_text(str(self.home.resolve()))
        for leaf in ['ssh_config','backup_ed25519','restic-password','known_hosts']:
            (config/leaf).write_text('fixture')
            (config/leaf).chmod(0o600)
        tool.write_text("""#!/usr/bin/python3
from pathlib import Path
import sys, json, time
base=Path.home()
args=sys.argv[1:]
rows=base/'fixtures'
if 'backup' in args:
    assert not (Path.cwd()/'session.json').exists()
    assert not (Path.cwd()/'service.lock').exists()
    state=json.loads(Path('archive.json').read_text())
    ident=str(state['rev']+1)*64
    info=dict(id=ident, time='2026-01-01T00:00:00Z', tags=['gleaner'], hostname='gleaner-mac',
              paths=[str(Path.cwd()/name) for name in ['archive.json','papers']],
              summary=dict(total_bytes_processed=123))
    if state['rev']:
        stop=time.monotonic()+12
        while not (base/'continue').exists() and time.monotonic()<stop:
            time.sleep(.05)
    rows.write_text(json.dumps([info]))
    print(json.dumps(dict(message_type='summary',snapshot_id=ident)))
elif 'snapshots' in args:
    print(rows.read_text() if rows.exists() else '[]')
elif 'restore' in args:
    assert '--verify' in args
    target=Path(args[args.index('--target')+1])
    (target/'archive.json').write_text(json.dumps(dict(rev=0,data={})))
    (target/'papers').mkdir()
else:
    raise SystemExit(2)
""")
        tool.chmod(0o700)

        def boot():
            host,child=socket.socketpair()
            self.addCleanup(host.close)
            with child:
                proc=self.launch(APP+['--desktop','--key-socket'],child)
            return proc,self.hello(proc)

        def idle(info):
            deadline=time.monotonic()+16
            while time.monotonic()<deadline:
                status=self.request(info,'backupStatus')
                if status['phase']=='idle':
                    self.assertFalse(status['error'],status['error'])
                    return status
                time.sleep(.08)
            self.fail('Backup service still busy')

        proc,info=boot()
        self.assertFalse(self.request(info,'backupStatus')['enabled'])
        self.request(info,'backupStatus',expected=200)
        self.request(info,'backupRestore',dict(id='f'*64),expected=400)
        self.request(info,'backupToggle',dict(enabled='yes'),expected=400)
        self.request(info,'backupToggle',dict(enabled=True),expected=400)
        self.request(info,'backupNow',{},expected=400)
        self.request(info,'backupNow',dict(confirmed=True))
        self.assertFalse(self.request(info,'backupStatus')['enabled'])
        self.assertEqual(idle(info)['last']['id'],'1'*64)
        self.request(info,'backupHistory',{})
        self.assertEqual(idle(info)['snapshots'][0]['source'],'当前资料库')
        self.request(info,'backupRestore',dict(id='1'*64))
        restored=Path(idle(info)['restored']['path'])
        self.assertEqual(restored.parent,root/'Library/Application Support/拾题备份/恢复')
        self.assertTrue((restored/'archive.json').is_file())
        self.request(info,'save',dict(rev=0,data=dict(pages={},notes={},corrections={})))
        pending=self.request(info,'backupToggle',dict(enabled=True,confirmed=True))
        self.assertTrue(pending['dirty'])
        self.assertGreater(pending['nextAt']/1000,time.time()+285)
        self.request(info,'quit',{})
        self.assertEqual(proc.wait(timeout=5),0)
        # Network is still held at the gate. A new app must be able to open immediately.
        proc,info=boot()
        self.assertEqual(self.request(info,'backupStatus')['phase'],'backup')
        (root/'continue').touch()
        result=idle(info)
        self.assertEqual(result['last']['id'],'2'*64)
        self.assertFalse(result['dirty'])
        self.assertEqual(self.request(info,'library')['rev'],1)
        self.request(info,'quit',{})
        self.assertEqual(proc.wait(timeout=5),0)

    def test_key_socket(self):
        # This subprocess uses the production HTTP job path, but no external API.
        worker="""
import os,stat,server,recognize
def offline(root,key,subject,cached=None,*,destination):
    assert not stat.S_ISSOCK(os.fstat(0).st_mode)
    assert not os.get_inheritable(server.key_channel.fileno())
    if cached is None:
        assert key=='dummy-socket-secret'
    else:
        assert not key
    (root/'deepseek').mkdir(exist_ok=True)
    out=destination
    out.mkdir(exist_ok=True)
    (out/'AI实卷校对.html').touch()
    server.write(out/'prediction.json',{})
    server.write(out/'review.json',dict(questions=[],run=dict(model='offline',usage={},elapsed=0)))
recognize.run=offline
def unexpected():
    raise AssertionError('unexpected legacy dialog')
server.eng.prompt_key=unexpected
server.main()
"""
        self.env['DEEPSEEK_API_KEY']='dummy-environment-secret'
        ident='a'*20
        folder=self.home/'papers'/ident
        folder.mkdir(parents=True)
        image=b'local test body'
        (folder/'body.png').write_bytes(image)
        sha=hashlib.sha256(image).hexdigest()
        meta=dict(id=ident,subject='数学',stage='prepared',body=sha)
        def reset():
            (folder/'page.json').write_text(json.dumps(meta))
        reset()
        host,child=socket.socketpair()
        self.addCleanup(host.close)
        host.settimeout(4)
        with child:
            proc=self.launch([sys.executable,'-B','-c',worker,'--desktop','--key-socket'],child)
        info=self.hello(proc)
        self.assertFalse(select([host],[],[],0)[0])

        def recognize(reply=None,body=sha):
            job=self.request(info,'recognize',dict(id=ident,sha=body))['job']
            if reply is not None:
                self.assertEqual(host.recv(1),b'K')
                self.request(info,'quit',{},409)
                host.sendall(reply)
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                status=self.request(info,'job/'+job)
                self.assertNotIn('dummy-',json.dumps(status))
                if status['status']!='busy':return status
                time.sleep(.025)
            self.fail('Recognition did not finish')

        self.assertEqual(recognize(body='other')['status'],'error')
        self.assertIn('已取消',recognize(b'{"cancelled":true}\n')['message'])
        for reply in [b'{"error":true}\n',b'{"key":""}\n',b'{"key":"dummy- invalid"}\n',
                      b'{"key":"dummy-invalid","error":true}\n',b'dummy-invalid\n',b'\xff\n']:
            self.assertIn('系统设置',recognize(reply)['message'])
        self.assertEqual(recognize(b'{"key":"dummy-socket-secret"}\n')['status'],'done')
        self.assertEqual(recognize()['status'],'done')  # ready
        reset()
        self.assertEqual(recognize()['status'],'done')  # cached
        self.assertFalse(select([host],[],[],0)[0])
        reset()
        (folder/'deepseek/prediction.json').unlink()
        self.assertIn('系统设置',recognize(b'dummy-'+b'x'*8190+b'\n')['message'])
        self.assertIn('系统设置',recognize()['message'])  # disconnected
        self.request(info,'quit',{})
        self.assertEqual(proc.wait(timeout=4),0)
        self.assertFalse(b'dummy-' in proc.stderr.read())
        for file in self.home.rglob('*'):
            if file.is_file():self.assertFalse(b'dummy-' in file.read_bytes())

    def test_key_socket_parent_disconnect(self):
        # Closing the host mid-response must unblock the worker without a dialog.
        code="""
import engine,os
with os.fdopen(os.dup(0),'r+b',buffering=0) as channel:
    try:
        engine.desktop_key(channel)
        raise AssertionError('accepted an incomplete frame')
    except RuntimeError as error:
        assert '系统设置' in str(error) and 'dummy-' not in str(error)
"""
        host,child=socket.socketpair()
        with host:
            host.settimeout(4)
            with child:
                proc=self.launch([sys.executable,'-B','-c',code],child)
            self.assertEqual(host.recv(1),b'K')
            host.sendall(b'{"key":"dummy-partial"}')
        out,err=proc.communicate(timeout=4)
        self.assertEqual(proc.returncode,0)
        self.assertFalse(out or err)

    def test_orphan_drains_inflight_task(self):
        # The process between unittest and the server stands in for the native window.
        worker="""
import sys,server,time
def temporary_job(*args):
    time.sleep(1.15)
    (server.HOME/'finished').touch()
    return {}
server.perform=temporary_job
sys.argv.append('--desktop')
server.main()
"""
        host="""
import subprocess,sys
child=subprocess.Popen([sys.executable,'-B','-c',sys.argv[1]],stdin=subprocess.DEVNULL)
sys.stdin.readline()
"""
        proc=self.launch([sys.executable,'-B','-c',host,worker])
        self.assertTrue(select([proc.stdout],[],[],15)[0])
        info=json.loads(proc.stdout.readline())
        self.assertTrue(info['owned'])
        self.request(info,'rename',{})
        try:
            self.request(info,'quit',{},409)
        finally:
            proc.stdin.close()
            proc.wait(timeout=4)
        deadline=time.monotonic()+6
        while time.monotonic()<deadline and self.session.exists():
            time.sleep(.1)
        self.assertTrue((self.home/'finished').is_file())
        self.assertFalse(self.session.exists())

    def test_prebuilt_tools_and_dialog_cancellation(self):
        # Fake executables are never started. A source file is deliberately absent.
        probe="""
import engine
import subprocess
from unittest.mock import patch
engine.BASE=engine.HOME/'模拟应用'
engine.analyze.HERE=engine.BASE/'ai'
base=engine.BASE/'bin'
base.mkdir(parents=True)
for name in ('capture','vision'):
    file=base/name
    file.touch(mode=0o700)
    assert engine.native(name)==file
(engine.HOME/'vision').symlink_to(base/'vision')
with patch('subprocess.check_output',return_value=b'[]'), patch('subprocess.run') as invoke:
    assert engine.analyze.vision('ignored',engine.HOME)==[]
    invoke.assert_not_called()
    invoke.return_value=subprocess.CompletedProcess([],1,'','(-128)')
    try:
        engine.prompt_key()
        assert False
    except ValueError as e:
        assert '已取消' in str(e)
"""
        proc=self.launch([sys.executable,'-B','-c',probe])
        out,err=proc.communicate(timeout=12)
        self.assertEqual(proc.returncode,0,err.decode()[:500])


if __name__=='__main__':
    unittest.main()
