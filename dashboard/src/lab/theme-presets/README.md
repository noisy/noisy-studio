# Lab/ThemePresets

All thirteen built-in presets, reviewed on 2026-12-11. The six older ones
(Classic, Lift, Hearth, Tide, Signal, Daylight) were "nice and interesting,
but lacking style and grace", and in Classic his messages and the agent's
looked almost the same. Seven more (Velvet, Fjord, Grove, Inkwell, Porcelain,
Linen, Vellum) were the first step: palettes adapted from well-loved editor
themes. This review looked at every one of them on the real screens, refined
what was not calm or clear, and put them in order: dark first, then light.

They are ordinary data in `src/theme/` (a base in `bases.ts` and a preset in
`presets.ts` each), so they work everywhere: Settings › Appearance, the
widget, the Theme toolbar of every story. Where to look:

- `Lab/ThemePresets › Overview`: all thirteen in picker order, one row each,
  in its own theme. A row shows the conversation, the list with its waiting
  counts, the rail's Audio settings, and the widget, opaque and see-through
  over a desktop that is half white and half black.
- `Lab/ThemePresets › BeforeAfter`: the six presets changed most, each as it
  was (dashed, frozen paint from `before.ts`) above how it is now.
- `Dashboard/ThemeShowcase › Classic … Daylight`: each one on the whole
  window. `VoiceList`, `Character` and `TextBox` open a popover or the text
  box in whichever theme the toolbar picks.
- `Dashboard/AppearanceSettings › ToolbarTheme`: the settings page with the
  toolbar's theme chosen.

No framework code changed. The review moved preset values and five base
values in two bases: Hearth's paper, bubble and edge, and Daylight's card
surface and panel. A theme of yours standing on Hearth's or Daylight's
base moves with them. Classic is the default, so its new bubbles are also
in `styles/tokens.css`, which paints it before the app runs.

## Keep or merge: three near-duplicate pairs

Nothing is deleted; Krzysztof decides. To find the pairs, each preset was
compared with every other on the colours that fill the screen (page, panel,
selected row, both bubbles) and on those that give it character (both
accents, ink, chrome), as a mean OKLab ΔE ×100. These are the three closest
pairs after the review; the next pair is well behind them.

| Pair | Surfaces | Character | Proposal |
|---|---|---|---|
| Daylight / Porcelain | 1.1 | 2.5 | **Keep Porcelain, retire Daylight** |
| Classic / Lift | 0.9 | 3.5 | **Keep Classic, retire Lift** |
| Fjord / Grove | 2.7 | 4.8 | Keep both; if one goes, Fjord |

- **Daylight and Porcelain** are the same theme in two temperatures: blue on
  your side, plum on the agent's, white cards on an off-white panel. Porcelain
  is cool white and the only cool light theme. Daylight's warm paper is
  already Vellum's (surfaces 1.1 apart) and close to Linen's. Keeping
  Porcelain leaves three light themes that differ: cool, cream, rosy.
  Retiring Daylight has a cost: it is the light reference named in the
  design-language skill ("check new UI under Daylight") and in several
  stories and specs, which would move to Porcelain. Keeping the name
  Daylight on Porcelain's values is the other way to merge them.
- **Classic and Lift** stand on the same graphite. Lift is Classic with
  louder accents and louder meaning colours. Classic's editor offers Lift's
  aqua and pink as swatches, so nothing is lost. The difference of Lift was
  energy, and Signal is the bold one already.
- **Fjord and Grove** follow the same recipe: a mid-tone base a step lighter
  than the others, a pastel teal card for you, a quiet card with a pink name
  for the agent. Their undertones differ (blue slate, green forest), and
  Grove's cream ink makes it the softer. Fjord also sits near Classic
  (5.5 / 3.9), so if one of the two goes, it is Fjord.
- **Tide and Lift**, which the earlier notes called close, were not: their
  bases differ (deep water against graphite) and they shared only a mirrored
  accent pair. After the review Tide's agent wears the colour, which sets it
  further apart.

