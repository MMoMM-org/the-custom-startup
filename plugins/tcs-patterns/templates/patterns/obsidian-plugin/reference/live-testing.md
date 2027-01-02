# Live Testing: Real Obsidian

Load this file when building live tests or documentation images for a plugin. `testing-patterns.md`
§ Live Tests covers the discipline: a separate live config, and tests that restore their own
changes. This file covers the build. Start from the npm package
[`obsidian-e2e`](https://www.npmjs.com/package/obsidian-e2e): it starts a real Obsidian on a
throw-away vault and profile and gives Vitest fixtures for it. Add a thin launcher for what the
package lacks (§3), one shared test setup (§5), and, where the UI was approved as a mockup, a
mockup registry (§2) and a verified screenshot matrix (§6).

> **Proven on:** the launcher and the test setup, with `obsidian-e2e` 0.19.3 in
> [MMoMM-org/obsidian-orbital](https://github.com/MMoMM-org/obsidian-orbital) (MIT, pull
> requests 84 and 85), on macOS and in a Linux container. The mockup registry and the screenshot
> matrix, in an earlier plugin with a harness of its own, on Obsidian 1.15.0 / Electron 43.8 /
> Chromium 150 on macOS. The file layout in §9 is a starting structure, not a requirement.

API facts found the same way, which apply to plugin code and not only to tests, live in
`obsidian-api.md` and `ui-conventions.md`. §7 lists them.

---

## 1. The Idea

The UI is approved as a clickable HTML mockup first. The mockup holds a machine-readable registry
of every screen and state, each tagged with the acceptance criteria it covers. Unit tests run
against a behavioural fake of Obsidian. A small set of live tests starts the **real** Obsidian on
a throw-away vault and profile and drives it. An opt-in screenshot run brings real Obsidian into
every registry state and captures it, complete enough for a side-by-side review against the
mockup and for user documentation. `npm run live:open` starts the same throw-away Obsidian for
inspection by hand.

Live runs happen on a Mac with Obsidian installed, or in a Linux container with Obsidian in the
image, a virtual display (Xvfb) and no network. On Linux the window is on a private display, so
nothing takes the focus; make documentation images there, because font and window frame are the
same on every run. Whoever reviews a run reads the logs **and looks at the images**.

## 2. Mockup First

- One self-contained `mockups/index.html`. It imitates Obsidian's look with CSS tokens for light
  and dark, and has a sidebar of screens and state tabs.
- A registry inside the HTML is parsed by the tests, so the mockup stays the single source of
  truth:
  ```js
  const SCREENS = [
    { g: "Forms", id: "item", name: "New item", file: "src/ui/forms/…", render: item,
      states: [["empty", "Empty", ["AC-2.1", "AC-2.4"]], ["filled", "Filled", ["AC-3.2"]]],
      notes: ["…"] },
  ];
  ```
- `test/obsidian/mockups.ts` parses `SCREENS` with regexes (`parseMockupScreens`). A unit test
  checks that `SCENARIOS` plus `UNREACHABLE` cover the registry **exactly**. A new mockup state
  fails the build until it is captured or declared unreachable with a reason.
- Spec drift goes back into the mockup, with a decision row in the spec, so the mockup always
  shows what ships. Example: Obsidian renders a SuggestModal without a title, so the mockup's
  picker heading was dropped.
- A mockup state with a data mix (for example item statuses default / update available /
  modified / missing) needs a scenario that **creates that mix with real data**, through the
  plugin's own services. Check the mix in the DOM, so the scenario fails instead of capturing
  "all missing".

## 3. Launching Real Obsidian

### What `obsidian-e2e` does

- **Isolation:** each checkout gets its own vault (`.obsidian-e2e-vaults/` in the checkout),
  `HOME`, profile and CLI socket. Your own vaults and your running Obsidian are not touched. It
  refuses an Obsidian older than the manifest's `minAppVersion`.
- **Commands:** `obsidian-e2e start` starts the instance, reloads the plugin and checks it;
  `stop` ends it and deletes its profile; `run` sends a command to the instance's CLI.
- **Vitest:** `createPluginTest` (from `obsidian-e2e/vitest`) gives each test the app, the vault
  and the plugin, seeds notes and plugin data, and restores them afterwards.
- **Failures:** with `captureOnFailure: true` each failed test leaves a folder with a
  screenshot, the DOM, the console and the runtime errors.
- **Linux:** when `$DISPLAY` is unset, it starts Obsidian on a private Xvfb display. It needs
  Obsidian from the `.deb` or the tarball (not Flatpak or Snap) and `Xvfb` on `PATH`.
- **macOS:** Obsidian has no headless mode. Under CI or a coding agent `start` refuses to open a
  window unless `OBSIDIAN_E2E_ALLOW_GUI=1` is set, so a session on a Mac asks the user first.

Pin it with an **exact version** (`"obsidian-e2e": "0.19.3"`, no caret). Minor versions change
defaults (0.19.0 removed every time limit), and the test setup in §5 reaches one of its
internals.

### What the launcher adds

One entry, `scripts/obsidian-live.mjs`, with three commands: `test` (the live tests), `open`
(§4) and `shots` (§6). The npm scripts are `live:test`, `live:open` and `live:shots`.

- **Build first, every command,** so no run shows an older build. Tell the build, for example
  with an environment variable, not to copy its output into the repo's dev vault: that vault
  may be open in the user's Obsidian.
- **Find Obsidian:** `OBSIDIAN_APP`, else the platform's default path. Name the Obsidian CLI
  explicitly (`OBSIDIAN_CLI`, else `obsidian-cli` next to the executable), never from `PATH`:
  the `.deb` links `/usr/bin/obsidian` to the app itself, which starts a second app. On macOS
  pass both as flags, since `obsidian-e2e` does not read `OBSIDIAN_APP` there.
- **Start,** with a limit: `obsidian-e2e start --timeout <ms> --print-env`. Pass the four
  variables it prints to Vitest: `OBSIDIAN_BIN`, `OBSIDIAN_E2E_VAULT`, `OBSIDIAN_E2E_VAULT_PATH`,
  `OBSIDIAN_E2E_OBSIDIAN_HOME`. The test setup refuses to run without them: otherwise
  `obsidian-e2e` takes the Obsidian it finds, which is the user's own with the user's vaults.
- **Ready probe:** in `obsidian-e2e.config.mjs`, wait for the page
  (`app.workspace.layoutReady`), not for the plugin. A plugin that does not load must still reach
  the tests, because they show why.
- **Exit codes of their own:** 0 done, 1 failed, 2 wrong call, **3 no Obsidian found, nothing
  was run**. Never exit 0 without Obsidian: an agent reads 0 as "tested".
- **Language:** start Obsidian in English on every machine, then check the language in the page.
  On Linux `LANGUAGE=en` is enough. macOS ignores it: pass `-AppleLanguages (en)`, which also
  turns the dates to English. Obsidian's own language setting does not change the dates.
- **Clean up in every case,** also after Ctrl-C:
  - Run each child in a process group of its own, so Ctrl-C reaches the launcher, which ends
    what runs, runs `obsidian-e2e stop` and then ends by the same signal.
  - End Obsidian first and alone. If one of its helpers ends before it, Chromium aborts (on
    macOS with a crash dialog).
  - Point Chromium's temporary files into a folder of the run. It leaves a `scoped_dir…` for
    every start when Obsidian is killed; on macOS it goes by a variable of its own, not `TMPDIR`.
  - Keep the log of a failed start: `obsidian-e2e` deletes it together with the profile.
- **One Obsidian at a time:** `vitest.obsidian.config.ts` includes `test/obsidian/**` only, with
  `fileParallelism: false` and `maxWorkers: 1`. All tests of a run share one Obsidian and one
  vault, in file order. The unit config excludes `test/obsidian/**`.
- **Version pinning:**
  - A fresh profile runs the version **bundled with the installer**; an `obsidian-x.y.z.asar` in
    the profile only upgrades (§7).
  - Make `minAppVersion` equal to the version you actually test.
  - A script that fetches an asar: https only, a GitHub host allowlist checked on every redirect
    hop, timeouts, size caps.
- **Opt-in runs:** perf runs only on the user's go. They are indicators, never a gate.

### What stays per plugin

Neither the package nor the launcher covers these:

- the phone layout (`app.emulateMobile(true)`, §6);
- IME input, and a real Cmd+Enter on macOS (§7): a manual device check;
- the comparison with the mockup (§2, §6).

## 4. Inspect by Hand: `live:open`

```
npm run live:open            # a copy of the test vault, with the built plugin
npm run live:open -- --empty # an empty vault → the plugin's first-run dialog
```

- It launches exactly like the tests: throw-away profile, the built plugin, English.
- It stays open until the window is closed or Ctrl-C, then cleans up.
- Use it when a screenshot looks wrong, **before** fixing anything. In an earlier plugin a
  suspected settings layout bug was Obsidian's own layout when checked by hand (see
  `ui-conventions.md` § `SettingGroup`).

