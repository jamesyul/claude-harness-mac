# Typography

Typography carries information, hierarchy and voice. Improve it inside the established design; do not replace the identity unless asked.

On Persuade and Experience, display type may carry the voice. On Operate and Read, stability, scanability and measure come first.

## Assess first

Answer each with a file, selector or computed value:

- **Fit:** which faces, weights and roles exist? Are they chosen or unexamined defaults? Is every family necessary?
- **Hierarchy:** can heading, body, label, metadata and data be told apart at a glance? Are adjacent sizes too close to do different jobs?
- **Consistency:** is there a role scale or a collection of arbitrary values? Do repeated roles stay identical across screens?
- **Reading:** does body copy stay within 45-75 characters? Are line height, contrast and tracking tuned to the actual face?
- **Stress:** what happens with long headings, translation expansion, zoom, narrow containers and font fallback?
- **Delivery:** are only used assets loaded? Do fallbacks avoid invisible text and disruptive reflow?

## Apply

- Use the fewest roles and families that make the hierarchy unmistakable. Combine size, weight, space and tone. Name tokens by purpose, not value.
- Use 1rem as the ordinary body floor unless a dense role justifies otherwise. iOS Safari zooms focused inputs under 16px.
- Tune line height inversely with measure: wider lines need more leading.
- On dark surfaces, light text needs slightly more line height, a little more tracking, and one more weight step when the face needs it.
- Use tabular numerals in data (`font-variant-numeric: tabular-nums`).
- Load only used weights. Provide metric-compatible fallbacks. Preserve browser zoom and user font settings.
- Use paragraph spacing or first-line indent, not both.

## Line breaks

- Set `text-wrap: balance` on headings and short centered blocks, and `text-wrap: pretty` on body copy. Browsers that ignore them keep the default wrap.
- In a column too narrow for either to help, edit the copy or widen the column.
- Break a heading by hand only between phrases, and check it at every width. A hard break that lands mid-line on a phone is worse than the default.

## Verify

Roles are recognizable without reading the copy. Long text stays comfortable across widths and languages. Loading causes no invisible text or disruptive reflow. Zoom, focus and contrast stay usable.
