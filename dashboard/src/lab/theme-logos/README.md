# Lab/ThemeLogos

The app's mark in each built-in theme's colours (`marks.ts`, story
`Lab/ThemeLogos › Logo`). This is a proposal: Krzysztof would like a theme to
carry its app icon, the way an Android launcher lets you pick one. Themes
shipped on 2026-12-11 without it, so every theme keeps
`desktop/build/icon.svg`. The rest of the old `Lab/ColorSchemes` board became
the production themes (`src/theme/`) and `Dashboard/ThemeShowcase`.

## What macOS lets Electron change at runtime

Each claim is marked as tested or from the documentation.

**Tested** on 2026-12-11, in this repository's Electron (32.3.3, unpackaged,
darwin), with an offscreen probe:

- `app.dock.setIcon(image)` accepts a bundled PNG, and also a mark drawn at
  runtime: an offscreen page renders the SVG, and `capturePage()` returns a
  1024 px `NativeImage`. The app already calls it at every launch to give the
  dev build its yellow mark (`desktop/main.js`, `loadDesktopIcons`).
- `tray.setImage(image)` swaps the menu-bar icon at runtime, from a file or a
  drawn image.
- Not checked by eye: the probe ran headless, so nobody looked at the Dock.

**From the documentation, not tested here:**

- The Dock icon set at runtime lasts only while the app runs. A quit app, a
  Dock item pinned while it is not running, Launchpad and Spotlight all show
  the bundle's icon. So the shell has to apply the saved choice again at
  every launch, before the Dock shows it.
- Finder and /Applications read the bundle's `Contents/Resources/icon.icns`.
  That file sits inside the signed, notarized bundle, so changing it breaks
  the signature. The only runtime route is a Finder custom icon
  (`NSWorkspace setIcon:forFile:`, the same as pasting one in Get Info).
  Electron has no API for it, so it needs native code. It also writes an
  `Icon\r` file into the bundle, which is likely to fail `codesign --verify`.
  Not recommended.
- A themed tray icon would be coloured, so it can no longer be a template
  image, and macOS would stop adapting it to a light or dark menu bar. Keep
  the template tray.
- In macOS 26, the system's own icon appearances (dark, clear, tinted) apply
  to the bundle icon whatever the app does.

## What shipping it would take (about a day)

1. Render one PNG per built-in theme at build time from `marks.ts`, by
   extending `desktop/scripts/build-icons.cjs`, and pack them.
2. Add a preload call, `noisyShell.setAppIcon(themeId)`. The dashboard sends
   it when the selected theme's base changes; a Custom or a saved theme uses
   its base's mark. The shell validates the id, sets the Dock icon and stores
   the choice in its profile, like `zoom.json`. At launch,
   `loadDesktopIcons` reads that file before the first `setIcon`. The main
   process cannot read the page's localStorage.
3. The dev build keeps its yellow mark whatever the theme.
4. Say plainly in Settings that Finder, Launchpad and a pinned Dock icon keep
   the default mark while the app is closed.
5. Tests: the choice file in `icons.test.js`, and the release smoke check.
