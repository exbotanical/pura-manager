# pura-manager

pura-manager copies albums and playlists from a beets library onto the microSD card of
a Shanling M0 Pura. It changes only the copies: each copy gets the first beets genre as
its only genre tag, CMYK art becomes RGB, and art larger than 1000 px becomes a 1000 px
baseline JPEG. The audio stream is copied bit for bit. One playlist per genre lists
every card album that has the genre, because the player files each track under one
genre only.

The tool opens `library.db` read-only and never reads the beets config file. It writes
the card only after a y/N prompt, journals every file in a manifest on the card, and
never overwrites or deletes a file the manifest does not track.

## Install and update

On the machine that holds the beets library, install uv (`sudo pacman -S uv` on Arch),
then install the newest commit of the default branch on GitHub with:

```sh
uv tool install --python 3.14 git+https://github.com/exbotanical/pura-manager
```

The command installs `pura-manager` into `~/.local/bin` from a uv tool environment,
with the newest dependency versions that `pyproject.toml` allows. To update, run the
same command with `--reinstall`, which fetches the newest commit. When `~/.local/bin`
is not on `PATH`, `uv tool update-shell` adds it.

## Card handling

- Write the card through a card reader. Never write it through the player's USB
  storage mode.
- Mount the card in the desktop session; polkit denies mounting over ssh.
- When `doctor`, `status`, or `sync` reports a name that the card lists but Linux
  cannot open, unmount the card and run `sudo fsck.exfat -y <device>`. The player
  writes such names, and the tool never creates a name equal to one.
- After a sync, run System → Update Music on the player. After a sync that wrote a
  playlist, also run My Music → Playlists → ⋮ → Import; an import replaces the
  same-named playlists. The player stores imported playlists itself, so delete a
  playlist on the player when `sync` reports that it removed it.

## Configuration

`~/.config/pura-manager/config.toml` overrides the packaged defaults and must set the
card's filesystem UUID (`lsblk -o PATH,UUID`):

```toml
[card]
uuid = "9C33-6BBD"
```

`[device] model` selects the player; `shanling-m0-pura` is the default and the only
model. Everything specific to the player lives in that device: the playlist format,
the genre written to copies, the art modes it converts, the highest code point it
opens in a file name, and the steps printed after a sync. The device also supplies
the defaults marked "device" below; a key set in `config.toml` overrides them.

| Key                          | Default                                          | Meaning                                                                       |
| ---------------------------- | ------------------------------------------------ | ----------------------------------------------------------------------------- |
| `device.model`               | `shanling-m0-pura`                               | player model                                                                  |
| `library.database`           | `~/.local/share/beets/library.db`                | beets database, opened read-only                                              |
| `library.directory`          | `~/Music`                                        | beets `directory`; item paths are relative to it                              |
| `library.archive_subfolder`  | `music_archive`                                  | leading folder dropped from card paths                                        |
| `library.field_types`        | `{ missing = "int" }`                            | beets flexible field types (`int`, `float`, `bool`, `date`)                   |
| `library.manager_lock`       | `~/.local/state/beets-manager/mutate.lock`       | beets-manager's lock, held shared while reading                               |
| `card.uuid`                  | none                                             | exFAT UUID of the card, as `XXXX-XXXX`                                        |
| `card.music_root`            | `Music`                                          | card folder for audio and art                                                 |
| `card.playlist_dir`          | device: `_explaylist_data`                       | card folder that the player imports playlists from                            |
| `card.protect`               | `["System Volume Information", ".Trash-*"]`      | top-level globs that `prune-unmanaged` skips                                  |
| `card.write_chunk_bytes`     | `8388608`                                        | bytes written and flushed per step                                            |
| `card.managed_file_warning`  | device: `20000`                                  | managed file count above which `status` warns                                 |
| `playlists.source_dir`       | `~/.local/share/pura-manager/playlists`          | playlist TOML files                                                           |
| `playlists.genre_min_albums` | `1`                                              | card albums a genre needs for a playlist                                      |
| `playlists.genre_name`       | `Genre - {genre}`                                | genre playlist name                                                           |
| `transform.art_max_px`       | device: `1000`                                   | longest side of art on the card                                               |
| `transform.art_jpeg_quality` | `90`                                             | JPEG quality of converted art                                                 |
| `names.replace`              | the beets replacements; device: the quarter note | text replaced in every card path component                                    |
| `resources.workers`          | `0`                                              | staging threads; `0` means one per physical core                              |
| `resources.nice`             | `19`                                             | process niceness                                                              |
| `resources.io_class`         | `idle`                                           | I/O class: `none`, `best-effort`, or `idle`                                   |
| `logging.level`              | `INFO`                                           | log level                                                                     |
| `logging.max_bytes`          | `5242880`                                        | log size before rotation                                                      |
| `logging.backup_count`       | `5`                                              | rotated logs kept                                                             |
| `output.heartbeat_seconds`   | `10`                                             | progress line interval when stderr is not a terminal that can move its cursor |

