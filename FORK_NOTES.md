# DoodlebookRust — Fork Notes

Fork of WinRust that brings DoodlebookOS's Material 3 Expressive visual language to the native
Windows Rust + Win32 workspace. Only design specs and real authored assets from DoodlebookOS are
used; no Qt/KDE/Plasma/QML/systemd code is built or shipped, and WinRust's shell-safety logic is
untouched.

## Fork details

- Repository: <https://github.com/KharStar/WinRust-UI-Fork> (the older `KharStar/WinRust` URL redirects here)
- Branch: `main`, DoodlebookRust on top of upstream `HuhDept/WinRust` commit `96866154` (2026-12-26)
- Workflow: `.github/workflows/build.yml` (`build`) on `windows-latest`; runs on pushes to `main`, pull requests and manual `workflow_dispatch`
- Artifact: `WinRust-Doodlebook-<sha>` with `plugin-launcher.exe`, `reshell.exe`, `topbar.exe`, `FORK_NOTES.md`, `FORK_AUDIT.md`, fonts, wallpapers, cursors and the sample theme

## What changed

### Phase 1 — Audit
- `FORK_AUDIT.md`: DoodlebookOS artifact → WinRust symbol/asset map, palette/typography/geometry/
  contrast/cursor/icon specs, intentionally unsupported DoodlebookOS parts, safety invariants,
  phase plan and CI verification plan.

### Phase 2 — Style engine, palette, contrast, font
- `common/src/style/mod.rs`: appended `Style::DoodlebookLight` / `Style::DoodlebookDark`
  (`doodlebook-light` / `doodlebook-dark`), `ALL: [Style; 16]`, localized `title()` arms
  (incl. `tw:`), `is_doodlebook()`; `light()` true only for `DoodlebookLight`; exports the new
  contrast helpers and `doodle_face`; unit test for the new styles.
- `common/src/style/palette.rs`: `PALS: [Pal; 16]` with Doodlebook light/dark roles (Surface,
  Outline, PillButtonBg, Primary, TextPrimary, dim); `card()` dark card `#19191f`;
  `on_accent()` dark on-accent `#374062`; palette test.
- `common/src/style/contrast.rs` (new): pure DoodlebookOS top-bar luma sampling
  (`Region::{Left,Right}`, threshold 0.55), BMP reader (`BI_RGB` 24/32bpp, top-down/bottom-up),
  cached `%LOCALAPPDATA%\rs-shell\wallpaper.bmp` reader, WCAG 3:1 fallback helpers
  (`topbar_ink`, `ink_or_fallback`, `bar_ink`, `bar_dim_ink`, `contrast`), unit tests for
  threshold, contrast fallback, and synthetic BMPs in four formats.
- `common/src/style/fonts.rs`: `load_private_fonts()` loads `GoogleSansFlex.ttf` alongside
  `InterVariable.ttf` from exe dir / ancestor `assets/fonts` / cwd `assets/fonts`;
  `doodle_face()` selects Google Sans Flex when bundled/installed else `sans_face()`;
  `ui_face()` maps Doodlebook styles to `doodle_face()`.
- `common/src/icons.rs`: `look()` maps `DoodlebookLight → 8`, `DoodlebookDark → 9`; test
  checks all styles stay within 10 looks.

### Phase 3 — Reproducible asset pipeline
- `scripts/make-icons.mjs`: two Doodlebook `LOOKS` palettes appended; robust browser discovery
  (env override, Edge/Chrome, EdgeCore, both headless switches) with clear error output.
- `scripts/sync_doodlebook_assets.py` (new, stdlib only):
  - copies Google Sans Flex TTF + OFL from DoodlebookOS source into `assets/fonts/`;
  - copies real LIGHT/DARK wallpapers into `assets/wallpapers/doodlebook-{light,dark}.jpg`;
  - converts the 7 real Xcursor files into multi-size 32bpp Windows `.cur` files with straight
    alpha and hotspots, logging hotspots to `assets/cursors/hotspots.txt`;
  - generates the 96 missing window icons (16 modules × a/b/c × looks 8/9) by invoking
    `node scripts/make-icons.mjs` when needed (which also rewrites `app.rc` look markers);
  - `--verify` (CI asset gate), `--self-test` (synthetic Xcursor → CUR round-trip), `--source`.
- Committed assets: `assets/fonts/{GoogleSansFlex.ttf,OFL.txt}`,
  `assets/wallpapers/{doodlebook-light,doodlebook-dark}.jpg`,
  `assets/cursors/*.cur` (7) + `hotspots.txt`,
  `assets/icons/<16 modules>/{a,b,c}{8,9}.ico`, updated `app.rc` look lines for all 16 modules,
  `assets/themes/doodlebook.txt` (sample look lines in existing theme format).

### Phase 4 — Topbar / UI styling
- `plugins/topbar/src/geometry.rs`: `popup_rad()` (24 dp Doodlebook, else 16); Doodlebook in
  `floats()`, excluded from `floating_bar()`; `bar_h()` 52 dp horizontal Doodlebook; dock gap 10 dp;
  dock width default `max(40 %, 480)` with matching min width.
