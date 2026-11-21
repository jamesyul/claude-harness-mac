# Polish

Polish is refinement, never a concealed redesign. Preserve the existing design, content, behavior and everything outside scope. If the concept is wrong, say so.

## 1. Establish the system

Read the tokens, shared components and neighboring flows. Classify each drift before fixing it:

- **Missing token:** the system needs a reusable value.
- **One-off implementation:** an existing shared component should replace it.
- **Conceptual mismatch:** the flow or hierarchy differs from comparable areas.
- **Local defect:** the implementation is incomplete.

Fix the cause at the narrowest correct level. Do not create a system abstraction for one local exception.

## 2. Triage, in this order

1. Broken or blocked tasks, data loss, misleading state, inaccessible paths.
2. Missing loading, empty, error, success, disabled and permission states.
3. Flow, hierarchy, responsive and design-system drift.
4. Visual and motion inconsistencies.
5. Code and asset cleanup.

Do not perfect one corner while the rest stays below the same bar.

## 3. Polish the whole path

- **Flow:** match neighboring terms, save behavior and patterns. Make the primary task and current state obvious. Arrival, transition, empty and recovery paths connect.
- **Layout and type:** align to the grid and spacing scale, optically as well as mathematically. Keep same-role type identical. Test wrapping, translation, zoom and font loading.
- **Color and icons:** use semantic tokens. Verify text, control and focus contrast in every state. Keep one icon family and weight. Prevent image layout shift.
- **Interaction:** every control has default, hover, focus, active, disabled, loading, error and success behavior. Keep visible focus, logical tab order and labels. Do not add animation to make polish visible.
- **Content and code:** consistent terms and capitalization. Remove debug output, dead code, unused imports and obsolete styles. Replace custom implementations where a shared component owns the pattern.

## 4. Verify and finish

Walk the path again with mouse, keyboard and touch where applicable:

- Mobile, intermediate and wide layouts.
- Loading, empty, error, success, disabled, long-content and missing-content states.
- Zoom, contrast, focus, semantics and screen-reader names.
- Console errors, layout shift and image loading.
- Agreement with neighboring features and the requested scope.

Finish by reading the source diff: remove accidental churn, orphaned code and temporary files. Report anything you could not check.
