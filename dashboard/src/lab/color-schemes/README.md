# Lab/ColorSchemes

Five colour schemes for the whole app, beside today's (2026-12-11). Krzysztof
said the app looks serious, but sad. The logo's colours feel sad too. In
Appearance he cannot make his bubbles and the agent's look different enough.
Layout and design stay as they are; only the tokens change.

Storybook: `Lab/ColorSchemes`, with stories `Overview`, `Today`, `Lift`,
`Hearth`, `Tide`, `Signal`, `Daylight`, `Bubbles`, `ConversationList` and
`Logo`. The Accent toolbar has no effect here, because each scheme sets its
own accents.

## How a scheme is built

Each scheme is one `[data-scheme="…"]` block in `schemes.css`, scoped to a
wrapper (`SchemeFrame.vue`), as `[data-accent]` is in `styles/tokens.css`.
Each block declares every token, derived ones too: the Storybook decorator
sets `data-accent` on `<html>`, and a derived token resolves where it is
declared. No production file changes.

`schemes.spec.ts` asserts the rules:

- **Meaning colours are literals.** `--waiting`, `--red`, `--green`,
  `--violet` and `--warning` never reference an accent, so no accent can
  recolour them. `--amber` stays the accent's alias; `--waiting` is the
  meaning, as on main since `1b75b6b`.
- **Text reaches WCAG AA, 4.5:1.** This covers ink and muted text on every
  surface and bubble, the meaning colours and the chrome as 11 px text on the
  page and on the selected row, each speaker's name on its own bubble, and
  inside a filled bubble every chip.
- **Accents keep at least 30° of OKLCH hue from every meaning colour.** The
  meanings occupy red (about 20°), amber (75°), warning yellow (90°), green
  (155°) and violet (295°). That leaves two free arcs: aqua to blue
  (200–260°) and pink to magenta (330–345°). Lime (123°) works only as a
  fill: as a tint it goes olive on dark. For example, 16% of `#c6f432` over
  Lift's `--bg1` computes to `#363f24`. So every scheme puts you on one arc
  and the agent on the other, or splits you by lightness. The schemes differ mainly in their
  neutrals, chroma, lightness and bubble treatment, less in hue.

### Shims: tokens production does not have yet

These rules, at the end of `schemes.css`, are wrapper-scoped and outrank the
components' own rules. Promoting a scheme means turning them into real
tokens:

| Shim | Why |
|---|---|
| `--agent-surface`, `--agent-border` | `Bubble.vue` hardcodes 5% / 18% of `--agent-accent` on `.side-right`. No token can make the agent's bubble stronger. This is the weak-difference complaint. |
| `--you-ink`, `--you-muted`, `--you-name`, `--you-chip`, `--you-rule`, `--you-green`/`red`/`violet`/`cyan`/`warning` | A filled, light user bubble on a dark UI (Hearth, Signal) needs its own ink, and every meaning colour in a shade that reads on it. The hue stays the same; only the lightness moves. |
| Live slot keeps the fill | `ConversationLog` paints the recording bubble `--bg1`. With strong tints, that would change the bubble's colour while you speak. |
| `--faint` at 85% in Daylight | `AgentTabs` derives `--faint` inside itself as 72% muted toward the page. On paper that measured 3.48:1. |

## The schemes

Hues are OKLCH. A gap is the hue distance from waiting / mute / speaking /
thinking.

### Today (reference)

Main as of 11 Dec, drawn the same way. Your bubble is 8% teal (`#232b2f`)
and the agent's is 5% periwinkle (`#22252c`): the two surfaces differ by 0.02
in lightness. The periwinkle agent accent sits **19°** from the thinking
violet, and the teal sits 30° from the speaking green.

### Lift: today's graphite, woken up

- **Idea.** Same neutrals and the same structure, but every colour gains
  chroma. The teal moves to aqua, clear of green. The smallest change, and
  the cheapest.
- **Palette.** Page `#141519`, panel `#1f2127`, ink `#f0f1f4`, muted
  `#a9aebb`, chrome `#93bcff`. You: aqua `#4fd0e6`. Agent: pink `#f58bd0`.
  Waiting `#f5b748`, mute `#ff7f86`, speaking `#6fdc98`, thinking `#b9a1ff`.
