# Operate surfaces

App UI, admin dashboards, settings, data tables, tools: anything where the user is in a task. Read surfaces take the typography and consistency rules below; their measure and navigation matter more than component density.

## The test

Can someone who uses tools of this category trust the interface immediately, or must they pause at every subtly-off component? The failure here is not flatness but strangeness without purpose: over-decorated buttons, mismatched form controls, gratuitous motion, display fonts in labels, invented controls for standard tasks. The tool should disappear into the task.

The visual direction lends four things only: type, palette, density and one signature detail. It never supplies the layout, the navigation model or the controls. A grey screen with one accent is the category default, not restraint: color can do real work in the shell, state, data series and selection.

## Typography

- One well-tuned sans family is often right for headings, buttons, labels, body and data.
- Use a fixed rem scale, not fluid type. A clamp-sized heading does not serve product UI.
- Keep the scale tight: 1.125-1.2 between steps.
- Prose stays at 65-75ch. Data and compact UI can be denser.

## Color

- Standardize the state vocabulary: hover, focus, active, disabled, selected, loading, error, warning, success, info.
- Use the accent for primary actions, current selection and state, not decoration.
- Use a second neutral layer for sidebars, toolbars and panels.

## Components

- Every interactive component has default, hover, focus, active, disabled, loading and error states.
- Use skeletons for loading content, not spinners in the middle of it.
- Empty states teach the interface. "Nothing here" is not enough.
- Keep one button shape, one form-control vocabulary and one icon style across screens. If "Save" looks different in two places, one is wrong.
- Overlays escape their container. A dropdown inside an `overflow: hidden` or `overflow: auto` ancestor gets clipped; use `<dialog>`, the popover API, `position: fixed` or a portal.

## Layout and motion

- Responsive behavior is structural: collapse the sidebar, adapt the table, change columns at breakpoints.
- Most transitions take 150-250 ms. Motion conveys state, feedback or reveal, nothing else. No orchestrated page-load sequences.

## Avoid

- Reinventing standard controls for flavor (custom scrollbars, unusual form controls, non-standard modals).
- Heavy color or full-saturation accents on inactive states.
- A modal as first thought. Try inline or progressive alternatives first.

## Allowed here, unlike on brand pages

- System fonts and familiar sans defaults.
- Standard navigation: top bar with side nav, breadcrumbs, tabs, command palette.
- Density: tables with many rows, panels with many labels.
- Consistency over surprise. Save delight for moments, not pages.