To retire one: delete its base (`bases.ts`), its preset (`presets.ts`), its
`MARKS` entry (`lab/theme-logos/marks.ts`), its `Dashboard/ThemeShowcase`
board and its row in `before.ts`, and take its name out of the picker's
order spec (`ThemePicker.spec.ts`). A saved theme of yours that stood on a
deleted base no longer parses and is dropped, so a migration may be worth it.

## The order

Dark first, then light, in the theme picker, the editor's Background row,
the Theme toolbar and every story (`BASE_IDS`; a spec keeps it):

- **Dark:** Classic, Velvet, Inkwell, Grove, Fjord, Hearth, Tide, Signal, Lift.
- **Light:** Porcelain, Vellum, Linen, Daylight.

Within each group, Classic leads, then the most refined. Those are the
calm palettes adapted with most care, the warmest of them first. The bolder
ones follow (Hearth's paper, Tide's colour, Signal's lime). The
near-duplicate proposed for retiring closes its group, so pruning it shifts
nothing else.

## One rule for both speakers

**One speaker is a coloured card and the other a calm neutral card.**

The coloured side wears its accent as a 16–18% tint, or as paper (Hearth) or
a solid fill (Signal). The quiet side keeps 0–5% of its accent and shows its
colour only in its name. You are the coloured side, as in most messaging
apps, except in Inkwell and Tide, where the agent's long replies sit on the
colour and yours stay quiet.

The difference is mostly in **lightness**, not hue, for three reasons:

- **It survives colour-blindness.** Simulated protanopia and deuteranopia keep
  lightness. Two hues of equal lightness merge: Tide's old pink and aqua
  were 0.7 apart under deuteranopia.
- **It survives the see-through widget.** Every see-through bubble gets the
  same border, so a speaker told apart only by its edge would vanish there.
- **It stays calm.** A lightness step of about 9% reads at a glance without a
  loud colour.

The other cues stay as they were: alignment (you left, the agent right), the
notched corner, the agent's portrait, and the name in each bubble.

`theme.spec.ts` now holds every preset to it: ΔE 8 between the two bubbles,
7.5 in the see-through widget.

| Preset | Your bubble / the agent's | ΔE | Colour-blind (worst) | See-through (worst) | Swatches the editor greys out |
|---|---|---|---|---|---|
| Classic | `#2b3a3c` / `#1b1d21` | 10.7 *(was 2.3)* | 10.5 *(1.9)* | 9.6 *(2.0)* | magenta, on your side |
| Velvet | `#43364a` / `#222235` | 9.6 | 8.6 | 8.7 | magenta, on your side |
| Inkwell | `#22222a` / `#343a4a` | 9.5 | 9.4 | 8.7 | magenta, on the agent's side |
| Grove | `#31403c` / `#202523` | 9.9 *(was 8.6)* | 9.8 *(8.4)* | 8.9 *(7.6)* | magenta, on your side |
| Fjord | `#323f48` / `#23252e` | 9.4 | 9.3 | 8.7 | magenta, on your side |
| Hearth | `#ebe1cf` / `#221d19` | 67.8 | 67.6 | 62.7 | none |
| Tide | `#17232e` / `#1c3d48` | 9.2 *(was 4.3)* | 8.9 *(0.7)* | 8.5 *(4.1)* | magenta, on the agent's side |
| Signal | `#c6f432` / `#1b1821` | 72.3 | 71.9 | 66.9 | none |
| Lift | `#243c44` / `#211f26` | 10.1 *(was 5.6)* | 9.4 *(2.6)* | 9.3 *(5.2)* | magenta, on your side |
| Porcelain | `#d6e4f4` / `#ffffff` | 9.1 | 8.3 | 8.5 | none |
| Vellum | `#d7e4de` / `#fffdf7` | 8.8 | 8.0 | 8.2 | none |
| Linen | `#eedde2` / `#fffcf8` | 8.2 | 8.0 | 7.7 | none |
| Daylight | `#d9e4f3` / `#ffffff` | 8.8 *(was 5.9)* | 8.2 *(5.5)* | 8.2 *(5.5)* | none |

How the table was made:

- **ΔE** is OKLab distance ×100, measured on the painted bubbles. The
  colour-blind column comes from the `dataviz` skill's validator, which uses
  the Machado 2009 simulation; it is the worse of protanopia and
  deuteranopia. See-through is the bubble at 94% over a white and over a
  black desktop, the worse of the two.
- **Strength is capped by the editor.** A stronger tint would separate the
  bubbles more, but it would strike accent swatches out of the editor,
  because their names would no longer read on it. Fjord and Grove at 18%
  refuse two; Linen at 17% refuses four. Every preset here refuses at most
  magenta, on its coloured side.
- **Names alone are not colour-blind safe.** Pastel pairs at equal lightness,
  such as rose and foam, merge under deuteranopia (ΔE 3–4). That is
  acceptable because a name is a label ("YOU", or the conversation's name),
  never colour alone. The fill is what has to work, and it does.

## What the rules leave free

The meaning colours take most of the hue wheel: waiting amber (63–75°), warning
yellow (82–91°), mute red (21–29°), speaking green (123–155°) and thinking
violet (294–305°), each base its own shade. An accent must keep 30° from each
one. That leaves two free arcs, **teal to blue** (~180–265°) and **pink to
magenta** (~330–350°), plus neutrals: a neutral has no hue to clash.

This is why no preset has an orange or a gold accent. Their warmth comes from
the neutrals instead: plum, forest, parchment and cream. Variety comes from
four things:

- the base's temperature;
- which side is coloured;
- neutral accents (Inkwell's parchment, Vellum's black ink);
- the hue pairings.

Each base keeps all of its own gates:

- every text reaches AA on every surface, including the see-through widget
  over white and over black;
- it offers at least six swatches (seven or eight on the dark bases, six on
  the light ones; light magenta sits too close to violet, as on Daylight);
- every swatch it offers reads at 8%;
- every one of the 13 presets can move to every base and back.


The meaning colours were left as they were in every base. Moving one would
move the free arcs and could strike swatches, and the review did not need
it: every refinement came from the bubbles, the neutrals and the accents.

## The presets

In picker order. Each section says what the review changed and why; the
seven adapted palettes keep their description from when they were made.

### Classic: graphite and pastels (dark, the default)

The look the app had before themes: neutral graphite, soft blue chrome,
pastel accents. **Your** words sit on a soft teal card. **The agent's** sit
on a quiet graphite card, its name in orchid.

| | |
|---|---|
| Surfaces | page `#151619`, panel `#202226`, selected row `#2c2f35`, bubble `#1b1d21`, line `#363940` |
| Text | ink `#edeef0`, muted `#a3a8b2`, chrome `#9ebcf5` |
| You | `#80d1cb` tinted 16% → bubble `#2b3a3c` |
| Agent | `#e9a6d6` tinted 0% → bubble `#1b1d21` |
| Meanings | waiting `#e2bd88`, mute `#f0a1a1`, speaking `#9bceb1`, thinking `#c3b7e6` |

**Changed: the bubbles.** They were teal at 8% and orchid at 5%, ΔE 2.3
apart: the complaint that started themes. Your side now takes 16% and the
agent's none, which lifts your card a clear step off the panel and lets the
agent's sink a step below it (ΔE 10.7).

**Kept: everything else.** The graphite, the chrome and the meanings are the
look people know, and Classic is the default for everyone who never picked
a theme. Its greys stay neutral on purpose: it is the reference the warmer
presets are measured against.

### Velvet: plum dusk (dark)

**Review: unchanged.** The most designed of the set: every colour belongs to
one plum family, and the two speakers are clear (9.6). It leads the dark
group after Classic.

A dusky plum night with lavender ink. **Your** words sit on dusty rose. **The
agent's** sit on a quiet card, with its name in sea-foam. Gold waits and iris
thinks. It is the most romantic of the set: serious, but warm.

| | |
|---|---|
| Surfaces | page `#191724`, panel `#1f1d2e`, selected row `#2c2942`, bubble `#1c192c`, line `#312e47` |
| Text | ink `#e0def4`, muted `#a9a5c4`, chrome `#9fc3e6` |
| You | `#f2b8d4` tinted 18% → bubble `#43364a` |
| Agent | `#9ccfd8` tinted 5% → bubble `#222235` |
| Meanings | waiting `#f6c177`, mute `#ef8b84`, speaking `#9ed6b0`, thinking `#c4a7e7`, warning `#f3d68a` |

**After Rosé Pine.** The base, surface, text, gold, foam and iris are
Rosé Pine's own.

- Its "rose" is a peach-pink at 21°, inside the mute red's 30°, so your accent
  is a pinker rose at 348°.
- Its red, "love", is a pink-red at 4°. A red there would rule out the pink
  and magenta swatches, so the mute red is a coral at 25°.
- Rosé Pine has no green, so the speaking green is a soft mint in its
  register.

### Inkwell: sumi ink and parchment (dark)

**Review: unchanged.** Painterly and distinct: the only preset with a neutral
accent on your side, so the interface's highlights are cream. It needs
nothing; it comes third.

Blue-black paper and warm parchment ink, the darkest of the set. Here the
roles turn around: **the agent** speaks on wave blue, the long replies on a
deep blue card. **You** speak in parchment, a neutral accent, so the
interface's highlights (the chosen theme, primary buttons, the slider) are
cream instead of a colour. Painterly and quiet.

| | |
|---|---|
| Surfaces | page `#16161d`, panel `#1f1f28`, selected row `#2a2a37`, bubble `#1c1c25`, line `#2c2c39` |
| Text | ink `#dcd7ba`, muted `#aaa79a`, chrome `#9cabca` |
| You | `#dad6c2` tinted 3% → bubble `#22222a` |
| Agent | `#a2c0f2` tinted 18% → bubble `#343a4a` |
| Meanings | waiting `#e6ad6a`, mute `#f0766d`, speaking `#98bb6c`, thinking `#a99bd6`, warning `#e6c384` |

**After Kanagawa (Wave).**

- The sumi inks, fuji-white ink, crystal blue, spring green and carp yellow
  are Kanagawa's.
- The wave red moves from 15° to 26°, a clearer mute red.
- The oni violet is lifted to read as text.

### Grove: an evening forest (dark)

**Review: the agent's card a step deeper.** Its blossom tint goes from 4% to
2%. The two speakers were 8.6 apart, but only 7.6 in the see-through widget
over white; now 9.9 and 8.9.

Green-grey layers and cream ink. **Your** words sit on sage teal. **The agent's**
name is in blossom pink, on a quiet well. Warm without being brown, alive
without being green everywhere. Of the set it is the softest on the eyes.

| | |
|---|---|
| Surfaces | page `#212825`, panel `#2a322f`, selected row `#35403b`, bubble `#1c2220`, line `#38433e` |
| Text | ink `#ddd3ba`, muted `#b0b9ae`, chrome `#9fc2cf` |
| You | `#a0dccf` tinted 16% → bubble `#31403c` |
| Agent | `#ebb0cc` tinted 2% → bubble `#202523` |
| Meanings | waiting `#e2ad69`, mute `#f09486`, speaking `#a7c080`, thinking `#bcace4`, warning `#e3c573` |

**After Everforest.**

- The cream ink, green, yellow and teal ("blue") are Everforest's.
- Its backgrounds are blue-grey (about 240°). They are turned toward green so
  that Grove does not look like Fjord.
- Everforest has no violet, so thinking gets a dusty one in its register.

### Fjord: arctic slate (dark)

**Review: unchanged, and the closer of a near-duplicate pair.** Your frost
card lifts only a little off the slate panel (ΔE 3.7), because Fjord's panel
is lighter than its bubbles. A stronger tint (18%) would fix that and strike
the pink swatch as well as magenta, so it stays. The speakers themselves are
clear (9.4). See "Keep or merge" for Fjord and Grove.

Nord's polar-night layers, lighter than the other dark presets. **Your** words
are frost blue. **The agent** writes on deep wells under a slate panel, its
name in aurora mauve. The aurora meanings are lifted until they read on the
selected row. Calm and clear; the mauve keeps it from feeling cold.

| | |
|---|---|
| Surfaces | page `#242933`, panel `#2e3440`, selected row `#373d4b`, bubble `#1d2129`, line `#3b4252` |
| Text | ink `#eceff4`, muted `#b4bccb`, chrome `#9dbbd9` |
| You | `#a3dbeb` tinted 16% → bubble `#323f48` |
| Agent | `#d9b6d3` tinted 3% → bubble `#23252e` |
| Meanings | waiting `#e9b67c`, mute `#ee9a96`, speaking `#a3be8c`, thinking `#b9acea`, warning `#ebcb8b` |

**After Nord.**

- Nord's own page is a step darker (`#242933`) so its `#2e3440` can be the
  panel.
- Its red (`#bf616a`, 3.1:1) and comment grey (`#616e88`, 2.4:1) fall under
  4.5:1 on its own background, so they are lightened.
- Bubbles sit below the panel: a lighter well would not let the magenta swatch
  read in the see-through widget.

### Hearth: a warm room (dark)

Warm charcoal and cream ink. **Your** words are written on cream paper cards
with dark ink. **The agent's** sit on dark warm cards, its name in teal.
The bold one among the warm themes: its contrast comes from paper, not from
colour.

| | |
|---|---|
| Surfaces | page `#1b1714`, panel `#28221e`, selected row `#362e28`, bubble `#221d19`, line `#40372f` |
| Text | ink `#f6efe6`, muted `#b9ad9f`, chrome `#a9c0f0` |
| You | `#f19ac4` on paper (`#ebe1cf`) → your name in deep rose `#6c214a` |
| Agent | `#80d1cb` tinted 0% → bubble `#221d19` |
| Meanings | waiting `#f4b54a`, mute `#ff8274`, speaking `#86d69c`, thinking `#bba5ff` |

**Changed:**

- **The paper glared.** It was near-white (`#f2e8d9`, L 0.94), the brightest
  thing on the screen, in blocks. It is cream now (`#ebe1cf`, L 0.91): still
  paper, quieter on a dark page.
- **The agent's card was cold.** Aqua at 7% in warm charcoal made a grey-green
  card, and the aqua name fought the brown. The agent now takes the teal
  swatch at 0%: its card is the warm charcoal itself, its name a softer teal.
- **Edges were loud.** A tinted bubble's edge took 40% of its accent; it
  takes 22% now, like the other bases.
- **Tinted bubbles sink a step.** They mixed into the panel's own colour, so
  a quiet card was the panel. They mix into the page's second step
  (`#221d19`) now, and the agent's card sits a step below the panel (ΔE 2.2,
  as on Classic).

### Tide: deep water (dark)

Deep blue-teal neutrals with ice chrome, the most coloured of the dark
bases. **The agent** speaks on aqua-lit cards, the colour of the water.
**Your** words sit on quiet deep cards under a pink name, and pink is the
accent of the interface (the chosen card, primary buttons, sliders).

| | |
|---|---|
| Surfaces | page `#0c1820`, panel `#142631`, selected row `#1d3441`, bubble `#102029`, line `#24404f` |
| Text | ink `#eaf5f9`, muted `#9db8c5`, chrome `#8fcff2` |
| You | `#f892d6` tinted 3% → bubble `#17232e` |
| Agent | `#5ad8e8` tinted 16% → bubble `#1c3d48` |
| Meanings | waiting `#ffbe55`, mute `#ff7d7d`, speaking `#6ee0a0`, thinking `#b8a4ff` |

**Changed: the roles turn.** Both speakers were coloured cards of the same
lightness, pink at 16% and aqua at 13%: ΔE 4.3, and 0.7 under
deuteranopia, where they became one colour. Now one side is coloured and the
other calm (9.2, 8.9).

The agent took the colour, not you, for two reasons. Aqua on deep water is
the same family as the page, so the conversation reads as one calm layer of
water rather than pink blocks on blue. And with you coloured, Tide would have
been Velvet's recipe (a rose card for you, a quiet card for the agent) on a
bluer page.

### Signal: near-black, full chroma (dark)

The bold one, on purpose: near-black, full-chroma meanings, and **your**
words on solid lime with dark olive ink. **The agent's** replies sit on calm
near-black cards under a magenta name.

| | |
|---|---|
| Surfaces | page `#0b0c10`, panel `#161921`, selected row `#222633`, bubble `#12141a`, line `#2a2f3d` |
| Text | ink `#f7f8fc`, muted `#a8aec2`, chrome `#7fb0ff` |
| You | `#c6f432` solid → your name in `#354400` |
| Agent | `#ff6ec7` tinted 4% → bubble `#1b1821` |
| Meanings | waiting `#ffb31f`, mute `#ff5263`, speaking `#3fe08a`, thinking `#a98bff` |

**Changed: the agent calms down.** Its cards were magenta at 18%, a dark
purple block under every lime one: two loud colours fighting over the whole
conversation. The agent writes the long text, so its cards are the ones to
calm: 4%, near-black, with the magenta kept in its name. Lime stays yours,
and Signal stays the bold one, now with a single statement.

### Lift: graphite, woken up (dark)

Classic's graphite with louder colours: saturated meanings, bright blue
chrome. **Your** words sit on aqua. **The agent's** sit on a quiet graphite
card under a pink name.

| | |
|---|---|
| Surfaces | page `#141519`, panel `#1f2127`, selected row `#2b2e36`, bubble `#1a1c21`, line `#343843` |
| Text | ink `#f0f1f4`, muted `#a9aebb`, chrome `#93bcff` |
| You | `#4fd0e6` tinted 18% → bubble `#243c44` |
| Agent | `#f58bd0` tinted 3% → bubble `#211f26` |
| Meanings | waiting `#f5b748`, mute `#ff7f86`, speaking `#6fdc98`, thinking `#b9a1ff` |

**Changed: the agent's card goes quiet.** Aqua at 18% and pink at 14% were
two coloured cards of the same lightness: ΔE 5.6, and 2.6 under
colour-blindness. The agent now takes 3%: 10.1 and 9.4.

**Proposed: retire it.** With the speakers fixed, Lift is Classic with louder
accents (surfaces 0.9 apart). See "Keep or merge" above.

### Porcelain: crisp white (light)

**Review: unchanged.** Crisp and clear; it leads the light group. It is
proposed to absorb Daylight ("Keep or merge").

Cool white and steel ink: a serious working light theme. **Your** words sit
on a clear blue card. **The agent's** sit on white cards over a faintly grey
panel, its name in plum. Clean, like a well-made code review page.

| | |
|---|---|
| Surfaces | page `#eef1f4`, panel `#f7f8fa`, selected row `#e3e8ed`, bubble `#ffffff`, line `#d8dee4` |
| Text | ink `#1f2328`, muted `#59636e`, chrome `#3d4f63` |
| You | `#0055ba` tinted 16% → bubble `#d6e4f4` |
| Agent | `#a8306f` tinted 0% → bubble `#ffffff` |
| Meanings | waiting `#875a00`, mute `#c11f2b`, speaking `#16743a`, thinking `#7444cc`, warning `#735600` |

**After GitHub's Primer.**

- The ink, muted grey, borders and semantic hues (attention, danger, success,
  done) are Primer's. Each is darkened a step so that it reads on the selected
  row.
- The accent is Primer's emphasis blue. It is dark enough to read as your name
  in the see-through widget over black.
- The panel is off-white so that the agent's white cards stand out, the way a
  messaging app puts white bubbles on a tinted wallpaper.

### Vellum: printed paper (light)

**Review: unchanged.** The most editorial; teal ink on mint and black ink on
white read apart at a glance (8.8).

Cream paper and true black ink, as in a printed book. **Your** words are in
teal ink on a mint card. **The agent** prints in black on near-white paper.
Its accent is a neutral ink, so its name is simply darker type. The most
editorial of the set.

| | |
|---|---|
| Surfaces | page `#f2f0e5`, panel `#faf8ef`, selected row `#e6e4d9`, bubble `#fffdf7`, line `#dad8ce` |
| Text | ink `#100f0f`, muted `#5c5b56`, chrome `#3d4d5c` |
| You | `#075f59` tinted 16% → bubble `#d7e4de` |
| Agent | `#403e3c` tinted 0% → bubble `#fffdf7` |
| Meanings | waiting `#8a5009`, mute `#af3029`, speaking `#536a08`, thinking `#5e409d`, warning `#715a00` |

**After Flexoki.**

- The paper and base tones, black ink, red, purple and the 600–700 cyan are
  Flexoki's.
- Bubbles are a touch lighter than the paper. Flexoki's cyan mixed into its
  cream turned grey-green, and into near-white it stays a clean mint.

### Linen: rosy linen (light)

**Review: unchanged, at its limit.** It is the tightest pair (8.2, 7.7
see-through), but your rose cannot go stronger: at 17% the editor would strike
four of six swatches, because their names would no longer read on it.

A warm, slightly rosy page and plum-grey ink. **Your** words sit on rose.
**The agent's** sit on near-white cards, its name in pine. The friendliest
light theme, and still sober.

| | |
|---|---|
| Surfaces | page `#f4ede8`, panel `#faf4ed`, selected row `#ece2da`, bubble `#fffcf8`, line `#e9dfd6` |
| Text | ink `#3f3a5c`, muted `#625d7d`, chrome `#3e5f78` |
| You | `#923870` tinted 16% → bubble `#eedde2` |
| Agent | `#286983` tinted 0% → bubble `#fffcf8` |
| Meanings | waiting `#8a5200`, mute `#b4383f`, speaking `#266d40`, thinking `#6d4e9f`, warning `#7f5f00` |

**After Rosé Pine Dawn.**

- The page, panel, overlay and pine are Dawn's.
- The ink is a step darker than Dawn's `#575279` for more body.
- The rose is turned from Dawn's "love" (3°) to 345° and darkened, so it keeps
  clear of the mute red and reads as your name.
- Gold, foam and iris are too light for text on paper (2.0–3.5:1), so the
  meanings are deeper versions of them.

### Daylight: warm paper (light)

The first light theme: warm paper, near-black ink, slate chrome. **Your**
words sit on a blue card. **The agent's** sit on white cards on a paper
panel, under a plum name.

| | |
|---|---|
| Surfaces | page `#f3f0e9`, panel `#fbf9f4`, selected row `#e9e4d9`, bubble `#ffffff`, line `#ddd6c9` |
| Text | ink `#1f1d1a`, muted `#5a534b`, chrome `#3f5068` |
| You | `#1158b4` tinted 16% → bubble `#d9e4f3` |
| Agent | `#982f81` tinted 0% → bubble `#ffffff` |
| Meanings | waiting `#8f5000`, mute `#b8262c`, speaking `#17693a`, thinking `#6a3fc0` |

**Changed:**

- **The agent's cards disappeared.** They were white on a white panel (ΔE 0)
  and showed only as an outline. The panel is now a paper a shade lighter
  than the page (`#fbf9f4`, and the card surface `#f8f6f0`), so the white
  cards stand on it, as on Porcelain.
- **Your blue was faint.** At 11% your card sat 5.9 from the agent's. It is
  16% now: 8.8.

**Proposed: retire it**, or keep the name on Porcelain's values. After the
review it is Porcelain in a warmer paper (surfaces 1.1 apart, accents 2.5).
See "Keep or merge" above.

## What makes the well-loved editor themes good

**Restraint and a calm base.** The themes people keep for years (Nord,
Rosé Pine, Catppuccin, Everforest, Kanagawa, One Dark, GitHub's) spend most of
the screen on quiet neutrals. They save chroma for a handful of accents, at
moderate saturation (OKLCH chroma 0.05–0.12). Nothing shouts, so the few
things that are coloured are read. Dracula and Tokyo Night go more saturated
and feel energetic, but they are louder to live in for a working day.

**Neutrals that belong to a hue.** The single biggest difference between
"designed" and "default" is that their greys are never grey:

- Rosé Pine's greys lean plum.
- Nord's lean blue.
- Everforest's lean green.
- Kanagawa's are blue-black, under warm ink.

That shared undertone is what makes a palette feel like one family. Pure
neutral graphite, like Classic, reads "serious, but sad".

**Layered surfaces in even steps.** Each palette has three to six named levels
of the same hue, from the darkest to the most raised:

- Catppuccin: crust, mantle, base, surface 0–2;
- Rosé Pine: base, surface, overlay, highlight low/med/high;
- Primer: canvas inset, default, subtle.

Small, even lightness steps give depth with few borders, which is why these
themes look calm.

**Accents of equal weight.** Catppuccin's and Rosé Pine's accents sit at
nearly the same perceived lightness, so none dominates; a colour means a kind
of thing, not importance. Their meanings also keep their colour in every
variant: an error is red in Rosé Pine, in Moon and in Dawn alike, only its
shade moves. That is the rule this app already has for waiting, mute,
speaking and thinking.

**Light themes are designed, not inverted.** The good light themes are not
their dark themes inverted:

- The page is off-white or paper: Flexoki `#FFFCF0`, Rosé Pine Dawn `#faf4ed`,
  Primer's subtle `#f6f8fa`.
- The ink is near-black but tinted: Primer `#1f2328`, Dawn's plum `#575279`,
  Flexoki `#100F0F`.
- The accents are darkened to about L 0.45–0.55, so that they still work as
  text.

Solarized Light shows the trap: its body text is about 4.1:1 on its own page.
The pastel accents of a dark theme rarely survive on paper at all; Dawn's gold
reads at 2:1.

**Chat apps tell speakers apart by fill, not hue.** T3 Code and the AI chat
apps of its kind put your message in a filled bubble and the assistant's on
the page or on a quiet surface. Messaging apps do the same with a tinted
bubble for you and a white one for the other side. At a glance it is the fill
that reads, then the side. The presets here follow that idea.

## Credits and licences

Each palette is adapted, not copied whole. The colours named above are the
source's own; the rest are moved to meet this app's rules. Every licence was
checked in its repository on 2026-12-11, and all are MIT:

| Preset | Source | Copyright |
|---|---|---|
| Velvet, Linen | [Rosé Pine](https://github.com/rose-pine/rose-pine-theme) (main and Dawn) | © 2023 Rosé Pine |
| Fjord | [Nord](https://github.com/nordtheme/nord) | © 2016-present Sven Greb |
| Grove | [Everforest](https://github.com/sainnhe/everforest) | © 2019 sainnhe |
| Inkwell | [Kanagawa](https://github.com/rebelot/kanagawa.nvim) | © 2021 Tommaso Laurenzi |
| Porcelain | [Primer primitives](https://github.com/primer/primitives) | © 2018 GitHub Inc. |
| Vellum | [Flexoki](https://github.com/kepano/flexoki) | © 2023 Steph Ango |

The names (Velvet, Fjord, Grove, Inkwell, Porcelain, Linen, Vellum) are this
app's own. None of them is a source theme's name.


## Not done, and open questions

- **Which pairs to merge** is Krzysztof's call ("Keep or merge" above). When
  he has chosen, delete the presets he drops, then fold this folder away: the
  Overview could become a `Dashboard/ThemeShowcase` board, and `before.ts`
  goes.
- **Loud meaning colours stay.** Hearth's, Tide's and Lift's meanings are
  more saturated (OKLCH chroma 0.14–0.16) than the calm palettes'
  (0.08–0.12). Softening them is a base change of its own: it moves the
  30° arcs and can strike swatches, so it was left for a separate decision.
- **The see-through widget hides the first bubble.** In the Overview's
  desktop cell the widget's top fade covers most of your bubble, so the
  see-through pair is judged by the numbers above as much as by eye.
- **No app icons.** The app icons per theme in `Lab/ThemeLogos` have a mark
  for each preset, but that remains a proposal.
- **Thirteen backgrounds.** The editor's Background row offers all 13. It
  wraps fine, and will be easier to choose from once the set is pruned.