- **Bubbles.** Opposite hues, each tinted about twice as strongly as today:
  you are aqua 18% (`#243c44`), the agent pink 14% (`#392c3a`).
- **Meaning colours.** The same four hues as today, more saturated. Gaps:
  you 132/167/57/84°, agent 97/36/173/47°.
- **Cost and risk.** Tokens plus `--agent-surface` and `--agent-border`.
  It is still graphite, so it may still read as serious, only less grey.
  The pink sits 36° from the mute red, the closest pair here.

### Hearth: a warm room, your words on paper

- **Idea.** Warm charcoal and cream ink instead of cold grey. Your bubbles
  are paper: a light fill with dark ink.
- **Palette.** Page `#1b1714`, panel `#28221e`, ink `#f6efe6`, muted
  `#b9ad9f`, chrome `#a9c0f0`. You: rose `#f19ac4`; on the paper your name is
  `#9c2f68`. Agent: aqua `#6fd3e0`. Waiting `#f4b54a`, mute `#ff8274`,
  speaking `#86d69c`, thinking `#bba5ff`.
- **Bubbles.** Separated by lightness, the strongest difference the eye
  has. You get light paper `#f2e8d9`; the agent gets a dark warm card edged
  in aqua.
- **Meaning colours.** On the dark UI they are as in Lift, warmer. Inside
  the paper bubble they take light-surface shades: green `#15652f`, red
  `#b3262d`, and so on. Gaps: you 88/38/162/55°, agent 129/179/55/88°.
- **Cost and risk.** It needs the `--you-*` tokens, and every future element
  inside a user bubble must be checked on a light surface. A long
  conversation alternates bright and dark blocks, which may glare at night.
  The accent picker would change only your name's colour, not the paper.

### Tide: deep water instead of grey

- **Idea.** The neutrals carry colour: a deep blue-teal instead of
  graphite, with ice chrome. Serious, but alive.
- **Palette.** Page `#0c1820`, panel `#142631`, ink `#eaf5f9`, muted
  `#9db8c5`, chrome `#8fcff2`. You: pink `#f892d6`. Agent: aqua `#5ad8e8`.
  Waiting `#ffbe55`, mute `#ff7d7d`, speaking `#6ee0a0`, thinking `#b8a4ff`.
- **Bubbles.** Opposite hues on a coloured base: you are pink 16%
  (`#353245`), the agent aqua 13% (`#1a3842`).
- **Meaning colours.** All four stay bright against the blue base. Gaps:
  you 96/41/176/48°, agent 130/175/50/86°.
- **Cost and risk.** Tokens only, like Lift. The tinted base changes how
  everything else looks: portraits read cooler, and the agent's aqua sits
  only about 30° from the ice chrome. It is a sibling of Lift with the pair
  swapped, so pick one of the two.

### Signal: the bold one

- **Idea.** Near-black and full chroma. Your bubbles are solid lime with
  black ink, like a chat app's.
- **Palette.** Page `#0b0c10`, panel `#161921`, ink `#f7f8fc`, muted
  `#a8aec2`, chrome `#7fb0ff`. You: lime `#c6f432`. Agent: magenta
  `#ff6ec7`. Waiting `#ffb31f`, mute `#ff5263`, speaking `#3fe08a`, thinking
  `#a98bff`.
- **Bubbles.** Lightness and hue both split them: a solid lime fill against
  deep magenta 24% (`#4b2a44`), as far apart as the palette goes.
- **Meaning colours.** Saturated on the dark UI. On the lime they turn dark:
  green `#14532d`, red `#8a1020`. Gaps: you 46/104/32/171°, agent
  91/34/170/52°. Lime against speaking green, at 32°, is the tightest
  pass.
- **Cost and risk.** The same `--you-*` tokens as Hearth. The loudest
  scheme: it can tire the eyes in a long session, and it may read as a
  different product. Your fill is the accent itself, so an accent picker
  must keep dark ink readable on every swatch.

