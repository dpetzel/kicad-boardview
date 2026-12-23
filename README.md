# kicad-boardview

Turns a KiCad board (`.kicad_pcb`) into a boardview for repair work:

* a **self-contained HTML viewer**: top/bottom sides, search, click a part for its details or a pad to highlight its
  net, copper, photo underlay, unidentified parts highlighted, [shareable deeplinks](#deeplinks). One file, works offline.
* an **OpenBoardView `.brd`** ("BRDOUT:" variant) for [OpenBoardView](https://github.com/OpenBoardView/OpenBoardView).

Made for reverse-engineered boards, where most of the board is a photo with some parts placed on it, and many pads
have no net in KiCad yet. Used by [pi5-boardview](https://github.com/dpetzel/pi5-boardview),
[pi4-boardview](https://github.com/dpetzel/pi4-boardview) and [pi400-boardview](https://github.com/dpetzel/pi400-boardview).

## Use it from a board repo (GitHub Pages)

1. Add `.github/workflows/boardview.yml`:

   ```yaml
   name: boardview
   on:
     push:
       branches: [main]
     pull_request:
     workflow_dispatch:
   concurrency:
     group: boardview-${{ github.ref }}
     cancel-in-progress: true
   jobs:
     boardview:
       uses: dpetzel/kicad-boardview/.github/workflows/boardview.yml@main
       permissions:
         contents: read
         pages: write
         id-token: write
   ```

2. In the repo's settings, set **Pages > Source** to **GitHub Actions**.
3. Optionally add a `boardview.toml` (below).

Every pull request builds the site and attaches it to the run as the `boardview` artifact. Every push to the default
branch also deploys it to Pages. Workflow inputs: `project-dir` (default `.`), `tool-ref` (default `main`),
`kicad-image` (default `kicad/kicad:10.0`), `deploy` (default `true`).

### Analytics (optional)

Sites have no tracking by default. To add Google Analytics to yours, set your measurement ID as an Actions variable in
the board repo, then rebuild:

```sh
gh variable set BOARDVIEW_GA_ID -R you/board --body G-XXXXXXXXXX
gh variable set BOARDVIEW_PRIVACY_URL -R you/board --body https://example.com/privacy   # linked from the same pages
gh workflow run boardview.yml -R you/board
```

Only the deployed pages get the tag: not the downloadable HTML, pull request previews or `export` output. Forks don't
inherit the variables. In the EEA, the UK and Switzerland the tag runs without cookies (consent mode, denied by default),
since the pages don't ask for consent. Clicks on the pages' `.brd` and HTML download links are sent as `file_download`
events; direct requests for the files can't be counted. For a local `site` build, set `BOARDVIEW_GA_ID` in the environment.

### Site layout

| Boards | Site |
|---|---|
| One | `<site>/` is the viewer; `<site>/<board>-boardview.html` (download) and `<site>/<board>.brd` |
| Several | `<site>/` lists them; `<site>/<id>/` is a board's viewer, with its download and `.brd` beside it. Each viewer has a switcher to the others |

On the site, each viewer's toolbar has a **Download .brd** link (left out of the downloadable HTML, which works on its own).

Each board also gets a `preview.svg`: a small line drawing (outline, part outlines, pads; bottom-side parts faint),
for link cards elsewhere. `<site>/preview.svg` is the only board's, or with several the first one's.

## boardview.toml

In the project root. Every key is optional.

```toml
title = "Raspberry Pi 4 Model B"        # viewer title (default: the board file name); with several boards "<title> <label>"
repo = "https://github.com/you/board"   # "corrections welcome" link in the disclaimer and on the landing page
photo = true                            # embed the reference photos
kicad_nets_only = false                 # true: don't derive nets from copper
intro = """HTML paragraph for the landing page (several boards only)."""

[notice]                                # the disclaimer dialog; leave the table out for none
maker = "Raspberry Pi Ltd"              # "not made, endorsed or checked by <maker>"
trademark = "Raspberry Pi"              # optional: '"<trademark>" is a trademark of <maker>; ...'

sources = "Net names come from the published <a href=\"https://...\">schematic</a>."   # optional HTML: say so if you used
                                        # official documents; replaces "not based on official schematics or layout files"

[[board]]                               # repeat per board; leave out to discover them (below)
pcb = "1.5/pi4_rev_1.5.kicad_pcb"
id = "1.5"                              # its folder on the site (needed with several boards)
label = "Rev 1.5"                       # default: "Rev <id>" when the id is a version number, else the id
name = "..."                            # viewer title for this board, instead of "<title> <label>"
```

Without `[[board]]` entries the boards are discovered: the one `.kicad_pcb` in the project root, else one per
revision folder (`1.4/`, `1.5/`, ...: a folder named like a version number, holding one `.kicad_pcb`).

## Deeplinks

The address bar follows what's selected, so the URL is always a link to the current view (or use **copy link** in the
info panel). Opening one switches to the right side, zooms to the part and highlights it:

| Hash | Opens |
|---|---|
| `#part=U3` | part U3 selected |
| `#part=U3&pad=5` | U3 selected, the net on its pad 5 highlighted |
| `#net=GND` | net GND highlighted |
| `#via=12.300,45.600` | the via at those board coordinates (mm) |

Switching revision keeps the hash; a part or net missing from that revision shows "not found".

## Known readings

`<board dir>/boardview/<board>-readings.csv` holds meter readings for the board. The viewer marks their pads, shows them
on the part and the net, and **show probes** points out where the red and black probes go. One row per reading:

| Column | What |
|---|---|
| `Point` | Plain name, e.g. `5 V rail` (searchable) |
| `Red`, `Black` | Probe pads as `REF.PAD` (`U3.5`), or `@x/y` in mm for the pad nearest that position, for parts without a unique reference. `Black` may be empty |
| `Mode`, `State` | Mode: `Diode`, `Ohm`, `Continuity`, `Capacitance` (or `Cap`), `VDC`, `VAC`, `Thermal` are shown as meter-dial icons with a tooltip; anything else as text. State: `off` or `powered` (shown as an unplugged / plugged-in icon), optionally followed by a note, e.g. `off, Q156 removed` |
| `Value` | With its unit, e.g. `5.19 V`. Empty on a `good` row: this reading is still needed |
| `Type` | `good` or `fault` |
| `Seen on` | Units it was measured on, separated by `;`. One is shown as "one unit only", two or more as "confirmed" |
| `Meaning` | Shown in the viewer |
| `Evidence` | Private working notes |

Only the *number* of units is exported: `Seen on` and `Evidence` stay out of the HTML (but not out of a public repo).
A row whose part or pad isn't on the board is skipped with a warning.

## Board conventions

* **Photos**: reference images embedded in the board, `Eco1.User` = top, `Eco2.User` = bottom. The bottom is shown
  mirrored (as seen with the board flipped), so place the bottom photo in KiCad as seen through the top. Photos are
  re-encoded as JPEG, 1800 px wide.
* **Nets**: KiCad's own pad nets are kept. Pads KiCad leaves without a net get one derived from what copper touches
  what (pads, track ends, vias, zone outlines, on the same side), named after the touching track or zone's net, else
  `NET_<n>`. Copper on two different KiCad nets is never merged. `kicad_nets_only` / `--kicad-nets-only` turns this off.
* **Outline**: `Edge.Cuts`. Else `<board dir>/boardview/outline.json` (`[[x, y], ...]` in mm) if it exists. Else
  the box around the parts and the photos.
* **Unidentified parts**: references ending in `**` or `?` (`REF**`, `R?`).
* **Test points**: single-pad `TP*` parts with a net are exported as `.brd` nails.
* **Part details**: footprint fields other than the standard ones (`Function`, `Part`, `Notes`, ...) are shown in the
  viewer, and so is `Datasheet` when it's a web link (local files are left out). Working fields are left out:
  `Evidence`, `Ref Source`, `KiLib_Generator` and `Sim.*`. A field whose value is a URL is shown as a link; for several, use `Source`, `Source2`, `Source3`, ...
* Pad-less footprints (outline-only placeholders) are shown in the viewer but left out of the `.brd`.

## Run it locally

It needs KiCad's `pcbnew` Python module: use the Python that comes with KiCad 10, or the Docker image.

```sh
python3 boardview.py site -C path/to/project               # the site, as CI builds it -> project/_site/
python3 boardview.py export path/to/board.kicad_pcb        # one board -> <board dir>/boardview/
python3 boardview.py export board.kicad_pcb -o out/ -o copy.html --no-photo
docker run --rm -v "$PWD":/w -w /w kicad/kicad:10.0 python3 /w/kicad-boardview/boardview.py site -C /w/project
```

On Windows: `"C:\Program Files\KiCad\10.0\bin\python.exe" boardview.py ...`. `export` writes to each `-o`: a directory
gets both files, an `.html` or `.brd` path gets just that file. It takes its settings from a `boardview.toml` next to
the board or one folder up; `--photo` / `--no-photo`, `--name` and `--kicad-nets-only` override them.
KiCad reads the last *saved* board, so save before building.

## Layout

| Path | What |
|---|---|
| `boardview.py` | Entry point (`site`, `export`) |
| `kicad_boardview/board.py` | Loads the board through pcbnew into plain data; derives nets |
| `kicad_boardview/readings.py` | Loads and checks the known readings |
| `kicad_boardview/html.py`, `template.html` | The HTML viewer and the data/disclaimer it's filled in with |
| `kicad_boardview/brd.py` | OpenBoardView `.brd` writer |
| `kicad_boardview/preview.py` | `preview.svg`, the line-drawing thumbnail |
| `kicad_boardview/site.py`, `index.html` | `boardview.toml`, the site build and the landing page |
| `.github/workflows/boardview.yml` | The reusable workflow |
| `.github/workflows/test.yml` | Builds real boards with every change |

## License

[MIT](LICENSE). The boards built with it have their own licenses.
