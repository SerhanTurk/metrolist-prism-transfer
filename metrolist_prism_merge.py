#!/usr/bin/env python3
"""Merge Metrolist listening history into a Prism Music 1.8.9.5 HISTORY backup ZIP.

Cross-platform: Python 3.9+ standard library only. Never edits either input file.
Usage:
  python metrolist_prism_merge.py song.db prism-backup.zip -o prism-merged.zip
  python metrolist_prism_merge.py metrolist-backup.zip prism-backup.zip -o prism-merged.zip
"""
from __future__ import annotations
import argparse, datetime as dt, json, re, shutil, sqlite3, sys, tempfile, zipfile
from pathlib import Path, PurePosixPath

VID = re.compile(r'^[A-Za-z0-9_-]{11}$')
def q(s): return '"' + s.replace('"','""') + '"'
def norm(s): return re.sub(r'[^a-z0-9]','',s.lower())
def tables(c): return {norm(r[0]):r[0] for r in c.execute("select name from sqlite_master where type='table'") if not r[0].startswith('sqlite_')}
def cols(c,t): return {norm(r[1]):r[1] for r in c.execute(f'pragma table_info({q(t)})')}
def col(cs,*names):
    for n in names:
        if norm(n) in cs: return cs[norm(n)]
    return None
def val(row,cs,*names):
    k=col(cs,*names); return row[k] if k else None
def ms(v):
    if v is None:return None
    if isinstance(v,(int,float)):
        n=int(v); a=abs(n)
        return n//1000 if a>=100_000_000_000_000 else n if a>=100_000_000_000 else n*1000 if a>=1_000_000_000 else None
    s=str(v).strip()
    try:
        d=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
        if d.tzinfo is None:d=d.replace(tzinfo=dt.timezone.utc)
        return int(d.timestamp()*1000)
    except ValueError:
        try:return ms(int(s))
        except ValueError:return None
def names(v):
    if v is None:return []
    if isinstance(v,list):return [str(x).strip() for x in v if str(x).strip()]
    s=str(v).strip()
    if s.startswith('['):
        try:
            x=json.loads(s)
            if isinstance(x,list):return [str(a).strip() for a in x if str(a).strip()]
        except Exception:pass
    return [s] if s else []
def locate_metrolist(p,tmp):
    if not zipfile.is_zipfile(p):return p
    with zipfile.ZipFile(p) as z:
        for info in z.infolist():
            safe_member_name(info.filename)
        cand=[n for n in z.namelist() if n.lower().endswith(('.db','.sqlite','.sqlite3'))]
        if not cand:raise ValueError('No SQLite database was found in the Metrolist ZIP.')
        cand.sort(key=lambda n:(Path(n).name.lower()!='song.db',len(n)))
        out=tmp/'metrolist-input.db'
        with z.open(cand[0]) as src,out.open('wb') as dst:shutil.copyfileobj(src,dst)
        return out
def readonly(p):
    c=sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True);c.row_factory=sqlite3.Row;c.execute('pragma query_only=on');return c

def safe_member_name(name):
    """Return a safe relative archive path, or raise for traversal attempts."""
    if not name or '\x00' in name or '\\' in name or re.match(r'^[A-Za-z]:',name):
        raise ValueError('ZIP contains an invalid member name.')
    path=PurePosixPath(name)
    if path.is_absolute() or any(part in ('', '..') for part in path.parts):
        raise ValueError(f'ZIP contains an unsafe path: {name!r}')
    return path

def extract_zip_safely(z, destination):
    """Extract regular ZIP members without allowing path traversal or symlinks."""
    seen=set()
    for info in z.infolist():
        relative=safe_member_name(info.filename)
        if relative.as_posix() in seen:
            raise ValueError(f'ZIP contains a duplicate member: {info.filename!r}')
        seen.add(relative.as_posix())
        mode=(info.external_attr >> 16) & 0o170000
        if mode == 0o120000:
            raise ValueError(f'ZIP contains an unsupported symbolic link: {info.filename!r}')
        target=destination / relative
        if info.is_dir():
            target.mkdir(parents=True,exist_ok=True)
            continue
        target.parent.mkdir(parents=True,exist_ok=True)
        with z.open(info) as src, target.open('wb') as dst:
            shutil.copyfileobj(src,dst)

