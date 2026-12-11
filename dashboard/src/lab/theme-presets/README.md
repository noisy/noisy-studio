# Lab/ThemePresets

Seven proposed presets, four dark and three light, made on 2026-12-11 for
Krzysztof to choose from. The six presets before them (Classic, Lift, Hearth,
Tide, Signal, Daylight) are "nice and interesting, but lack style and grace",
and in Classic his messages and the agent's look almost the same.

They are ordinary data in `src/theme/` (a base in `bases.ts` and a preset in
`presets.ts` each), so they already work everywhere: Settings › Appearance,
the widget, the Theme toolbar of every story. Where to look:

- `Lab/ThemePresets › Overview`: all seven in rows, each in its own theme.
  Each row shows the conversation, the list with its waiting counts, the
  rail's Audio settings, and the widget, opaque and see-through over a
  half-white, half-black desktop.
- `Dashboard/ThemeShowcase › Velvet … Vellum`: each one on the whole window.
  `VoiceList`, `Character` and `TextBox` open a popover or the text box in
  whichever theme the toolbar picks.
- `Dashboard/AppearanceSettings › ToolbarTheme`: the settings page with the
  toolbar's theme chosen.

The framework was not changed. When Krzysztof has chosen, delete the presets
he drops (each one's base, its preset and its `MARKS` entry), then delete this
folder.

## One rule for both speakers

**One speaker is a coloured card and the other a calm neutral card.**

The coloured side wears its accent as a 16–18% tint. The quiet side keeps 0–5%
of its accent and shows its colour only in its name. In all seven presets but
Inkwell, you are the coloured card and the agent is the quiet one, as in most
messaging apps.

The difference is mostly in **lightness**, not hue, for three reasons:

- **It survives colour-blindness.** Simulated protanopia and deuteranopia keep
  lightness. Two hues of equal lightness merge.
- **It survives the see-through widget.** Every see-through bubble gets the
  same border, so a speaker told apart only by its edge would vanish there.
- **It stays calm.** A lightness step of about 9% reads at a glance without a
  loud colour.

The other cues stay as they were: alignment (you left, the agent right), the
notched corner, the agent's portrait, and the name in each bubble.

| Preset | Your bubble / the agent's | ΔE between them | ΔE under colour-blindness (worst) | Swatches the editor greys out |
|---|---|---|---|---|
| Velvet | `#43364a` / `#222235` | 9.6 | 8.6 | magenta, on your side |
| Fjord | `#323f48` / `#23252e` | 9.4 | 9.3 | magenta, on your side |
| Grove | `#31403c` / `#242827` | 8.6 | 8.4 | magenta, on your side |
| Inkwell | `#22222a` / `#343a4a` | 9.5 | 9.4 | magenta, on the agent's side |
| Porcelain | `#d6e4f4` / `#ffffff` | 9.1 | 8.3 | none |
| Linen | `#eedde2` / `#fffcf8` | 8.2 | 8.0 | none |
| Vellum | `#d7e4de` / `#fffdf7` | 8.8 | 8.0 | none |
| *Classic, for comparison* | `#232b2f` / `#25242a` | *2.3* | *1.9* | *none* |
| *Hearth, for comparison* | `#f2e8d9` / `#2d2e2c` | *63.6* | | *none* |

How the table was made:

- **ΔE** is OKLab distance ×100, measured on the painted bubbles. The
  colour-blind column comes from the `dataviz` skill's validator, which uses
  the Machado 2009 simulation.
- **Strength is capped by the editor.** A stronger tint would separate the
  bubbles more, but it would strike most accent swatches out of the editor,
  because their names would no longer read on it. Velvet at 22% refused five
  of eight. Every preset here refuses at most magenta on its coloured side,
  as Lift and Tide do.
- **Names alone are not colour-blind safe.** The validator also judged the two
  names on their own: pastel pairs at equal lightness, such as rose and foam,
  merge under deuteranopia (ΔE 3–4). That is acceptable because a name is a
  label ("YOU", or the conversation's name), never colour alone. The fill is
  what has to work, and it does.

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

## The presets

### Velvet: plum dusk (dark)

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

### Fjord: arctic slate (dark)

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

### Grove: an evening forest (dark)

Green-grey layers and cream ink. **Your** words sit on sage teal. **The agent's**
name is in blossom pink, on a quiet well. Warm without being brown, alive
without being green everywhere. Of the set it is the softest on the eyes.

| | |
|---|---|
| Surfaces | page `#212825`, panel `#2a322f`, selected row `#35403b`, bubble `#1c2220`, line `#38433e` |
| Text | ink `#ddd3ba`, muted `#b0b9ae`, chrome `#9fc2cf` |
| You | `#a0dccf` tinted 16% → bubble `#31403c` |
| Agent | `#ebb0cc` tinted 4% → bubble `#242827` |
| Meanings | waiting `#e2ad69`, mute `#f09486`, speaking `#a7c080`, thinking `#bcace4`, warning `#e3c573` |

**After Everforest.**

- The cream ink, green, yellow and teal ("blue") are Everforest's.
- Its backgrounds are blue-grey (about 240°). They are turned toward green so
  that Grove does not look like Fjord.
- Everforest has no violet, so thinking gets a dusty one in its register.

### Inkwell: sumi ink and parchment (dark)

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

### Porcelain: crisp white (light)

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

### Linen: rosy linen (light)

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

### Vellum: printed paper (light)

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

- **No app icons.** The app icons per theme in `Lab/ThemeLogos` get a mark for
  each new preset, but that remains a proposal.
- **Stronger separation costs swatches.** A stronger contrast between the two
  speakers is one number away (the coloured side's strength). It costs
  swatches in the editor; see the table above.
- **Thirteen backgrounds.** The editor's Background row now offers all 13. It
  wraps fine, but it will be easier to choose from once the set is pruned.
