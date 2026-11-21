---
name: bootstrap-5
description: Build responsive, accessible UIs with Bootstrap 5.3 (latest stable 5.3.8) and Bootstrap Icons 1.13. Use when the user mentions Bootstrap, BS5, bootstrap.min.css, data-bs-* attributes, navbar/modal/offcanvas/cards/grid, Bootstrap dark mode (data-bs-theme), customizing Bootstrap with Sass or CSS variables, or migrating from Bootstrap 4. Triggers also in Spanish ("con bootstrap", "maquetar con bootstrap").
---

# Bootstrap 5.3

Versions verified 2026-09-26: `bootstrap@5.3.8` (npm `latest`), `bootstrap-icons@1.13.1`, `@popperjs/core@2.11.8`.
No v6 release exists yet. Before starting a new project, re-check with `npm view bootstrap version` and update the CDN URLs and SRI hashes below if it changed.

## 1. Pick an install method

| Scenario | Method |
|---|---|
| Static site / prototype / GitHub Pages | CDN (below) |
| Build tool (Vite, Angular, etc.) and need theming | `npm i bootstrap @popperjs/core` + Sass |
| Only need CSS variables tweaks | CDN or npm CSS + override CSS variables |

### CDN (with SRI, computed from jsDelivr)
```html
<!doctype html>
<html lang="en" data-bs-theme="auto">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Page title</title>
  <link rel="stylesheet"
        href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/css/bootstrap.min.css"
        integrity="sha384-sRIl4kxILFvY47J16cr9ZwB07vP4J8+LH7qKQnuqkuIAvNWLzeN8tE5YBujZqJLB"
        crossorigin="anonymous">
  <link rel="stylesheet"
        href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.13.1/font/bootstrap-icons.min.css"
        integrity="sha384-CK2SzKma4jA5H/MXDUU7i1TqZlCFaD4T01vtyDFvPlD97JQyS+IsSh1nI2EFbpyk"
        crossorigin="anonymous">
  <link rel="stylesheet" href="./css/styles.css"> <!-- custom overrides AFTER bootstrap -->
</head>
<body>
  ...
  <script src="https://cdn.jsdelivr.net/npm/bootstrap@5.3.8/dist/js/bootstrap.bundle.min.js"
          integrity="sha384-FKyoEForCGlyvwx9Hj09JcYn3nv7wiPVlz7YYwJrWVcXK/BmnVDxM+D2scQbITxI"
          crossorigin="anonymous"></script>
  <script src="./js/main.js"></script>
</body>
</html>
```
`bootstrap.bundle` already includes Popper. Do not load Popper separately with the bundle. No jQuery.

### npm + Sass (Vite example)
```scss
// src/styles/main.scss
// 1. Overrides first
$primary: #4f46e5;
$enable-shadows: true;
$enable-negative-margins: true;

// 2. Import Bootstrap
@import "bootstrap/scss/bootstrap";

// 3. Custom rules after
```
```js
// src/main.js
import './styles/main.scss';
import * as bootstrap from 'bootstrap'; // or import only what you use:
// import Modal from 'bootstrap/js/dist/modal';
```
Dart Sass shows deprecation warnings for Bootstrap 5.3's `@import` and global functions. These are harmless. Silence them in Vite:
```js
// vite.config.js
export default {
  css: { preprocessorOptions: { scss: {
    quietDeps: true,
    silenceDeprecations: ['import', 'global-builtin', 'color-functions', 'mixed-decls'],
  } } },
};
```

## 2. Core rules
- Mobile-first breakpoints: `sm` 576, `md` 768, `lg` 992, `xl` 1200, `xxl` 1400 px.
- Grid: `.container` > `.row` > `.col-*`. Use `.row-cols-{bp}-{n}` for equal cards and `.g-*`/`.gx-*`/`.gy-*` for gutters. Never nest `.row` without a `.col` parent.
- Use layout helpers before custom CSS: `.d-flex`, `.hstack`, `.vstack`, `.gap-*`, `.justify-content-*`, `.align-items-*`, `.order-*`, `.ms-auto`.
- Spacing scale is 0–5 (`.p-3`, `.mt-lg-5`). Logical names: `ms`/`me` = start/end (RTL-safe), not `ml`/`mr` (BS4).
- Colors: `.text-bg-primary` (contrast-safe bg+text), `.bg-body-tertiary`, `.text-body-secondary`, `.link-*`, `.link-underline-*`, `.link-offset-*`, `.bg-opacity-*`.
- Utilities from 5.3: `.icon-link`, `.focus-ring`, `.z-*`, `.object-fit-*`, `.bg-*-subtle`, `.border-*-subtle`, `.text-*-emphasis`.
- Prefer customizing via CSS variables (`--bs-primary`, `--bs-body-font-family`, component vars like `--bs-btn-*`) when not using Sass.
- Keep overrides in your own stylesheet loaded after Bootstrap. Never edit `bootstrap.min.css`.

