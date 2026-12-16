---
name: dashboard-design-language
description: The Noisy Studio dashboard's design decisions — color semantics, the fixed-slot rule, blink rules, overlay-not-push, conversation-scoped layout, geometry as script constants, and the Storybook-first workflow. Repo-local skill; consult BEFORE styling or adding any dashboard UI so new work speaks the established language.
---

# Dashboard design language

Decisions made deliberately (2026-07-21 session, with Krzysztof calling
each one) — not derivable from the code alone. New UI must speak this
language; deviations are a conversation, not a default.

## Color semantics — one meaning per color, everywhere

- **red** — muting and errors, nothing else. All mute signals are red and
  share the alarm look (MUTE MIC, muted portrait wash, muted tab glyphs).
  Never use red for a status like "waiting".
- **amber** — messages waiting / degraded-but-working. Always `var(--waiting)`
  (fixed), never `var(--amber)`: that is the user's accent under a legacy
  name, and it turned "waiting" teal or blue (fixed 2026-12-11). The accent
  is taste - it never recolours a meaning.
- **green** — speaking right now, and good news (update available).
- **violet** — agent working/thinking. Always via `var(--violet)` /
  `color-mix(in srgb, var(--violet) N%, transparent)` — never hardcoded
  rgba; retinting must stay a one-variable edit (a base in `src/theme/bases.ts`).
- **cyan** — structure, chrome, resting text. The neutral of this UI.

### Themes (2026-12-11)

The app wears a theme: a built-in one or the user's own. There are
thirteen built-in ones, listed dark first, then light, wherever they
appear: Classic, Velvet, Inkwell, Grove, Fjord, Hearth, Tide, Signal, Lift;
Porcelain, Vellum, Linen, Daylight (`BASE_IDS`). All were reviewed on
2026-12-11; three pairs are near-duplicates waiting for Krzysztof to prune
(`src/theme/PRESETS.md`). The user's own is made by changing a
few values (the
base, each side's accent, how each side fills its bubbles). `src/theme/`
resolves every token to a literal and paints it on `<html>`;
`styles/tokens.css` is Classic's fallback and a spec keeps the two equal.
The meaning colours above are fixed per base and never follow an accent.
An accent keeps 30° of OKLCH hue from them (a clash is a warning). Text
reaches AA wherever a theme puts it, and an edit that breaks that is
refused (`src/theme/checks.ts`).

- **Tell the speakers apart by fill lightness, not by hue.** One speaker
  is a coloured card and the other a calm neutral one.
  - Keep an OKLab ΔE of 8 or more between the two bubbles, 7.5 in the
    see-through widget (`theme.spec.ts` holds every preset to it).
    Classic's old 2.3 was the original complaint.
  - Lightness survives colour-blindness and the see-through widget; two
    pastel hues of equal lightness merge under deuteranopia.
  - On a dark theme, the dimmest swatch (magenta) sets two limits.
    - **Bubble lightness.** A base whose bubble is lighter than about
      OKLCH L 0.26 fails the swatch spec outright: magenta at 8% no
      longer reads as a name in the see-through widget. `#20242c`
      (L 0.260) reads at 4.53:1; `#22262e` (L 0.268) at 4.39:1.
    - **Tint strength.** A tint above about 18% greys most swatches out
      in the editor. A preset should refuse at most one.
- **No colour literals in components.** A literal is graphite on
  Daylight's paper. Use a token or a `color-mix` of one. Inside a bubble,
  Bubble.vue swaps in the speaker's own ink and meaning shades (`--you-*`,
  `--agent-*`), because a paper or solid bubble needs dark ink on a dark page.
- **Check new UI under Daylight** (Theme toolbar, or `&globals=theme:daylight`
  on any story) as well as Classic. `Dashboard/ThemeShowcase` puts every
  theme on real screens.

## The fixed-slot rule

A state change NEVER changes an element's size. Status glyphs render
inside a fixed-size slot (tab statusslot); label swaps get a `min-width`
sized for the longest label (MUTE/MUTED button); hover affordances (tab
✕) are overlays that reserve or overlay space. If toggling something
makes neighbors shift, it's a bug.

## Blink rules

- Only the LABEL/color pulses — the plate/background stays rock solid.
- The dim phase stays readable: a pulse, not a blackout (≥ ~0.5 opacity
  or a dimmer color, tuned by eye).