`resources.nice` must be at least the niceness at which pura-manager starts,
because a process without CAP_SYS_NICE can only raise its niceness; a lower value
stops the command with a configuration error and exit code 2.

## Card names

Each card path component (folders, audio, art, and playlist files) is the library
name with `names.replace` applied, longest key first, and then normalised to NFC.
The defaults are the beets path replacements, which map `\ : ? " * < > | /` to their
fullwidth forms, and the M0 Pura device's mapping of the musical quarter note
(U+1D158 U+1D165 decomposed, or U+1D15F composed) to `♩` (U+2669). The player lists a name that
contains a character above U+FFFF but reports that the file does not exist;
fullwidth characters, which are in the Basic Multilingual Plane, display and play.
`status` and `sync` block on any name that still contains such a character, name the
code point, and ask for a `names.replace` entry. A changed replacement renames the
copies on the next sync. The tags inside the copies keep the original text.

A name is also rejected for a forbidden exFAT character, a leading space, a trailing
dot or space, or more than 255 UTF-16 units including the `.pura-manager.partial`
suffix used while writing.

## Selection rules

`select` edits `~/.local/share/pura-manager/rules.toml`, which may also be edited by
hand. The selection is the albums that include rules match, minus the albums that
exclude rules match. An `artist` or `album` rule, and a playlist entry's `artist`,
`title`, and `album`, match the whole field value exactly, case included.

```toml
schema = 1

[[rule]]
kind = "artist"          # artist | album | path | query
artist = "Steve Reich"

[[rule]]
kind = "query"
query = "genres:Jungle"
exclude = true
```

## Playlists

Each `*.toml` file in the playlist directory is one playlist. Every entry must match
exactly one library item; a track outside the selected albums is copied alone.

```toml
name = "Late Night"
description = "Optional text"

[[track]]
artist = "Steve Reich"
title = "Music for 18 Musicians: Pulses"
album = "Music for 18 Musicians"   # optional

[[track]]
query = "mb_trackid:…"
```

## Commands

```sh
pura-manager select add --artist "Steve Reich"     # also --album, --path, --query, --exclude, --dry-run
pura-manager select remove --artist "Steve Reich"
pura-manager select list
pura-manager playlist check
pura-manager playlist list
pura-manager status                                # what a sync would do
pura-manager sync                                  # --dry-run prints the plan only
pura-manager verify                                # re-hashes the card files
pura-manager prune-unmanaged --dry-run
pura-manager doctor
pura-manager eject
```

The global options `--config PATH`, `-v`, and `-q` go before the command.

## Files

- Log: `~/.local/state/pura-manager/log/pura-manager.log`, rotated.
- Card lock: `~/.local/state/pura-manager/card-<uuid>.lock`.
- Staging: `~/.cache/pura-manager/staging/<uuid>/`.
- Manifest and journal: `.pura-manager/manifest.json` and `.pura-manager/journal.jsonl`
  on the card.

## Exit codes

`0` success, `1` failure, including an unexpected error, which is logged with its
traceback, `2` usage or config error, `130` interrupted by SIGINT, `143` terminated by
SIGTERM.

## Development

```sh
uv sync --locked
uv run pre-commit install      # git hooks, once per clone
scripts/check.bash             # runtime source, lock, format, lint, types, imports, tests
scripts/make_fixtures.bash     # regenerates tests/fixtures/audio with ffmpeg
```

Before each commit, the hooks of `.pre-commit-config.yaml` end each text file with
one newline, remove trailing whitespace, and run `uv lock`, `ruff check --fix`,
`ruff format`, `tombi format` and `tombi lint` on TOML files, `yamllint` on YAML
files, `mdformat` on Markdown files, and `lint-imports`; a hook that changes a file
stops the commit so that the change can be staged. The commit-msg hook rejects a
message that breaks the Conventional Commits rules of
`@commitlint/config-conventional`, which `[tool.commitizen]` in `pyproject.toml`
encodes. GitHub Actions runs `scripts/check.bash` on each push to `master` and on
each pull request against `master`. A second job runs every hook on every file
and, on a pull request that Dependabot did not open, applies the commit-msg rules
to each commit of the pull request.

Each week, Dependabot opens one pull request that updates the actions, the hook
revisions, the uv dependencies, and `uv.lock`. The `ruff-pre-commit` hook revision
names the version of the `ruff==` pin of the dev group, and the pull request moves
both together when both releases are published. The `uv-pre-commit` revision
names the uv version of each setup-uv step, which Dependabot does not update; a
pull request that moves that revision must set the same version in the workflow.