## 5. Test Setup and Page Code

- **Import `test` from `test/obsidian/setup.ts`, never from `vitest`.** The setup builds on
  `createPluginTest({ ...resolveObsidianEnvOptions(), pluginId, timeoutMs, captureOnFailure: true, artifactsDir })`
  and adds an automatic fixture that runs before every test:
  - it logs a first line naming the test, so the console of a failed test starts with it;
  - `app.vault.setConfig("nativeMenus", false)`: otherwise the menus on macOS are outside the
    page, and no test or image sees them;
  - it closes the settings an earlier test may have left open.
- **Console of a failed test:** `obsidian-e2e` 0.19.3 listens from inside an eval, and Obsidian
  restores `console.log`, `warn` and `error` when the eval ends, so the plugin's messages are
  missing. Listen from outside an eval (a `setTimeout` in the page) and write into the same
  list. That list is an internal of this version: wait for the first line in every test, so an
  update of the package that moves it fails loudly.
- **`inObsidian(obsidian, body)`** runs the body of an async function in the page and returns its
  result. An error fails the test and is reported in the page too (`window.reportError`). Before
  returning it waits two `requestAnimationFrame`s, capped at 1 s, because a picture taken before
  the next frame shows the page as it was.
- **`openSettings(obsidian, tabId)`** sets `settingsPopoutWindow` to `false` first, so the settings
  are a dialog in the captured page and not a window of their own.
