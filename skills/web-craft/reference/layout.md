# Layout

Layout turns product priority into reading order, grouping, rhythm and usable space. Diagnose the structural problem before moving boxes.

Persuade and Experience may use asymmetric or disruptive composition when the visual direction earns it. On Operate and Read, predictable structure and stable density are features.

## Assess first

Answer each with rendered or source evidence:

- **Reading order:** with detail blurred (squint test), can you identify the primary element, the secondary element and the major groups, in order?
- **Grouping:** are related items close and distinct groups separated, or are containers compensating for weak proximity?
- **Rhythm:** do tight and generous intervals create a cadence, or does one spacing value give everything equal weight?
- **Structure:** does the layout match the content? Are repeated cards or columns truly equivalent, or a framework default?
- **Density:** does the information per region fit use frequency, decision complexity and mode?
- **Adaptation:** at narrow, intermediate, wide and zoomed sizes, what reorders, collapses, wraps or scrolls? Do DOM and focus order still match visual order?
- **Extremes:** do long content, empty states, overlays, sticky elements and small touch targets break the structure?

## Before editing, name

The primary reading or task path; what belongs together and what must separate; which element leads; the intended density; how the structure changes across sizes and content extremes. Then choose the simplest model that expresses those relationships.

## Apply

- Group by meaning. Use proximity before adding containers or decoration.
- Use a documented spacing scale, not one-off values. A 4-unit base gives the useful middle steps an 8-only scale misses.
- Let hierarchy follow product priority, not framework defaults.
- Make responsive behavior structural: reorder, collapse or reflow based on what stays important.
- Prefer container queries when one component appears in different contexts.
- Use `gap` for sibling rhythm when it expresses the relationship better than child margins.
- Keep touch targets usable even when the visible mark is small.
- Use depth only when it clarifies state or hierarchy.
- Make optical corrections only after looking at the render.

Variation is not a goal. Repetition supports recognition; break it only when content or priority changes.

## Verify

The squint test passes. The task path stays clear at every size. Long text, empty states, localization, zoom and dynamic content do not break the structure. Keyboard, touch and assistive-technology order match visual order.
