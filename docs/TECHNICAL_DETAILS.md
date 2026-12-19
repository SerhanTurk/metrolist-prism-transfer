# Technical details

## Processing pipeline

1. The source is opened read-only. If it is a ZIP, the converter searches for a `.db`, `.sqlite`, or `.sqlite3` member, preferring `song.db`.
2. The source database is inspected for `event` and `song` tables. Event rows are ordered by their timestamp field. Only rows whose song ID matches an 11-character YouTube-style ID and whose song exists are considered.
3. Timestamps accept ISO-8601 strings and integer values commonly representing seconds, milliseconds, or microseconds. Values that cannot be parsed are skipped.
4. Titles come from optional `historysnapshot` rows first, then from the song table. Artist names also prefer snapshot data, but only the first artist is written. Album, duration, thumbnail, and play time are copied when recognized.
5. The Prism ZIP is checked with `ZipFile.testzip()`, its metadata is parsed, and the app/version must be exactly `com.prism.music` / `1.8.9.5`.
6. All archive members are extracted with path, duplicate-name, and symbolic-link checks. The converter opens `databases/prism.db`, inserts songs as needed, and inserts one `play_events` row per imported event inside a transaction.
7. SQLite WAL/SHM files are checkpointed and removed, the metadata timestamp is refreshed, and a new ZIP is written. Existing input files are never opened for writing.
8. The output ZIP is tested, the database is copied to a temporary verification file, and `PRAGMA integrity_check` plus the expected play-event count are checked.

## Field mapping

| Metrolist | Prism | Notes |
| --- | --- | --- |
| `song.id` / `songId` | `songs.id`, `play_events.songId` | Must match the 11-character ID pattern. |
| snapshot `title`, then song title/name | `songs.title` | Events without a title are skipped. |
| first snapshot/song artist | `artistName`, `primaryArtist`, one-element `artistsJson` | Multiple artists are not fully preserved. |
| snapshot/song album | `songs.albumTitle` | Empty values remain empty. |
| song duration fields | `songs.durationSec` | Invalid/missing values become zero. |
| song thumbnail fields | `songs.thumbnail` | Optional. |
| event timestamp / `playedAt` | `songs.lastPlayed`, `play_events.timestamp` | Converted to Unix milliseconds. |
| event `playTime`, `play_time`, or `playedMs` | `play_events.playedMs` | Copied as a non-negative integer; not inferred. |
| — | `play_events.source` | Always `other`. |
| — | `play_events.excluded` | Always `0`. |

Recognized source table/field aliases are intentionally narrow. The converter ignores all other Metrolist tables and fields, including unrelated user data.

## Safety and integrity

The converter refuses missing inputs, non-ZIP Prism inputs, unsupported Prism metadata, invalid schemas, negative limits, and existing output paths. ZIP member names are checked for absolute paths, traversal, Windows separators/drive prefixes, duplicate names, and symbolic links before extraction. It writes into a temporary directory, keeps the two input files unchanged, and removes temporary files automatically when the process exits.

The SQLite write is wrapped in `BEGIN IMMEDIATE` and committed only after all rows are prepared. The final output is not considered usable unless the ZIP passes its integrity test, `PRAGMA integrity_check` returns `ok`, and the play-event count increased by exactly the number of inserted events.

## Known behavior

The converter does not deduplicate events. Running it twice on the same source and already-merged backup inserts the same play events again. It is therefore intentionally a one-time import into a fresh Prism backup.

The implementation was designed and tested for Prism Music 1.8.9.5. Prism's internal schema or backup metadata may change in later releases; rejecting an unknown version is safer than guessing.

The utility is independently written. It uses no copied or adapted Metrolist or Prism Music source code. Upstream projects are credited for the formats being read and written, not as maintainers or endorsers of this repository.