- All mute-related blinking shares the cadence: `1.6s step-end infinite`.

## Overlay, don't push

Anything that expands (voice-picker list, dropdowns, badges) overlays on
the z-axis over what's below — column heights never jump. Solid opaque
backdrop (`--panel-solid`) + shadow so it reads as a layer.

## Layout architecture

Conversation-scoped things (log, telemetry strip, catch-up button, and
the rail - see below) live INSIDE the conversation frame. Machine-global things live in the header: two
labelled groups, YOU · INPUT (mic meter + one mic slot) and AGENTS ·
OUTPUT (who you hear: Focus | Pinned | ADHD, then mute all), then Settings (option C,
2026-11-27; Focus/ADHD 2026-12-04; Pinned 2026-12-15). Focus silences every conversation but
the mic's - the daemon owns that rule (`silenced_agents`) - and the picked
side of the switch is cyan, not red: choosing a mode is not a mute. Focus
marks what you hear, not what you miss (2026-12-15; replaces "its rows wear
the ordinary mute glyph" of 2026-12-04): the mic's row wears a lit cyan
speaker (violet while it works; speaking and a waiting count beat it), the
rows Focus leaves out stay plain - a `--muted` title and their amber count -
and red stays for the hand mute (`muted_agents`) in every mode.

**Pinned (2026-12-15)** is the third mode: you hear the pinned
conversations and the mic's; Focus hears the mic's alone, ADHD everyone but
the hand-muted. The daemon owns the rule and the list (`pinned_agents`,
`listener/pinned.py`); the pins are saved, kept in every mode and heard only
in Pinned. Say "pinned" - "Stage" is reserved for a future mode where the
agents hear each other.
- **Header (Lab/WhoYouHear E1):** the pins live INSIDE the middle segment,
  never right of ADHD - a badge each (initials on the project's hue, the
  mic's with the green bar, ✕ on hover unpins), "+" (a picker of the
  conversations that are not pinned), then, after a hairline, a dashed badge
  for the mic's conversation when it is not pinned ("heard via the mic").
  More pins than slots (4, 3 under a 1100 px window) fold into "+N"; the
  mic's badge is never the hidden one. In Focus and ADHD only the pins
  stay, dimmed and inert; "+" and the dashed badge belong to Pinned mode,
  and with nothing pinned the segment is a plain 62 px one.
- **The middle segment is as wide as its content.** This is Krzysztof's
  explicit exception to the fixed-slot rule - do not "fix" it back to a
  reserved width. It stays deliberate because the width is computed from
  script constants (`PIN_*` in `HeaderVoiceControls.vue`) and animated
  (180 ms; `width:auto` does not transition and `interpolate-size` is not in
  the app's Chromium 128) and Focus and ADHD keep their 62 px. The header
  wraps by content (the logo keeps its width, the controls drop under it),
  so nothing overlaps at any width; under 1000 px the tagline goes, so a
  header with nothing pinned stays on one row down to about 940 px, as
  before Pinned.
- **List:** in Pinned mode a "Pinned" section sits above the projects, a lit
  cyan band of its own (6% fill, 45% border; brighter while a row that would
  be pinned hovers over it). New pins go last; dragging a row onto a pinned
  one gives it that place (`before` in `POST /pin-agent`). Its rows leave their project and name it on the second line
  (project badge + "project · branch"). A project whose every row is pinned
  shows no heading. Pinned rows and the mic's row wear the lit cyan speaker
  (the Focus mark); the rest stay plain with their amber count. Nobody
  pinned: the section says how to pin and is the drop target.
- **Three ways to pin:** the row's hover action (Pin / Unpin, in every
  mode; under a 300 px column - the default 268 too - the pin glyph alone,
  lit when pinned), a drag
  onto the Pinned section (and back onto a project to unpin), the header's
  "+". Unpin also with ✕ on a badge.
- **Opening is not pinning.** Opening a conversation moves the mic there, so
  it is heard via the mic - the dashed badge, and `PinnedLine` on top of
  the conversation ("Not pinned · heard via the mic" + a clear Pin). The line
  shows only in Pinned mode and keeps one height in every state.
- **A hand mute beats a pin:** a muted conversation cannot be pinned (the
  action or a drop does nothing and says why, the daemon answers 409); one
  muted after it was pinned keeps its pin, silent, its badge red.
- **Never say "you hear it" while the daemon is silent.** With all agents
  muted nobody is marked heard and the line reads "silent while all agents
  are muted"; while a real-time session has the speaker only the mic's row
  stays marked - the daemon parks the pinned ones too.
- **Settle or Snooze takes the pin off** (with the mute, `dismiss_agent`):
  no screen could unpin a conversation that is not listed. A drop on a
  Settled row changes nothing; only a drop on a project unpins.
- Pin and unpin are intents (`conversationActions`): previewed, confirmed
  by the snapshot, queued while offline, a refusal shown and taken back.

The mic slot's job
follows the turn mode - Mute mic in Auto, Hold to talk in push to talk
(muting means nothing there) - and a mute left over from Auto shows as
"Mic muted" in the same slot, never as a dead button. Real-time
(2026-12-09; named "Real-time" since 2026-12-10, variant A: a real-time
model fronting a conversation's reasoning model) is a mode too, never a
mute: the daemon routes the mic and that conversation's voice to the
session (it does not flip any mute), the mic slot reads "⚡ Real-time" in
cyan with the meter still moving, the conversation's row wears a cyan bolt
(violet while its reasoning model works) and reads "In background ·
real-time answers", and the rail's Real-time box says "Reasoning model in
background". Buttons name the mode ("⚡ Start real-time", "⚡ End
real-time" - the bolt, never a stop square: on a lit cyan plate a "■"
read as a stop sign); the UI never names the provider. A class shared
by several glyphs (`.think`) must not paint a background: it filled the
row's real-time bolt into a violet square (2026-12-10). Red appears only if the user really mutes. The
other conversations wait as unheard while a session talks, but nobody muted
them: their rows show the amber count of messages waiting, never the red
mute glyph (they are not in `silenced_agents`). Several sessions may be open (one
per conversation): the selected conversation's session hears the mic, the
others wait parked - a dim cyan bolt on their rows ("Real-time parked"),
"⚡ Resume real-time" in their box. An unused session's last minute is amber (degraded but
working): an amber bolt, and "Closes in 0:42 unless used · Keep open" in the
box in place of the meter; a soft chime plays on the headset too. Say
"reasoning model" and "real-time model", not "Claude" or "the agent". The telemetry/catch-up
width = the bubbles column only, never under the rail.