### Daylight: light mode

- **Idea.** Warm paper, white panels, dark ink. The chrome turns slate, so
  blue is yours alone.
- **Palette.** Page `#f3f0e9`, panel `#ffffff`, ink `#1f1d1a`, muted
  `#5a534b`, chrome `#3f5068`. You: blue `#1d63c4`. Agent: plum `#a3398a`.
  Waiting `#8f5000`, mute `#b8262c`, speaking `#17693a`, thinking `#6a3fc0`.
- **Bubbles.** You get a blue tint (`#e6eef9`); the agent gets a white card
  edged in plum.
- **Meaning colours.** Darkened until they read as text on paper. They look
  browner and calmer than in the dark schemes. Gaps: you 164/127/105/35°,
  agent 83/46/175/45°.
- **Cost and risk.** The most code.
  - The `-hi` tokens go darker, and `--accent-hover` mixes toward black.
  - `--faint` needs its own mix.
  - Literals that ignore tokens must become tokens first: `.hud .ctl.on`
    (`#2d394d`), `::selection` (`#455b7f`), Settings'
    `rgba(158,188,245,…)`, the guest-bubble surfaces in `Bubble.vue`
    (`#232c27`, `#2a2633`, `#302526`), the widget's backgrounds in
    `Companion.vue`, and `Splash`, `Stage` and the `Oscilloscope` canvas.
  - It also needs a light/dark switch, or to follow the system.

## Contrast I checked

The spec covers the token pairs. In the browser, every visible text element
in every story was measured against its composited background: 188 elements
per full window and 45 per conversation list with Settled open. Dimmed
elements (opacity below 1) were skipped. At rest, nothing is below AA.
Hover, open popups and the muted states were not measured. The lowest
ratio per scheme:

| Scheme | Lowest | Where |
|---|---|---|
| Today | 4.51 | the Settled count (`--faint`) |
| Lift | 4.82 | the Settled count |
| Hearth | 4.79 | the Settled count |
| Tide | 5.05 | the Settled count |
| Signal | 4.87 | the agent's name on the magenta bubble |
| Daylight | 4.56 | "● RECORDING" on your bubble's chip |

Daylight failed twice before the fixes: the Settled count (3.48, fixed by
the `--faint` shim) and the voice picker's ▾ (4.28, fixed with a darker
`--cyan-dim`).

## Logo

`SchemeMark.vue` draws the exact geometry of `desktop/build/icon.svg` with
each scheme's colours. It is shown at 96, 32 and 16 px, on a dark and a
light desktop (story `Logo`). Every dev mark stays a yellow tile, so the dev
build still marks itself.

I did not regenerate the PNGs. To ship a mark:

1. Edit the two fills in `icon.svg` and `icon-dev.svg`. A gradient tile
   needs a `<linearGradient>`; `rsvg-convert` handles it.
2. Run `node desktop/scripts/build-icons.cjs`.

The header logo in `App.vue` draws its tile with `--surface-hover` and its
bars with the text colour. That grey-on-grey is part of the sad look, so
the board's header uses the scheme's mark instead.

## Found along the way

- **`ConversationTelemetry` says "Your speech $…" in the waiting colour.**
  Since `1b75b6b` it uses `.v.warn`, i.e. `--waiting`. "Agent speech" is in
  `--violet`, the thinking colour. Both name *who*, not a meaning, so they
  probably want `--brand-accent` and `--agent-accent`.
- **The Appearance preview names the agent "Claude"**
  (`AppearanceSettings.vue`), against the "reasoning model" rule.
- **The default agent accent (periwinkle) nearly matches the thinking
  violet** (19°). Any promoted scheme should move it.

## Promote or delete

Pick one scheme, then:

1. Move its block into `tokens.css`, as `:root`, or as a `[data-scheme]`
   for a switch.
2. Make `Bubble.vue` read `--agent-surface` and `--agent-border`, and the
   `--you-*` tokens if the scheme is filled.
3. Tokenise `--faint` and the literals listed above.
4. Update the icons.
5. Delete this board.