- **Values put into page code:** `JSON.stringify` alone is not enough. Also escape `<`, `>`,
  U+2028 and U+2029, or CodeQL reports "Improper code sanitization". Use one helper for every
  value.
- **Regex escapes inside template literals:** `split(/\s+/)` in a plain `` `…` `` reaches the
  page as `/s+/` and splits on the letter "s". Use `String.raw` or write `\\s`, and prove it with
  a jsdom unit test of the snippet.
- **A new vault starts the plugin before Obsidian has resolved the links.** A plugin that reads
  links at start sees too few. Wait for `app.metadataCache` to finish resolving, then disable
  and enable the plugin once.
- **Wait on something unique.** "Settings rows exist" is true for every settings tab. Wait for
  your own tab, for example your header class or the active nav item name, and share that one
  predicate.
- **Wait for a condition, never for a time.** Settings saves and the like are asynchronous; poll.
  A rename test that read `data.json` once flaked in 1 of 6 runs.
- Log **which strategy worked** when there are fallbacks. Delete the unused ones once the log
  proves them unnecessary.
- What a mock can show belongs in a unit test. A live test checks what only a real Obsidian
  shows: the drawn page, the load, the saved settings.

## 6. Screenshot Run

`obsidian-e2e/capture` has the capture functions (`prepareCapture`, `captureScreenshot`). What
follows is what a verified image needs on top.

- One shot or `it` per registry state. The title carries the `screen:state` key and its AC ids,
  so traceability counts it.
- **Devices:**
  - Desktop: a fixed window size with an override (`WIDTHxHEIGHT`), at DPR 2 for documentation.
  - Phone: `app.emulateMobile(true)` plus 390×844 at DPR 2.
- **Image size:** a window on macOS cannot be larger than the screen. For a tall image set the
  page's size with `Emulation.setDeviceMetricsOverride` on its CDP target, not the window's.
- **Capture the right window.** Desktop settings can have their own window (`obsidian-api.md`
  § Misc API Gotchas). Prefer `settingsPopoutWindow: false` (§5). Otherwise mark that window's
  `<html>` (`data-capture=<token>`), find its CDP page target from `/json/list`, and capture
  there. Fail when the window cannot be found.
