# Color

Use color as hierarchy, meaning and atmosphere. Preserve confirmed brand colors and semantic conventions.

On Persuade and Experience, color may own large regions. On Operate and Read, it mainly encodes action, selection, status and wayfinding; rarity gives an accent force.

## Audit before choosing

Identify confirmed brand colors; current surface, text, action and semantic roles; places where grayscale hides hierarchy or state; contrast failures and color-only communication; theme and data-visualization needs.

## Build roles, not swatches

- Canvas and elevated surfaces
- Primary and secondary text
- Action, focus and selection
- Borders and separators
- Success, warning, error and information
- Data categories or scales, when needed

Use the project's existing color space. For a new web palette, prefer OKLCH because lightness and chroma adjust predictably. Choose hue from product meaning, not category habit.

## Apply

- Let the strongest color own a deliberate region or role instead of scattering tiny accents.
- Keep the primary action easy to find. Do not spend its color on decoration.
- Tint neutrals only when the brand hue creates cohesion. Neutral gray is valid.
- For data, also vary lightness, shape, label or pattern, so color is not the only code.
- Design dark mode surfaces and contrast explicitly. Do not invert the light theme.
- Define primitive values and semantic tokens. A theme change remaps semantic roles.
- Near white and black, reduce chroma. Prefer explicit colors over chains of translucent overlays, which make contrast depend on context.

## Contrast

Verify computed foreground and background pairs, in every state and both themes, including overlays and text on images:

| Content | WCAG AA minimum |
|---|---|
| Body text | 4.5:1 |
| Large text | 3:1 |
| Controls, icons, focus indicators | 3:1 |

Information carried by color also needs text, shape, icon or position.

## Verify

Every color has a stable role. Attention lands on the intended action or state. The palette holds in dense, interactive, error and empty states. Both themes are composed on purpose.
