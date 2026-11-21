# Technical audit

A code-level report on what is measurable. Do not fix issues here; document them. This is not a design critique: for UX and visual review, use `web-design-guidelines`.

## Score five dimensions, 0-4

**1. Accessibility.** Contrast, `prefers-reduced-motion` path, roles and labels, focus indicators, tab order, keyboard traps, heading hierarchy, landmarks, divs used as buttons, alt text, form labels and errors.
0 fails WCAG A; 1 major gaps; 2 partial; 3 AA mostly met; 4 AA fully met.

**2. Performance.** Layout thrashing, expensive animations, unoptimized images, missing lazy loading, broad or permanent `will-change`, bundle size and unused dependencies, unnecessary re-renders. Measure before claiming.
0 severe; 1 major; 2 partial; 3 mostly optimized; 4 fast and lean.

**3. Theming.** Hard-coded colors, broken dark mode, wrong or mixed tokens, values that do not update on theme change.
0 hard-coded everything; 1 minimal tokens; 2 inconsistent; 3 minor hard-coded values; 4 full token system.

**4. Responsive.** Fixed widths, touch targets (44x44px recommended, 24x24 CSS px WCAG AA minimum), broken touch gestures, horizontal scroll, text scaling, missing breakpoints.
0 desktop-only; 1 major failures; 2 rough edges; 3 minor issues; 4 all viewports and gestures work.

**5. Implementation integrity.** Repeated shortcuts, design-system drift, misleading or decorative content, structure interchangeable with any other product.
0 systemic drift; 1 repeated failures; 2 several issues; 3 isolated issues; 4 coherent.

## Source scan

Grep these as leads, then verify each hit in context. Report false positives as such. A clean scan does not prove quality.

| Look for | Pattern |
|---|---|
| Hard-coded colors outside token files | `#[0-9a-fA-F]{3,8}\b`, `rgba?\(`, Tailwind `-\[#` |
| Arbitrary Tailwind sizes | `(text\|p\|m\|w\|h)-\[` |
| Removed focus | `outline:\s*(none\|0)`, `outline-none` |
| Forced styles | `!important` |
| Slow transitions | `transition:\s*all`, `transition-all` |
| Gradient text | `background-clip:\s*text`, `bg-clip-text` |
| Thick side borders | `border-(left\|right):\s*[2-9]px`, `border-l-[2-9]` |
| Clickable non-controls | `<(div\|span)[^>]*onClick` |
| Fixed widths | `width:\s*[0-9]{3,}px`, `w-\[[0-9]{3,}px\]` |
| Images without dimensions | `<img` without `width` and `height` |

## Report

| # | Dimension | Score | Key finding |
|---|---|---|---|
| 1-5 | ... | ?/4 | ... |
| | **Total** | **?/20** | Rating band |

Bands: 18-20 excellent, 14-17 good, 10-13 acceptable, 6-9 poor, 0-5 critical.

Then list:

1. **Summary:** score, issue count by severity, top issues.
2. **Findings by severity:** location (file and line), category, impact, standard violated, recommendation.
   - **P0 blocking:** prevents task completion.
   - **P1 major:** significant difficulty or WCAG AA violation. Fix before release.
   - **P2 minor:** annoyance with a workaround.
   - **P3 polish:** no real user impact. Keep these few.
3. **Systemic patterns:** recurring problems that show a gap, such as "hard-coded colors in 15+ components".
4. **What works:** practices to keep.
5. **Not checked:** what needed a browser, device or measurement you did not have.