- **Full content, no blank bands:**
  - Measure where the content **really ends**: the bottom of the last laid-out element with its
    own text, media or form control, or with a background or border. Exclude CodeMirror and
    preview structure such as gutters and sizers.
  - Do **not** use `scrollHeight` (§7).
  - For `.cm-scroller` and `.markdown-preview-view` also take the sizer height minus its bottom
    padding, because virtualised lines are not in the DOM.
  - Grow the viewport height to fit. Reset it in `finally` after the capture.
  - Cap at Chromium's limit of about **16000 device px**. Beyond that, scroll the overflowing
    scroller and capture tiles (`-p2.png`, …), or fail. Never truncate silently.
  - Judge "cut off" without a margin (`content > client + 1`). A margin turns flush content into
    false failures.
  - **Wait for animations before measuring:** up to about 2 s, until no finite animation runs.
    Ignore infinite ones such as cursor blink or spinners.
  - **Measure only visible content:** skip elements entirely outside the scroller's horizontal
    box, and hidden or transparent ones (`checkVisibility({ visibilityProperty, opacityProperty })`).
  - **Clip to inner scrolling panes.** Cap each element's bottom at every ancestor with
    `overflow-y` other than `visible` between it and the measured scroller. Report a list that
    still scrolls inside the image, with the pixels it hides.
  - The failure message names the element (`div.modal overflows by N px …`).
- **Themes:**
  - `app.changeTheme("moonstone" | "obsidian")` plus body classes, then wait until the class and
    the computed background luminance are stable.
  - That is still not enough (§7): check the PNG's mean brightness on a row×column **grid**. A
    flat index step aliases with the width.
  - Measured: light 221–255, dark ≤ 47. Thresholds: dark < 110, light > 140.
  - Retake up to 3 times, else fail with the measured value and write no image.
- **Scenes:**
  - One async function per state. Every change registers its undo **before** making it.
  - The undo stack drains in reverse **even when the scene threw**. What was on screen is still
    captured.
  - Do not change theme, language or font inside a scene: make them options of the shot.
  - Remove what lies on the region, such as a notice the plugin shows at its start.
- `UNREACHABLE` lists states that would need app-wide patches, each with a reason. Allow
  device-scoped keys (`<screen>:hover@mobile`: phones have no hover).
- Before each scene close what is open, in order: close buttons; Escape, sent from inside a
  prompt's input; a `.modal-bg` click. Then **verify nothing is left** and otherwise throw with
  the names. One leak fails once instead of poisoning every later capture.
- A failed shot keeps its old image and writes its reason next to a picture of the window; the
  other shots are still made. Record per capture what was measured (size, tiles, brightness,
  attempts) and use it to watch the margins.

## 7. Harness Gotchas

None of these showed up against the fake.

| Symptom | Cause | Fix |
|---|---|---|
| CDP cannot deliver Cmd+Enter on macOS | Chromium/Electron limitation | Also dispatch the keydown on the focused element. A real Cmd+Enter with an IME stays a manual device check |
| `Browser.getWindowForTarget` "wasn't found" | Electron does not expose the Browser domain on page sessions | Size the page with `Emulation.setDeviceMetricsOverride` (§6) |
| Settings search typed, but the page stayed on "General" | Search shows a result list; a setting appears only after its result is clicked | `el.click()` on `.setting-search-result-item`, ranked: plugin group → exact → prefix |
| Some "dark" captures were light | `changeTheme` is asynchronous; a late light switch wins, and DOM checks can pass on a stale frame | Verify the PNG pixels and retake (§6 Themes) |
| Captures cut off, or with blank bands | Fixed viewport; `scrollHeight` includes Obsidian's scroll-past-end padding, which grows with the viewport | Fit to the measured content, cap at the device-px limit, then tile (§6) |
| Settings sub-page captured with a huge blank band (a short page came out 4263 px tall) | The sub-page slides in sideways; the main list is still laid out beside it mid-animation | Wait for finite animations; skip content outside the scroller's horizontal box |
| A dialog with a scrolling diff pane "overflows" | Lines inside an inner `overflow: auto` pane were measured at their real position | Clip measured bottoms at inner clipping ancestors |
| Hover preview times out on the phone | Phones have no hover | Mark the state unreachable on mobile only |
| A 1.10 installer plus a 1.15 asar still ran 1.10 | The asar only upgrades the app the installer bundles | Use an installer that bundles the target version |
| No test or image sees a menu on macOS | Native menus are outside the page | `app.vault.setConfig("nativeMenus", false)` before each test (§5) |
| A plugin that reads links at start sees too few in a new vault | It starts before `metadataCache` has resolved the links | Wait for the cache, then disable and enable the plugin (§5) |
| The UI is English but the dates are not (macOS) | Obsidian's language setting does not change the dates | Launch with `-AppleLanguages (en)` (§3) |
| A tall image comes out at screen height (macOS) | A window cannot be larger than the screen | Size the page, not the window (§6) |
| The plugin's console messages are missing from a failed test | `obsidian-e2e` 0.19.3 listens inside an eval; Obsidian restores the console when it ends | Listen from outside an eval (§5) |
| CodeQL: "Improper code sanitization" on page code | `JSON.stringify` leaves `<`, `>`, U+2028, U+2029 | Escape them too, in one helper (§5) |
| `obsidian-e2e stop` never returns in a container; about six defunct processes per run | Claude Code as process 1 of the container does not collect ended processes, so they stay in the process table | End the wait yourself once nothing of the run has been alive for a second |
| A second Obsidian starts during a reload | `obsidian-e2e run` starts one when the first does not answer | Ask the page through Obsidian's own CLI |

