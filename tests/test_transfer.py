import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'metrolist_prism_merge.py'


def make_metrolist(path):
    db = sqlite3.connect(path)
    db.executescript('''
        CREATE TABLE song (id TEXT PRIMARY KEY, title TEXT, artistName TEXT,
            albumName TEXT, durationSeconds INTEGER, thumbnailUrl TEXT);
        CREATE TABLE event (id INTEGER PRIMARY KEY, songId TEXT, timestamp INTEGER,
            playTime INTEGER);
        INSERT INTO song VALUES ('abcdefghijk', 'Synthetic Track', 'Synthetic Artist',
            'Synthetic Album', 201, 'https://example.invalid/art.jpg');
        INSERT INTO event VALUES (1, 'abcdefghijk', 1700000000000, 12345);
    ''')
    db.commit()
    db.close()


def make_prism(path):
    with tempfile.TemporaryDirectory() as work_dir:
        work = Path(work_dir)
        (work / 'databases').mkdir()
        db = sqlite3.connect(work / 'databases' / 'prism.db')
        db.executescript('''
            CREATE TABLE songs (
                id TEXT PRIMARY KEY, title TEXT, artistName TEXT, albumTitle TEXT,
                durationSec INTEGER, thumbnail TEXT, isVideo INTEGER, liked INTEGER,
                likedAt INTEGER, lastPlayed INTEGER, smartDownload INTEGER,
                primaryArtist TEXT, artistsJson TEXT
            );
            CREATE TABLE play_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, songId TEXT, timestamp INTEGER,
                playedMs INTEGER, source TEXT, excluded INTEGER
            );
            INSERT INTO play_events(songId, timestamp, playedMs, source, excluded)
                VALUES ('existing000', 1, 0, 'other', 0);
        ''')
        db.commit()
        db.close()
        (work / 'prism-backup.json').write_text(json.dumps({
            'app': 'com.prism.music', 'versionName': '1.8.9.5', 'createdAt': 1
        }))
        (work / 'unrelated.txt').write_text('must survive')
        with zipfile.ZipFile(path, 'w') as archive:
            for file in work.rglob('*'):
                if file.is_file():
                    archive.write(file, file.relative_to(work).as_posix())


class TransferTests(unittest.TestCase):
    def test_transfer_creates_verified_archive_and_preserves_unrelated_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            source = temp / 'song.db'
            prism = temp / 'prism.zip'
            output = temp / 'merged.zip'
            make_metrolist(source)
            make_prism(prism)

            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(prism), '-o', str(output)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Metrolist events: 1', result.stdout)
            with zipfile.ZipFile(output) as archive:
                self.assertEqual(archive.read('unrelated.txt'), b'must survive')
                database = temp / 'verified.db'
                database.write_bytes(archive.read('databases/prism.db'))
            db = sqlite3.connect(database)
            self.assertEqual(db.execute('SELECT count(*) FROM play_events').fetchone()[0], 2)
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
            self.assertEqual(db.execute('SELECT playedMs FROM play_events WHERE songId = ?',
                                        ('abcdefghijk',)).fetchone()[0], 12345)
            db.close()

    def test_rejects_negative_limit_and_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            source = temp / 'song.db'
            prism = temp / 'prism.zip'
            output = temp / 'merged.zip'
            make_metrolist(source)
            make_prism(prism)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(prism),
                 '--limit', '-1', '-o', str(output)],
                text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())
            self.assertIn('--limit must be zero or greater', result.stderr)

    def test_accepts_metrolist_backup_zip(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            source_db = temp / 'song.db'
            source_zip = temp / 'metrolist-backup.zip'
            prism = temp / 'prism.zip'
            output = temp / 'merged.zip'
            make_metrolist(source_db)
            with zipfile.ZipFile(source_zip, 'w') as archive:
                archive.write(source_db, 'backup/song.db')
            make_prism(prism)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source_zip), str(prism), '-o', str(output)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(output.is_file())

    def test_rejects_path_traversal_in_prism_archive(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp = Path(temp_dir)
            source = temp / 'song.db'
            prism = temp / 'prism.zip'
            output = temp / 'merged.zip'
            make_metrolist(source)
            with zipfile.ZipFile(prism, 'w') as archive:
                archive.writestr('../outside.txt', 'should never be extracted')
                archive.writestr('prism-backup.json', json.dumps({
                    'app': 'com.prism.music', 'versionName': '1.8.9.5'
                }))
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(prism), '-o', str(output)],
                text=True, capture_output=True, check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('unsafe path', result.stderr)
            self.assertFalse((temp.parent / 'outside.txt').exists())


if __name__ == '__main__':
    unittest.main()
