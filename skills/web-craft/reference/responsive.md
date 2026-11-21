# Responsive

Adaptation is rethinking the experience for a new context, not scaling pixels. Keep core functions and the same information architecture on every size.

## Breakpoints

Write mobile-first with `min-width`. Let content decide the breaks: start narrow, stretch until the design breaks, add a breakpoint there. Three usually suffice. Prefer container queries for components used in different contexts.

## Detect input, not only size

```css
@media (pointer: coarse) { .button { padding: 12px 20px; } }
@media (hover: hover) { .card:hover { transform: translateY(-2px); } }
```

Never put functionality behind hover. Touch users cannot hover.

Touch targets: aim for 44x44px. WCAG 2.2 AA (SC 2.5.8) requires at least 24x24 CSS px unless an exception applies.

## Safe areas

```html
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
```
```css
.footer { padding-bottom: max(1rem, env(safe-area-inset-bottom)); }
```

## Images

Use `srcset` with width descriptors and `sizes`. Use `<picture>` when the crop changes, not only the resolution. Give every image dimensions or `aspect-ratio`.

## Patterns

- **Navigation:** drawer or bottom bar on phones, compact on tablets, full labels on desktop.
- **Data tables:** keep a real table in a scroll container when users compare columns, with the first column sticky if useful. Use cards only when they do not compare columns.
- **Disclosure:** `<details>` and `<summary>` for content that can collapse.
- **Desktop:** use the horizontal space with a `max-width`; do not stretch to 4K.

## Overflow traps

- Flex and grid children holding truncated text need `min-width: 0`.
- `sr-only` labels are absolutely positioned and can escape a scroll box with no positioned ancestor, widening the whole page. Make the scroll container `position: relative`.
- Measure `document.documentElement.scrollWidth` against the viewport in a real browser. jsdom cannot see this.

## Custom controls

Sliders, drag surfaces and scrollable strips can pass every width check and still fail by touch.

- Code tells: mouse-only handlers, no `touch-action` on a pointer-driven surface, drag state nothing clears on `pointercancel`, `lostpointercapture` or `blur`.
- Exercise it: tap, drag to completion, swipe across it along the page's scroll axis. Screenshots verify layout, never a gesture.

## Verify

Check 320px, 390px, tablet, desktop and very wide; both orientations; touch, mouse and keyboard; slow network. DevTools emulation misses real touch, performance and browser chrome, so name what stayed untested.