Plugin-side facts found in the same runs, each in one place:

- Mod+Enter in a view consumed by the keymap → `obsidian-api.md` § Common Anti-Patterns (`Scope` row)
- Index never "ready" on a warm metadata cache → `obsidian-api.md` § Lifecycle Subtleties
- SuggestModal is a `.prompt`, not a `.modal` → `obsidian-api.md` § Notices and Modals
- Desktop settings open in their own window → `obsidian-api.md` § Misc API Gotchas
- Re-running post-processors in Reading view → `obsidian-api.md` § Misc API Gotchas
- `a.internal-link` delegation and syntax-node names in CM6 → `obsidian-api.md` § CodeMirror 6 Extensions
- Empty gap left of the settings at wide widths → `ui-conventions.md` § `SettingGroup`

## 8. Lessons From the Runs

- **"N passed" says nothing about the images.** A run reported 178 passed while the images
  showed a leaked picker over every capture, settings from the wrong window, light images named
  dark, cut-off forms and blank bands. Look at the screenshots on every run: scan every
  `*-dark.png` for brightness, and read the manifest's viewport and tile data.
- **Refuse instead of writing a wrong image.** Every measurement check that fails loudly (theme
  brightness, leftover modals, cut-off content, missing window) turned a silently bad image into
  a visible failure. Keep them.
- **Check by hand before fixing.** When a screenshot looks like a bug, open it with `live:open`
  first. The suspected settings bug was Obsidian's own layout.
- **Expect each measurement fix to expose the next case.** It took about 12 runs on the host:
  leaked prompt, wrong window, theme race, cut-off images, blank bands, screen size, window
  placement, a data-mix state, a sub-page mid-slide, inner scroll panes.
- **Fixes are test-only** unless a real plugin bug is proven. A production bug found live (the
  keymap scope, the warm-cache start) gets a regression test against the fake and a gotcha entry.
- **When someone else runs Obsidian,** hand over one complete command per run, for example
  `npm run live:shots`, and read the log files and images yourself afterwards. The person
  running it only needs to say it finished.

## 9. File Map

```
scripts/obsidian-live.mjs   entry: test | open | shots; exit codes 0 / 1 / 2 / 3
scripts/obsidian-live/      its parts: call, repo (find Obsidian, build), start, tests,
                            window, processes, shots, region, image, … (pure parts unit-tested)
obsidian-e2e.config.mjs     pluginId, pluginArtifacts, readyProbe (the page, not the plugin)
vitest.obsidian.config.ts   test/obsidian/**, fileParallelism: false, maxWorkers: 1
vitest.config.ts            unit tests; excludes test/obsidian/**
test/obsidian/
  setup.ts                  the shared test, inObsidian, openSettings (§5)
  *.test.ts                 behaviour in real Obsidian (load, settings page, saved setting, …)
  shots.mjs                 the documentation images: name, region, theme, language, scene
  mockups.ts scenarios.ts   with a mockup: parse SCREENS, SCENARIOS + UNREACHABLE (§2)
.gitignore                  .obsidian-live/, .obsidian-e2e-vaults/, the failure folders
docs/development.md         commands, exit codes, where the evidence of a failure is
test/CLAUDE.md              rules for agents: run in a container, ask first on a Mac
```

A worked example is [MMoMM-org/obsidian-orbital](https://github.com/MMoMM-org/obsidian-orbital):
pull request 84 adds the launcher, pull request 85 the test setup, five live tests and the
documentation images. Take the launcher's files together, not some of them: they call each other.
