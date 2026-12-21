"""Offline Restic protocol tests. No real config, snapshots or network."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from backup_repo import MANIFEST, Repository


def record(number, library='', **overrides):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    base = Path('/private/tmp/gleaner-snapshot-test')
    raw = dict(hostname='gleaner-mac', tags=['gleaner'] + (['library-' + library] if library else []),
               id=f'{number:064x}', time=(start + timedelta(days=number)).isoformat(),
               paths=[str(base/'papers'), str(base/'archive.json')],
               summary=dict(total_bytes_processed=1250))
    return {**raw, **overrides}


def wire(result):
    return json.dumps(result).encode()


class BackupRepoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        home = patch.object(Path, 'home', return_value=self.home)
        home.start()
        self.addCleanup(home.stop)
        self.repo = Repository()
        self.run = self.repo._run = Mock()
        self.library = 'a' * 32

    def test_configuration_and_timeout_do_not_expose_output(self):
        repo = Repository()
        self.assertFalse(repo.configured())
        with self.assertRaisesRegex(RuntimeError, '配置'):
            repo.snapshots()
        repo._binary.parent.mkdir(parents=True)
        repo._config.mkdir(parents=True)
        for name in ('ssh_config', 'restic-password', 'backup_ed25519', 'known_hosts'):
            file = repo._config/name
            file.write_text('fixture')
            file.chmod(0o600)
        repo._binary.write_text('#!/bin/sh\necho PRIVATE >&2\necho PRIVATE\nexit 1\n')
        repo._binary.chmod(0o700)
        self.assertTrue(repo.configured())
        with self.assertRaises(RuntimeError) as raised:
            repo.snapshots()
        self.assertNotIn('PRIVATE', str(raised.exception))
        self.assertNotIn(str(self.home), str(raised.exception))
        repo._binary.write_text('#!/bin/sh\nsleep 5 &\nwait\n')
        with self.assertRaisesRegex(RuntimeError, '超时'):
            repo._run('snapshots', timeout=.1)
        (repo._config/'restic-password').chmod(0o644)
        self.assertFalse(repo.configured())

    def test_snapshot_scope_time_order_and_private_fields(self):
        other = record(3, self.library, time='2026-01-02T05:00:00+08:00')
        other['tags'].reverse()
        other['paths'].append('/private/tmp/gleaner-snapshot-test/废纸篓')
        rows = [other, record(0), record(2), record(4, hostname='other'),
                record(5, tags=['other', 'gleaner']), record(6, tags=['gleaner', 'library-123']),
                record(7, paths=['/repo/archive.json', '/repo/papers']),
                record(8, paths=['/gleaner-snapshot-x/archive.json', '/gleaner-snapshot-y/papers'])]
        self.run.return_value = wire(rows)
        result = self.repo.snapshots()
        self.assertEqual([row['id'] for row in result], [record(i)['id'] for i in (2, 3, 0)])
        self.assertEqual(result[1], dict(id=other['id'], time=other['time'], size=1250, library=self.library))
        self.assertEqual(result[0]['library'], '')
        for output in (b'PRIVATE', wire([record(3, summary={})]), wire([record(3, id='abc')])):
            self.run.return_value = output
            with self.assertRaises(RuntimeError) as raised:
                self.repo.snapshots()
            self.assertNotIn('PRIVATE', str(raised.exception))

    def test_backup_uses_exact_parent_and_relatives(self):
        stage = self.home/'gleaner-snapshot-temp'
        stage.mkdir(mode=0o700)
        (stage/'papers').mkdir()
        (stage/'archive.json').write_text('{}')
        (stage/'废纸篓').mkdir()
        (stage/'session.json').touch()
        previous, foreign, saved = record(1), record(2, self.library), record(3)
        self.run.side_effect = [wire([previous, foreign]), wire(dict(message_type='summary',
                                snapshot_id=saved['id'])), wire([previous, foreign, saved])]
        self.assertEqual(self.repo.backup(stage)['id'], saved['id'])
        call = self.run.call_args_list[1]
        self.assertEqual(call.args, ('backup', '--host', 'gleaner-mac', '--tag', 'gleaner',
                         '--group-by', 'host,tags', '--parent', previous['id'], 'archive.json', 'papers', '废纸篓'))
        self.assertEqual(call.kwargs['cwd'], stage)
        repo = Repository(self.library)
        repo._run = Mock(side_effect=[wire([saved]), wire(dict(message_type='summary',
                         snapshot_id=saved['id'])), wire([saved])])
        with self.assertRaises(RuntimeError):
            repo.backup(stage)
        self.assertIn('--force', repo._run.call_args_list[1].args)
        self.assertIn('gleaner,library-' + self.library, repo._run.call_args_list[1].args)

    def test_compact_snapshot_requires_manifest_and_matching_size(self):
        stage = self.home/'gleaner-snapshot-temp'
        stage.mkdir()
        (stage/'papers').mkdir()
        (stage/'archive.json').write_bytes(b'{}')
        (stage/MANIFEST).write_bytes(b'{}')
        row = record(1, summary=dict(total_bytes_processed=4))
        reply = wire(dict(message_type='summary', snapshot_id=row['id']))
        compact = dict(row, paths=row['paths']+[str(Path(row['paths'][0]).parent/MANIFEST)])
        for wrong in (row, dict(compact, summary=dict(total_bytes_processed=3))):
            self.run.side_effect = [wire([]), reply, wire([wrong])]
            with self.assertRaises(RuntimeError):
                self.repo.backup(stage)
        self.run.side_effect = [wire([]), reply, wire([compact])]
        self.assertTrue(self.repo.backup(stage)['compact'])
        self.assertIn(MANIFEST, self.run.call_args_list[-2].args)
        dest = self.home/'restored'
        dest.mkdir(mode=0o700)
        self.run.side_effect = [wire([compact]), b'']
        with self.assertRaisesRegex(RuntimeError, '清单'):
            self.repo.restore(row['id'], dest)

    def test_restore_full_id_and_empty_private_target(self):
        row = record(1, self.library)
        dest = self.home/'restore'
        dest.mkdir(mode=0o700)
        self.run.return_value = wire([row])
        for bad in ('latest', row['id'][:8], record(2)['id']):
            with self.assertRaises(RuntimeError):
                self.repo.restore(bad, dest)
        link = self.home/'link'
        link.symlink_to(dest)
        for bad in (link, self.home/'missing', self.home):
            with self.assertRaises(RuntimeError):
                self.repo.restore(row['id'], bad)
        dest.chmod(0o755)
        with self.assertRaises(RuntimeError):
            self.repo.restore(row['id'], dest)
        dest.chmod(0o700)
        self.assertFalse(any(c.args[0] == 'restore' for c in self.run.call_args_list))
        self.repo.restore(row['id'], dest)
        self.assertEqual(self.run.call_args.args, ('restore', row['id'], '--verify', '--overwrite', 'never',
                                                  '--target', str(dest)))

    def test_only_latest_is_kept_even_when_there_are_just_two(self):
        for count in (2, 3, 32):
            rows = [record(i) for i in range(count)]
            latest = rows[-1]
            other = record(50, self.library)
            group = dict(host='gleaner-mac', tags=['gleaner'], keep=[latest], remove=rows[:-1])
            unrelated = dict(host='gleaner-mac', tags=other['tags'], remove=[other])
            self.run.side_effect = [wire(rows + [other]), wire([group, unrelated]), b'', wire([latest, other])]
            self.assertEqual(self.repo.retain(latest['id']), count-1)
            preview = self.run.call_args_list[-3].args
            self.assertEqual(preview, ('forget', '--dry-run', '--host', 'gleaner-mac', '--tag', 'gleaner',
                                       '--group-by', 'host,tags', '--keep-last', '1'))
            self.assertEqual(self.run.call_args_list[-2].args, ('forget', '--group-by', 'host,tags',
                                                                *(item['id'] for item in rows[:-1])))
            self.assertEqual(self.run.call_args.args[0], 'snapshots')

    def test_retention_requires_verified_latest_and_a_matching_preview(self):
        old, new = record(1), record(2)
        self.run.return_value = wire([new])
        self.assertEqual(self.repo.retain(new['id']), 0)
        self.run.assert_called_once()
        for rows, ident in (([], new['id']), ([old, new], old['id']), ([new], 'latest'),
                            ([old, dict(new, time=old['time'])], new['id'])):
            self.run.return_value = wire(rows)
            with self.assertRaises(RuntimeError):
                self.repo.retain(ident)
            self.assertEqual(self.run.call_args.args[0], 'snapshots')
        plan = dict(host='gleaner-mac', tags=['gleaner'], keep=[new], remove=[old])
        for invalid in (dict(plan, remove=[record(3, self.library)]), dict(plan, keep=[old], remove=[new]),
                        dict(plan, keep=[new, old], remove=[]), dict(plan, remove=[new]), dict(plan, remove=[])):
            self.run.side_effect = [wire([old, new]), wire([invalid])]
            with self.assertRaises(RuntimeError):
                self.repo.retain(new['id'])
            self.assertIn('--dry-run', self.run.call_args.args)
        self.run.side_effect = [wire([old, new]), wire([plan]), b'', wire([new, record(3)])]
        with self.assertRaises(RuntimeError):
            self.repo.retain(new['id'])
        self.assertEqual(self.run.call_args.args[0], 'snapshots')