### The footer (2026-12-15)

The footer shows only what the user can act on. Its corner says "Ready", or
names the one problem only they can fix ("No microphone"); the middle says
what to do, with a button to the right Settings tab. Red when that part does
not work at all, amber when the rest still does. It clears itself when the
problem is gone, so there is never a "clear" or "dismiss" button. The slot for
the sentence and the corner are always there, so nothing moves. Every other
failure goes to the warnings trail, not to the screen (`docs/warnings.md`).

### The conversation rail (2026-12-10)

Right of the log (`ConversationRail`), top to bottom: voice (portrait,
Mute, Character, voice picker) · Real-time · tasks · Audio settings (the
audio controls you choose with "Adjust"; all of them stay in Settings ›
Audio, which its outline cog opens - never the ⚙ character, an emoji on
macOS).
Turn history left the rail on 2026-12-11 - an early curiosity he does not
need there; `TurnHistory` and its stories stay. The rail's width is the user's: drag its
left edge or use the arrows, 180-460 px, default 260, per browser
(`RAIL_WIDTH`). The log keeps about 360 px (`LOG_MIN_PX`), so a narrow
window shrinks the rail first; the stacked layout hides the handle.

Every block lays itself out by **its own width** (a container query on
the block), never by the rail's or the window's, so it works wherever it
is put. A block's width is the rail's minus 21 px (20 px padding and the
border; minus 15 under a 1100 px window). Today's switches:

| Block | At its own width | Rail width |
|---|---|---|
| VoicePersona | wide (96 px portrait, Mute \| Character, picker under) from 300 | 321 |
| RailSettings | 84 px label column from 279, 72 below; below 199 labels stack and it folds to its title (an arrow, no count); below 176 the title reads "Audio" (the open header needs 171). A two-option label is never cut: equal buttons while both fit, else each as wide as its label (below 231) | 300 / 220 / 197 |
| RealtimeToggle | below 230 the word "Context" goes; below 180 "min" reads "m" | 251 / ~195 |