def require_file_member(z, name):
    try:
        return z.getinfo(name)
    except KeyError as e:
        raise ValueError(f'Prism ZIP is missing {name}.') from e

def main():
    ap=argparse.ArgumentParser(description='Merge Metrolist listening history into a Prism Music backup ZIP.')
    ap.add_argument('metrolist',type=Path,help='Metrolist song.db or supported ZIP backup')
    ap.add_argument('prism',type=Path,help='Prism Music 1.8.9.5 backup ZIP')
    ap.add_argument('-o','--output',type=Path,default=Path('Prism_Metrolist_Merged_Backup.zip'))
    ap.add_argument('--limit',type=int,default=20000,help='Maximum number of play events to import (default: 20000)')
    a=ap.parse_args(); src=a.metrolist.expanduser().resolve(); pz=a.prism.expanduser().resolve(); out=a.output.expanduser().resolve()
    if not src.is_file() or not pz.is_file(): ap.error('One or more input files were not found.')
    if not zipfile.is_zipfile(pz): ap.error('The Prism input must be a ZIP backup.')
    if out in (src,pz): ap.error('The output file must not overwrite an input file.')
    if a.limit < 0: ap.error('--limit must be zero or greater.')
    if out.exists(): ap.error(f'Output already exists; choose a new path or remove it first: {out}')
    with tempfile.TemporaryDirectory() as td:
        td=Path(td); mdb=locate_metrolist(src,td)
        mc=readonly(mdb)
        ts=tables(mc); et=ts.get('event'); st=ts.get('song')
        if not et or not st:raise ValueError('Metrolist event/song tables were not found.')
        ec,sc=cols(mc,et),cols(mc,st)
        es,etime,eid=col(ec,'songId','song_id'),col(ec,'timestamp','playedAt'),col(ec,'id')
        sid=col(sc,'id','songId'); titlec=col(sc,'title','trackName','name')
        if not all((es,etime,sid,titlec)):raise ValueError('Metrolist schema is missing required columns.')
        songmap={str(r[sid]):dict(r) for r in mc.execute(f'select * from {q(st)}')}
        # Optional snapshot metadata
        snap={}
        if 'historysnapshot' in ts:
            ht=ts['historysnapshot']; hc=cols(mc,ht); he=col(hc,'eventId','event_id')
            if he:
                for r in mc.execute(f'select * from {q(ht)}'):
                    snap[str(r[he])] = dict(r)
        events=[]
        for ev in mc.execute(f'select * from {q(et)} order by {q(etime)}'):
            sidv=str(ev[es] or '')
            if not VID.fullmatch(sidv) or sidv not in songmap:continue
            when=ms(ev[etime]);
            if when is None:continue
            song=songmap[sidv]; sn=snap.get(str(ev[eid])) if eid else None
            title=(sn or {}).get('title') or song.get(titlec)
            if not title:continue
            artist_list=names((sn or {}).get('artistNamesJson') or (sn or {}).get('artists'))
            if not artist_list:
                artist_list=names(song.get(col(sc,'artistName','artist','author') or ''))
            artist=artist_list[0] if artist_list else 'Unknown Artist'
            album=(sn or {}).get('album') or song.get(col(sc,'albumName','albumTitle','album') or '')
            dur=int(song.get(col(sc,'duration','durationSeconds','durationSec') or '') or 0)
            thumb=song.get(col(sc,'thumbnailUrl','thumbnail_url','thumbnail') or '')
            played=int(val(ev,ec,'playTime','play_time','playedMs') or 0)
            events.append((when,sidv,str(title),artist,album,max(0,dur),thumb,played))
        mc.close()
        if len(events)>a.limit:events=events[-a.limit:]
        # Extract complete Prism archive, including WAL/SHM, then let SQLite recover it.
        work=td/'prism';work.mkdir()
        with zipfile.ZipFile(pz) as zin:
            bad=zin.testzip()
            if bad:raise ValueError(f'Prism ZIP is corrupt: {bad}')
            require_file_member(zin,'prism-backup.json')
            meta=json.loads(zin.read('prism-backup.json'))
            if meta.get('app')!='com.prism.music' or meta.get('versionName')!='1.8.9.5':
                raise ValueError('This tool accepts only a verified Prism Music 1.8.9.5 backup.')
            extract_zip_safely(zin,work)
        db=work/'databases'/'prism.db'
        if not db.is_file():raise ValueError('Prism ZIP is missing databases/prism.db.')
        c=sqlite3.connect(db); c.row_factory=sqlite3.Row
        if not {'songs','play_events'}.issubset(tables(c).values()):raise ValueError('Prism database schema is not supported.')
        before=c.execute('select count(*) from play_events').fetchone()[0]
        songcols=cols(c,'songs'); evcols=cols(c,'play_events')
        required=['id','title','artistName','durationSec','isVideo','liked','likedAt','lastPlayed','smartDownload','primaryArtist']
        if any(norm(x) not in songcols for x in required):raise ValueError('Prism songs table schema is not supported.')
        added=0; new_songs=0
        c.execute('begin immediate')
        for when,vid,title,artist,album,dur,thumb,played in events:
            exists=c.execute('select 1 from songs where id=?',(vid,)).fetchone()
            if not exists:
                c.execute('''insert into songs(id,title,artistName,albumTitle,durationSec,thumbnail,isVideo,liked,likedAt,lastPlayed,smartDownload,primaryArtist,artistsJson)
                  values(?,?,?,?,?,?,0,0,0,?,0,?,?)''',(vid,title,artist,album,max(0,dur),thumb or None,when,artist,json.dumps([artist],ensure_ascii=False)))
                new_songs+=1
            else:
                c.execute('update songs set lastPlayed=max(lastPlayed,?) where id=?',(when,vid))
            c.execute('insert into play_events(songId,timestamp,playedMs,source,excluded) values(?,?,?,?,0)',(vid,when,max(0,played),'other'))
            added+=1
        c.commit(); c.execute('pragma wal_checkpoint(truncate)'); c.close()
        # Remove stale WAL/SHM after checkpoint so restore has a single consistent DB.
        for suffix in ('-wal','-shm'):
            f=Path(str(db)+suffix)
            if f.exists():f.unlink()
        # Preserve every other archive member; replace only prism.db and metadata timestamp.
        meta['createdAt']=int(dt.datetime.now(dt.timezone.utc).timestamp()*1000)
        (work/'prism-backup.json').write_text(json.dumps(meta,separators=(',',':')),encoding='utf-8')
        out.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as zout:
            for f in work.rglob('*'):
                if f.is_file():zout.write(f,f.relative_to(work).as_posix())
        # Verify output archive and database integrity/counts.
        with zipfile.ZipFile(out) as z:
            if z.testzip():raise RuntimeError('Generated ZIP failed integrity verification.')
            vdb=td/'verify.db';vdb.write_bytes(z.read('databases/prism.db'))
        v=sqlite3.connect(vdb); integrity=v.execute('pragma integrity_check').fetchone()[0]
        after=v.execute('select count(*) from play_events').fetchone()[0]; songs=v.execute('select count(*) from songs').fetchone()[0];v.close()
        if integrity!='ok' or after!=before+added:raise RuntimeError('Final verification failed; do not use the output.')
        print('Completed.')
        print(f'Metrolist events: {added} | New songs: {new_songs}')
        print(f'Prism play events: {before} -> {after} | Songs: {songs}')
        print('Other backup files were preserved; only prism.db and the backup timestamp changed.')
        print(f'Output: {out}')
if __name__=='__main__':
    try:main()
    except Exception as e:
        print(f'ERROR: {e}',file=sys.stderr);sys.exit(1)
