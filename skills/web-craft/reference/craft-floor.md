# Craft floor

Read this just before any UI edit. A pinned brief overrides any item below except the accessibility minimums; your own habit does not.

## Verify

Each item is a check on the built result, not an intention. Run them together in one look at the render.

- **Contrast:** body and placeholder text at least 4.5:1, large text at least 3:1. On colored surfaces, tint secondary text from that hue or the foreground, not generic gray.
- **Depth:** shadows carry an offset and a soft blur. A zero-offset colored halo is decoration.
- **Spacing:** tight groups, generous separation, more space above a heading than below it. Read the computed values.
- **Type:** body measure 65-75ch, display maximum 6rem, tracking floor -0.04em, balanced headings, obvious scale and weight steps. Run the real copy at every breakpoint and fix what overflows.
- **Motion:** on Persuade and Experience, one authored moment, not scattered effects or one identical entrance on every section. On Operate and Read, motion only conveys state. Content is visible by default.
- **States:** hover, focus, active, disabled, loading, error, empty. Real content and working controls.
- **Browser defaults:** text selection, focus rings, underline offset and tabular numerals in data all ship unstyled. Theme them from the palette. Style custom scrollbars only on Persuade and Experience; never change how they behave.
- **Copy:** the product's own language. Controls name their action. Errors name the problem and the recovery.
- **Coverage:** every brief requirement is present and findable within seconds.

## Refuse by default

These are the category's defaults. The brief can ask for any of them. Reaching for one when the choice is free means you did not decide, so rewrite the element instead of softening it.

Page scaffolds:

- Same-size cards of icon, heading and text as the page structure. Nested cards.
- The hero-metric template: big number, small label, supporting stats, accent.
- A small label or eyebrow above every heading.
- Section numbers (01 / 02 / 03), unless the sequence carries information the reader needs.
- A modal for a task that needs neither interruption nor protected focus.

Surface habits:

- Gradient text. Use weight or size for emphasis.
- Glass and blur as decoration.
- A colored `border-left` or `border-right` above 1px on cards, list items, callouts or alerts.
- Hard offset shadows (`box-shadow: 4px 4px 0`) outside a design that is neobrutalist on purpose.
- Sparklines, progress rings and soft rounded rectangles standing in for content.
- Monospace as a "technical" costume rather than for code, data or measurement.
- Unicode glyphs or emoji standing in for an icon system. Use one real icon library or authored SVG, in one stroke and weight.
- Light or dark picked by category. Pick it from who uses the screen, where, and under what light.
- On Persuade and Experience only: a system font as the display voice.

With every check green, spend the remaining effort on the chosen visual direction.