Check a rail change by sweeping the composed rail (`ConversationRail ›
Live`) from 180 to 460 px with the edge handle's arrow keys, at both
window paddings. Sampled widths miss things (2026-12-10: the meter spilled
at 159 px, a width no story had rendered).

The conversations are a vertical list in the left column, grouped by
PROJECT (v3, 2026-11-27; kept from the start since 2026-12-03): a project is
where the session STARTED - that directory's repository (worktrees fold into
it), or outside git the folder - and it never changes after, so a thread
started in ~/Developer/acme stays under acme whichever repositories its
agent enters (those are listed on the row). Its heading is badge + name + an amber count of messages
waiting for you there; conversations without one gather under "No project"
at the end. Projects keep a stable order and never re-sort on state - there
is no "Working" section: projects are always busy, so working is a row
glyph. "Settled" (folded by default) sits below: the ended sessions AND the
conversations you settled (hidden), in one list, newest first; its count is
all of them. The daemon sends only the newest 30 settled ones
(`settled_agents`), so the list ends in "+N older". Every Settled row's hover
action is Restore (/restore-agent): back to its project, an ended one as an
ended row (`kept`) until its session starts again or you settle it. There is
no Remove - a removed row would only reappear as a settled one. A settled
row is not in the agents table, so clicking it does nothing: restore first.
Snooze (the clock beside Settle) settles a conversation until 1/3/6 hours,
Tomorrow or Next week (09:00 local, no custom time); it comes back to its
project by itself then (/snooze-agent; the daemon checks every 30 s), or
earlier when its session speaks or you Restore it. A snoozed row's second
line says "snoozed until 15:30" (another day: "Mon 09:00").
A folded section never hides the viewed or mic row, nor one with messages
for you. The mic
row carries a green bar in the row's inset (no "Mic" word: the bar says it).
The Tab hotkey is drawn as a key with the real chord ("F17"), never a bare
number that reads as a count; on rows it shows on hover/focus only (the user
knows their keys). Right-click a row to capture its OWN talk key (any chord,
the same capture as Settings; the daemon refuses one another action uses and
the menu says why). A conversation's own key replaces its positional Tab N. An idle row has an EMPTY status slot - a grey dot read
as a bullet (in Focus the row you hear is the exception). The selected row is highlighted, NOT fused with the frame -
fusing breaks as soon as the list scrolls. Grouping and order live in
`agentOrder.ts` (the widget uses the same order); a row drags within its
project only; a project heading drags the whole project onto another heading
(moveProject: the projects are laid out whole in the new sequence).
A click on a project heading folds it (a click right after a drag does not),
remembered per browser per project, with a chevron after the name. A folded
heading sums up what waits: the amber count moves beside the name and the
meta column shows the longest wait among its rows ("12m", the rows' own
format). Folding never hides the mic row, the viewed row or a speaking row:
they stay under the folded heading.

### Conversation list grid (visual design pass, 2026-11-27)

The list was patched piece by piece and read as "odd, asymmetric"; the fix
was one system, chosen on `Lab/ConversationListDesign` (variant A, Ledger):

- **One grid for everything**: `lead | text | meta` (16px | 1fr | 32px,
  8px gaps, 8px row inset), shared by project headings, the Settled heading
  and rows. Badge, status glyph and the Settled chevron sit in `lead`; every
  title and heading name starts at the same x; every amber count and wait
  time ends on the same right edge, at any column width (220-560px). Nothing
  reserves invisible space at rest - that is what made the wait time float.
  Geometry is the `GRID` constant in `AgentTabs.vue`.