## 3. Color modes (dark mode)
- Set on `<html data-bs-theme="light|dark">` or any element to scope it.
- Auto mode with persistence (put in `<head>` to avoid a flash):
```html
<script>
  (() => {
    const stored = localStorage.getItem('theme');
    const prefersDark = matchMedia('(prefers-color-scheme: dark)').matches;
    const theme = stored || (prefersDark ? 'dark' : 'light');
    document.documentElement.setAttribute('data-bs-theme', theme);
  })();
</script>
```
```js
// Toggle button
document.querySelector('#themeToggle')?.addEventListener('click', () => {
  const html = document.documentElement;
  const next = html.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark';
  html.setAttribute('data-bs-theme', next);
  localStorage.setItem('theme', next);
});
```
- Use theme-aware classes (`.bg-body`, `.text-body`, `.bg-body-tertiary`, `*-subtle`, `*-emphasis`) instead of `.bg-light`/`.text-dark`, which do not adapt.

## 4. JavaScript components
- Data API works without JS code: `data-bs-toggle="modal" data-bs-target="#id"`.
- Opt-in components that MUST be initialized manually: tooltips and popovers.
```js
document.querySelectorAll('[data-bs-toggle="tooltip"]')
  .forEach(el => bootstrap.Tooltip.getOrCreateInstance(el));
document.querySelectorAll('[data-bs-toggle="popover"]')
  .forEach(el => bootstrap.Popover.getOrCreateInstance(el));
```
- Programmatic: `bootstrap.Modal.getOrCreateInstance('#myModal').show()`.
- Events: `el.addEventListener('hidden.bs.modal', ...)`.
- Form validation pattern: `<form class="needs-validation" novalidate>`, then on submit check `form.checkValidity()`, call `preventDefault()` if invalid, and add `.was-validated`.

## 5. Accessibility checklist
- Navbar toggler needs `aria-controls`, `aria-expanded`, `aria-label`.
- Modals: `aria-labelledby` pointing to `.modal-title`, `tabindex="-1"`. Don't nest modals.
- Icon-only buttons: `aria-label`, and put `aria-hidden="true"` on the `<i class="bi ...">`.
- Use `.visually-hidden` / `.visually-hidden-focusable` (not BS4 `.sr-only`).
- Include a "Skip to content" link using `.visually-hidden-focusable`.
- Verify contrast of custom `$primary` against white and `$body-bg` (WCAG AA 4.5:1). Bootstrap's `.text-bg-*` handles the pairing.

## 6. Common components (snippets to adapt)
Responsive navbar:
```html
<nav class="navbar navbar-expand-lg bg-body-tertiary">
  <div class="container">
    <a class="navbar-brand" href="#">Brand</a>
    <button class="navbar-toggler" type="button" data-bs-toggle="collapse" data-bs-target="#mainNav"
            aria-controls="mainNav" aria-expanded="false" aria-label="Toggle navigation">
      <span class="navbar-toggler-icon"></span>
    </button>
    <div class="collapse navbar-collapse" id="mainNav">
      <ul class="navbar-nav ms-auto">
        <li class="nav-item"><a class="nav-link active" aria-current="page" href="#">Home</a></li>
        <li class="nav-item"><a class="nav-link" href="#features">Features</a></li>
      </ul>
    </div>
  </div>
</nav>
```
Card grid:
```html
<div class="row row-cols-1 row-cols-md-2 row-cols-lg-3 g-4">
  <div class="col">
    <article class="card h-100">
      <img src="./assets/img/a.webp" class="card-img-top" alt="..." width="600" height="400" loading="lazy">
      <div class="card-body">
        <h3 class="card-title h5">Title</h3>
        <p class="card-text">Text</p>
        <a href="#" class="btn btn-primary">Action</a>
      </div>
    </article>
  </div>
</div>
```

## 7. Migrating from Bootstrap 4
- `ml-*`/`mr-*`/`pl-*`/`pr-*` become `ms-*`/`me-*`/`ps-*`/`pe-*`; `float-left` becomes `float-start`; `text-left` becomes `text-start`.
- `data-toggle` becomes `data-bs-toggle` (all data attributes get the `bs-` prefix).
- `.sr-only` becomes `.visually-hidden`; `.badge-primary` becomes `.text-bg-primary`; `.form-group` is gone (use `.mb-3`).
- `.custom-select` becomes `.form-select`; `.custom-control`/`.custom-checkbox` become `.form-check`.
- `.close` becomes `.btn-close`; `.no-gutters` becomes `.g-0`; `.media` is removed (use flex utilities).
- jQuery is removed: rewrite `$('#x').modal('show')` as `bootstrap.Modal.getOrCreateInstance('#x').show()`.

## 8. Anti-patterns
- Loading `bootstrap.min.js` without Popper (dropdowns/tooltips break). Use the bundle.
- Mixing Bootstrap with Tailwind in the same page (class conflicts, double reset).
- Writing a custom CSS class for something a utility already does.
- Hard-coded colors in custom CSS. Use `var(--bs-*)` so dark mode keeps working.
- Absolute asset paths (`/css/...`). They break on GitHub Pages sub-paths; use `./css/...`.
