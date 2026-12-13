---
title: UI audit
---

# PlumbGate UI audit

This audit compares PlumbGate on `feat/plumbcheck-parity` ("before") with its move to the shared
Plumbnote design system on `design/plumbnote-design-system` ("after"). It follows the recipe in
`plumbnote-common/docs/ROLLOUT.md` and the PlumbCenter redesign.

## Method

- Every screen was rendered by the real app (PySide6 6.12, Windows 11, offscreen platform) and saved
  with `QWidget.grab()` by `scripts/capture_screens.py`. The data folder was a neutral
  `C:\plumbgate-demo\before` or `\after` holding a demo policy, three approval requests (one already approved) and three
  audit events. No real data was used.
- The same script ran against the old code and the new. Each page was captured in dark and light at
  1280x800, and the Approval Queue also at 900x600 (the window's minimum is 1000x640, so that capture
  shows the clipped minimum). Extra captures cover the empty data folder and the `?` guide.
- A curated set is in [`design/before`](design/before) and [`design/after`](design/after).
- Not audited: native file dialogs, confirmation dialogs and the command palette's popup. The capture
  rig cannot open modal dialogs headless.

## Findings before, and what changed

| # | Finding (before) | Severity | Change (after) |
|---|---|---|---|
| 1 | Two accents compete. Teal marks the active nav item and the selection, and a separate green marks Save, Approve and the template button. Neither matches PlumbGate's amber tile in PlumbCenter. | High | One accent, PlumbGate's amber (`#fcd34d` dark, `#975a06` light), from `plumbnote_common.design`. It is used only for the one primary action on a screen, the current nav item, focus and the selected tab. |
| 2 | Empty Approval Queue: an empty table with headers, a hint pinned under it, and a detail form full of dashes with a green "low" risk chip for no request. | High | A centred empty state (inbox icon, "Nothing waiting for review", one line of help). The table and the detail form are hidden until there is a request. |
| 3 | Fonts depend on the machine: the stylesheet asked for `"Segoe UI", "Helvetica Neue", sans-serif` and Cascadia Mono or Consolas. A fallback list makes Qt scan the installed fonts. | Medium | Bundled Inter and JetBrains Mono (SIL OFL) from `plumbnote-common`, and the stylesheet names one family each. |
| 4 | Status colours were hard-coded per widget: decision combos used inline `setStyleSheet`, test results were solid green or red rows with white text, and batch decisions had their own three colours. | Medium | All come from the palette: soft tint with coloured text, and no colour is set inline any more. Every text and background pair passes WCAG AA (`plumbnote-common` tests this). |
| 5 | Risk chips: "low" was green, which reads as approval. | Medium | Low is neutral, medium is warning, high is danger. Red only means something is wrong now. |
| 6 | Sidebar icons were hand-drawn with `QPainter`. | Low | Lucide icons (ISC): scroll-text, inbox, list-checks, settings. They are muted, and the current page's icon takes the accent. |
| 7 | Type scale was ad hoc: 15 px page titles, 18 px brand, 11 px tag. | Low | The shared scale: 18 px page titles, 13 px body, 12 px small, 11 px caption. |
| 8 | Section headers in tables were centred while their cells were left-aligned. Narrow columns cut "refund_order". | Low | Headers are left-aligned. Rows are 36 px so the decision and expect combos fit, and the Action column is wider. |
| 9 | The `?` guide outlined widgets in hot pink (`#ff3ea5`), outside any palette. Its title was bold text with the page name glued on. | Low | The outline is a 2 px accent border with rounded corners. The dialog shows the page as a muted line above a subhead title, and has a primary Next button and a quiet Back button. |
| 10 | Disabled primary and danger buttons were drawn in their own grey. | Low | Disabled buttons of every variant share one neutral look, and danger buttons stay quiet until hovered. |
| 11 | The status bar said "Press ? for a guided tour". | Low | It now shows two shortcut hints, "? Guided tour" and "Ctrl+K Commands", then the version. |
| 12 | Settings follows System but did not update when the OS switched. | Low | With the theme set to System, PlumbGate follows the OS live (`QStyleHints.colorSchemeChanged`). |

## Not changed, and why

- **The window icon stays teal.** The drawn app icon, `icon.ico`, the MSIX logos and the plugin
  icon are teal, while the accent (and PlumbGate's tile in PlumbCenter) is amber. Changing the icon
  is a brand decision for the founder.
- **The theme picker stays a combo box** ("System / Dark / Light"). It is tied to the PlumbCenter
  theme sync, and tests and the guide refer to it. A segmented control can come later.
- **The test runner is short at 1280x800.** It shows about one and a half rows, and the second row's
  Expect combo is cut. Drag the splitter above it to enlarge it; the size is remembered.
- **Combo boxes show no drop-down arrow** in the shared stylesheet. This is a `plumbnote-common`
  decision, so it applies to every app, and is worth revisiting there.
- **Audit detail JSON wraps long hashes mid-string.** It is readable and selectable, so it was left
  as it is.

## Before / after

| | Before | After |
|---|---|---|
| Policy Studio, dark | ![](design/before/policy-dark-1280x800.png) | ![](design/after/policy-dark-1280x800.png) |
| Policy Studio, light | ![](design/before/policy-light-1280x800.png) | ![](design/after/policy-light-1280x800.png) |
| Approval Queue, dark | ![](design/before/queue-dark-1280x800.png) | ![](design/after/queue-dark-1280x800.png) |
| Approval Queue, light | ![](design/before/queue-light-1280x800.png) | ![](design/after/queue-light-1280x800.png) |
| Approval Queue, minimum size | ![](design/before/queue-dark-900x600.png) | ![](design/after/queue-dark-900x600.png) |
| Approval Queue, empty, dark | ![](design/before/empty-queue-dark.png) | ![](design/after/empty-queue-dark.png) |
| Approval Queue, empty, light | ![](design/before/empty-queue-light.png) | ![](design/after/empty-queue-light.png) |
| Audit Trail, dark | ![](design/before/audit-dark-1280x800.png) | ![](design/after/audit-dark-1280x800.png) |
| Audit Trail, light | ![](design/before/audit-light-1280x800.png) | ![](design/after/audit-light-1280x800.png) |
| Audit Trail, empty | ![](design/before/empty-audit-dark.png) | ![](design/after/empty-audit-dark.png) |
| Policy Studio, empty | ![](design/before/empty-policy-light.png) | ![](design/after/empty-policy-light.png) |
| Settings, dark | ![](design/before/settings-dark-1280x800.png) | ![](design/after/settings-dark-1280x800.png) |
| Settings, light | ![](design/before/settings-light-1280x800.png) | ![](design/after/settings-light-1280x800.png) |
| `?` guide over the queue | ![](design/before/guide-window-light.png) | ![](design/after/guide-window-light.png) |
| `?` guide dialog, dark | ![](design/before/guide-dialog-dark.png) | ![](design/after/guide-dialog-dark.png) |
| `?` guide dialog, light | ![](design/before/guide-dialog-light.png) | ![](design/after/guide-dialog-light.png) |

Startup time is covered in [PERFORMANCE_AUDIT.md](PERFORMANCE_AUDIT.md).

## Reproduce

```powershell
$env:PG_SHOTS_DIR = "C:\plumbgate-demo\after"
python scripts\capture_screens.py . docs\design\after
```