- **Rhythm** in 4px steps: row 48px (every state; one experiment under trial
  since 2026-12-03: Settings > Appearance > Repositories "One per line" grows a
  row by 18px per further repository the thread entered - the default "On
  hover" keeps 48px and lists them in a hover card), heading 24px with 16px
  above it, so a heading sits closer to its rows than to the group above; 2px
  between rows. Settled is set apart by a hairline (`--line`) above it.
- **Type scale**: title 13px ink (the brightest thing in the list); branch
  11px mono `--muted`; headings 11px/600 `--muted` - quieter than the rows they
  hold, the coloured badge gives them identity; counts 11px/600 tabular. No
  weight changes on state (they change text width). Ended rows dim to
  `--faint` (muted mixed toward the background), no dashed borders.
- **A row without a branch is centred** (one line), never top-heavy.
- **States never fight**: hover = a dim opaque surface; selected = the full
  `--surface-hover` surface (no border); mic = a 3px green bar inside the
  inset, clear of the rounded corners, so it combines with either.
- **Hover actions are ONE cluster** (key cap + snooze clock + Settle/Restore) on the title
  line, ending on the wait time's right edge, laid over the title with a
  fade from the row surface. Settle is TEXT with an icon ("✓ Settle"), not a
  button box: the wait time's font and size, `--muted` at rest, `--cyan` when
  pointed at; it replaces the wait time while shown (the row tooltip carries
  it). Settle always sits at the same x (an unbound key cap keeps its width,
  invisible).

## Geometry as script constants

Tunable dimensions are named constants at the top of the component's
script (`THUMB_PX`, `VISIBLE_ROWS`), flowing into CSS via CSS vars — "I
hoped this was one variable" should always be true. Remember
`box-sizing: border-box` whenever a border must live inside the stated
size (the 77px-avatar lesson).

## Process

- New component ⇒ its own file + Storybook story + spec, in the same
  change. Components stay small; App.vue must not grow.
- Explore concepts as throwaway Storybook boards (mock HTML variants
  A/B/C) **under `Lab/`**, let Krzysztof pick, THEN implement in the real
  component and collapse the boards into one canonical state-matrix story.
  A `Lab/` story is promoted or deleted; it does not live there forever.
  This rule existed and was not followed - 43 stories accumulated four
  naming styles, proposals sitting beside finished components, and two
  entries loose at the root (#116).
- Tune scoped-CSS replicas in Storybook, then port back (tabsbar).
- **Storybook has four sections and only four**: `Dashboard/` (main window),
  `Widget/` (companion), `Website/` (marketing components and the
  synthetic-screenshot rigs), `Lab/` (proposals). Nothing at the root.
  Title is `Section/Component`, where Component is the **file name** in
  PascalCase - so the sidebar and the filesystem answer the same question.
  States are stories inside the file, never separate titles, and titles
  carry no annotations like "(proposal)" or "Concepts": that is what the
  section is for. Full conventions in `dashboard/.storybook/README.md`.
- Storybook is published from `main` at <https://noisystudio.ai/storybook/>,
  so a story can be cited by URL. Its title shows the commit it was built
  from. A broken story fails the deploy - it is a reference, and a
  reference that lies is worse than none.
- Verify visually with headless-Chrome screenshots
  (`--headless --screenshot` + sips crop) — don't ask the user to be
  your eyes for pixel checks.
- **Look at every state before showing a board**, not just the first
  one: each width preset, each variant, each selected conversation. A
  screenshot taken and not inspected is not a check. Measure what the
  eye misses: fixed slots whose `scrollHeight > clientHeight`, rows whose
  label and control do not line up, images with `naturalWidth == 0`.
  (2026-12-10: the right-rail board went out with broken Settings rows
  and an empty portrait, both visible in my own screenshots.)
- **Class names collide with `styles/dashboard.css`.** Anything rendered
  inside `.hud` inherits its global rules: `.controls` is a one-column
  grid, `.ctlrow`/`.lbl` give an 82 px centred label, `.ctl`, `.cols`,
  `.railbox`, `.railtitle` are taken too. Scoped CSS does not protect
  you - equal specificity, so source order decides. Grep the stylesheet
  before naming a class.
- **Check overlays in the app's Chromium, not only in Chrome.** The desktop
  app is Electron 32 (Chromium 128); headless Chrome here is much newer.
  In Chromium 128 a size container (`container-type`) is its own stacking
  context, so a popup inside one stays under the blocks that follow it -
  the voice list sat under Settings in the app while every Chrome probe
  passed (2026-12-11). A block whose popups must cover later blocks gets
  `position: relative` plus a positive `z-index`. To check, run the
  probe in Electron itself: `desktop/node_modules/.bin/electron <script>`
  with an offscreen `BrowserWindow` that loads the story, evaluates
  `elementFromPoint` over the open popup and saves `capturePage()`.
- Shrink an avatar with `zoom` on its wrapper, never by forcing the
  `img` size: `VoiceAvatar` crops a sprite sheet and an `img` resized by
  CSS shows the wrong cell (an empty brown square).