- `plugins/topbar/src/paint/surface.rs`: `bar_btn_rad()` 12 dp; `bar_compact_icon()` 34 dp.
- `plugins/topbar/src/paint/frosted.rs`: flat Material background branch for Doodlebook (flat fill,
  style backdrop hook, single hairline facing windows).
- `plugins/topbar/src/paint/doodle.rs` (new) + `paint/mod.rs`: `sys_pill`, `clock_pill`,
  `sys_ink`, `clock_ink`, `clock_dim_ink`; non-Doodlebook styles keep the existing drawing.
- `plugins/topbar/src/paint/bar.rs`: line-neutral substitutions to call the Doodlebook helpers for
  the system group pill, clock pill, adaptive ink on language/speaker/volume/battery/device glyphs
  and clock/date text (file stays at 299 code lines).
- `plugins/topbar/src/fly/{open,pos}.rs`, `plugins/topbar/src/placement/mod.rs`: popup corner
  radius uses `popup_rad()`; Doodlebook bar window gets a rounded region (44 dp radius).
- **ReShell safety files untouched** (`ReShell/src/watchdog.rs`, `saver.rs`, `main.rs`, etc.):
  ReShell inherits the new style through the shared `common` crate only.

### Phase 5 — CI-only verification
- `.github/workflows/build.yml`: `windows-latest`, triggers on `push` (main), `pull_request`,
  `workflow_dispatch`; Rust cache; Doodlebook asset `--verify`; `check-zh-tw.py`;
  `check-adr-lines.py`; release build via `scripts/build-all.ps1` (all plugins, root
  `plugin-launcher.exe`, `ReShell`/`reshell.exe`); `cargo check --workspace --locked` +
  `plugins/rust-search` check; executables presence check; WinTools link tests; clippy + tests
  (`scripts/check.ps1`); artifact bundle (root + ReShell exes, notes, audit, assets).

## How to build / verify

- **Do not compile locally on low-spec machines.** Push the fork to GitHub (or use the Actions
  "Run workflow" button for `build`) and download the `WinRust-Doodlebook-<sha>` artifact.
- Local non-Rust checks (safe):
  - `python -X utf8 scripts/sync_doodlebook_assets.py --verify`
  - `python -X utf8 scripts/sync_doodlebook_assets.py --self-test`
  - `python -X utf8 scripts/check-zh-tw.py`
  - `python -X utf8 scripts/check-adr-lines.py`
  - `node scripts/make-icons.mjs` (only rewrites `assets/icons/**` and `app.rc` look lines)
- To regenerate assets from a DoodlebookOS checkout:
  `python -X utf8 scripts/sync_doodlebook_assets.py --source <path to DoodlebookOS-main>`
  (or set `DOODLEBOOK_OS_DIR`). Existing identical files are left untouched; missing icons trigger
  `make-icons.mjs`.
- Runtime assets: keep `assets/fonts/GoogleSansFlex.ttf` next to the exe, in an ancestor
  `assets/fonts`, or in `cwd/assets/fonts` (or install it as `GoogleSansFlex.ttf` in
  `%LOCALAPPDATA%\Microsoft\Windows\Fonts`). Without it, Doodlebook styles fall back to the
  Windows sans face; without `%LOCALAPPDATA%\rs-shell\wallpaper.bmp`, adaptive ink falls back to
  the theme's text colour.
- Selecting the look: choose "Doodlebook Light" / "Doodlebook Dark" in Bar settings
  (`%ProgramData%\WinRust\style.txt` = `doodlebook-light` / `doodlebook-dark`).

## Verification status in this workspace

- `scripts/sync_doodlebook_assets.py --self-test`: passed locally.
- `scripts/sync_doodlebook_assets.py --verify`: passed locally (16 icon modules × 3 variants × 10
  looks, 7 cursors, fonts/wallpapers/hotspots present; rc look 8/9 markers verified).
- `node scripts/make-icons.mjs`: completed, rewrote icon set and rc markers.
- `scripts/check-adr-lines.py`: 0 files over the 300-line ceiling.
- `scripts/check-zh-tw.py`: 0 translation errors.
- Rust compilation (`cargo check` / `cargo build`), clippy, unit tests and executable packaging were **not** run locally
  (forbidden on the low-spec laptop) - they run in GitHub Actions `windows-latest` via
  `.github/workflows/build.yml`, triggered by pushing to `main` on the fork or by manual `workflow_dispatch`.

## Known limitations / follow-ups

- Adaptive contrast reads only the canonical `%LOCALAPPDATA%\rs-shell\wallpaper.bmp` produced by
  WinRust's own shell; other wallpaper sources fall back to the theme text colour until that file
  exists.
- Cursor `.cur` files are packaged under `assets/cursors/` with hotspots logged; hooking them into
  every WinRust window's `WM_SETCURSOR` was intentionally left out of this fork to avoid touching
  shell/window cursor handling.
- Doodlebook styles do not render Windows wallpaper glows/lattice (the `backdrop` hook is called but
  is a no-op for Doodlebook, matching the flat Material surface).
- List/panel internals of individual plugins (Explorer, Settings, etc.) adopt the look through the
  shared palette/font helpers; bespoke DoodlebookOS layouts for those apps are not re-implemented.
