# Metrolist → Prism Music Transfer

Transfer Metrolist listening-history events into a Prism Music backup ZIP.

This is a one-time backup transformation. It does not sync the apps, alter either input file, or replace either application.

## Features

- Reads a Metrolist `song.db`, or a ZIP containing a SQLite database.
- Tested with Prism Music **1.8.9.5** and **1.9.0** backup formats.
- Preserves other files in the Prism archive and writes a new output archive.
- Uses only Python's standard library; no third-party packages are required.
- Validates the output ZIP and runs SQLite `PRAGMA integrity_check` before reporting success.
- Rejects unsafe ZIP paths, symbolic links, corrupt archives, unsupported metadata, and incompatible schemas.

## Compatibility

The implementation has been tested with Prism Music **1.8.9.5** and **1.9.0** (`com.prism.music`). These are the only Prism versions for which compatibility has been verified. Later versions may work, but compatibility is not guaranteed and has not been tested. It targets Python **3.9 or newer** and uses only standard-library modules.

Metrolist input must contain `event` and `song` tables with the fields described in [the technical details](docs/TECHNICAL_DETAILS.md). Prism input must contain `prism-backup.json` and `databases/prism.db` with the expected `songs` and `play_events` tables.

## Requirements and installation

Check Python first:

```text
# Windows
py --version

# macOS/Linux
python3 --version
```

No package installation is needed. Download `metrolist_prism_merge.py` from this repository for a command-line-only workflow, or use GitHub's **Code → Download ZIP** to get the complete documentation and tests. Developers can clone it:

```bash
git clone https://github.com/SerhanTurk/metrolist-prism-transfer.git
cd metrolist-prism-transfer
```

There is no GitHub Release at this time. The script and repository ZIP are the supported downloads.

## Safe transfer workflow

1. Make a fresh Prism Music backup and keep the original backup unchanged.
2. Export or copy the Metrolist database and keep the original database unchanged.
3. Run the converter to a new output filename.
4. Confirm the command finishes with `Final verification` having succeeded and inspect the output archive.
5. Restore the generated backup using Prism Music's normal backup-restore flow.
6. Keep the originals until you have confirmed the restored history.

Never publish or share your personal `song.db` or Prism backup ZIP. They contain listening history and may contain other private data.

### Create/export the Metrolist database

Use Metrolist's own backup/export feature to create a backup containing `song.db`, or copy the database from the app's documented data location while Metrolist is not writing to it. The exact Android file-picker path varies by device and Metrolist release. If you receive a Metrolist backup ZIP, you may pass that ZIP directly; the converter searches it for a `.db`, `.sqlite`, or `.sqlite3` member and prefers `song.db`.

Do not use a live database that is being modified, and do not delete the original after copying it.

### Create a Prism Music backup

In Prism Music 1.8.9.5 or 1.9.0, use the app's backup/export function to create a backup ZIP. Keep that ZIP in its original form. The converter checks `prism-backup.json` for `app: com.prism.music` and checks for `databases/prism.db`. Although later versions are not blocked solely by their version number, they have not been tested and are not guaranteed to work.

### Run the converter

macOS/Linux:

```bash
python3 metrolist_prism_merge.py song.db "Prism backup.zip" -o Prism_Merged_Backup.zip
```

Windows PowerShell:

```powershell
py metrolist_prism_merge.py song.db "Prism backup.zip" -o Prism_Merged_Backup.zip
```

The input can also be a Metrolist backup ZIP:

```bash
python3 metrolist_prism_merge.py "Metrolist backup.zip" "Prism backup.zip" -o Prism_Merged_Backup.zip
```

Options:

- `-o` / `--output`: required only when you want a name other than `Prism_Metrolist_Merged_Backup.zip`.
- `--limit N`: import at most `N` events; default is `20,000`. A negative value is rejected.

The output must not already exist. Choose a new filename rather than replacing an existing archive.

### Restore the generated backup

Verify that the output is a readable ZIP and contains `prism-backup.json` and `databases/prism.db`. Then use Prism Music's normal backup import/restore action to select the generated ZIP. The exact menu labels can change between app builds, so follow the restore flow provided by your installed Prism version. If Prism refuses the archive, retain the original backup and do not retry by overwriting it.

## Platform notes

- **Windows:** use `py` in the examples above. Quote paths containing spaces in PowerShell.
- **macOS:** use `python3`; grant Terminal access to files selected outside your home folder if macOS asks.
- **Linux:** use `python3`; a virtual environment is unnecessary because there are no third-party dependencies.
- **Android/Termux:** this may work in a verified Termux Python environment if both backup files are accessible to Termux storage. The workflow is not part of the tested compatibility claim; make copies and verify the resulting ZIP before restoring it.
- **iOS:** there is no native iOS support. Python running in an iOS environment does not make Prism or Metrolist backup access officially supported.

## Technical limitations

- Compatibility has been tested with Prism Music 1.8.9.5 and 1.9.0 only. Later versions are not guaranteed to work.
- Re-running the same import can insert duplicate play events. Import once into a given Prism backup unless you intentionally want another copy of the events.
- If a Metrolist event has multiple artists, only the first artist is written to Prism's `artistName`, `primaryArtist`, and one-element `artistsJson` value.
- `playedMs` comes from Metrolist's `playTime`, `play_time`, or `playedMs` event field when present; it is copied as a non-negative integer and is not inferred from the timestamp or duration.
- Each imported event gets Prism `source = "other"` and `excluded = 0`.
- The converter reads Metrolist `event` and `song`, plus optional `historysnapshot` title/artist/album fields. Other tables and fields are ignored.
- The `--limit` cap keeps the last N events after timestamp ordering; it is not a deduplication mechanism.
- This is a one-time backup conversion, not live synchronization.

## Troubleshooting / FAQ

**A later Prism version fails.** Compatibility has only been tested with 1.8.9.5 and 1.9.0. Later versions may introduce backup or database changes; do not assume they are supported.

**The Metrolist schema is missing required columns.** Export a supported Metrolist database containing `event` and `song` tables. Do not edit your personal database just to satisfy the converter.

**The output already exists.** Pick a new output path. The tool refuses to overwrite an existing archive for safety.

**The command imports zero events.** Check that event timestamps are parseable, song IDs are 11-character YouTube-style IDs, and the referenced songs exist in the `song` table.

**Can I use this to sync both apps?** No. It transforms one backup once; it does not monitor either application or provide live synchronization.

For bug reports, include the command, Python version, operating system, and the exact error message. Do not attach personal databases or backup ZIPs. First remove or anonymize private data and provide a minimal synthetic reproduction where possible.

## Credits and Disclaimer

This utility reads the source music-player/database format produced by [Metrolist](https://github.com/MetrolistGroup/Metrolist) and writes records into the backup/database format used by [Prism Music](https://github.com/Jeswanth-009/Prism-Music).

It is an independent, community-made migration utility. It is not affiliated with, endorsed by, or officially supported by Metrolist or Prism Music. It does not replace, modify, or redistribute either application. The code in this repository is independently written and does not copy or adapt upstream application source code. Metrolist and Prism Music retain their own names, code, licenses, and copyrights.

You are responsible for making and retaining your own backups, checking the output, and deciding whether to restore it. Use the tool at your own risk.

## License

This utility is licensed under the [MIT License](LICENSE). That license applies to this repository's independently written code only; it does not change the licenses of Metrolist, Prism Music, or any data processed by the tool.

## Development and tests

Run the synthetic test suite with:

```bash
python3 -m unittest discover -s tests -v
```

The tests create temporary SQLite databases and ZIP files; they do not use real listening history or personal backups.
