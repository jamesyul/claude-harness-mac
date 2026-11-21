# Harden

A design that only works with perfect data is not finished. Test the interface against the inputs, errors, languages and networks real users bring.

## Text

```css
.flex-item { min-width: 0; }                 /* lets it shrink below content size */
.wrap { overflow-wrap: break-word; }
.clamp { display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
```

Test 100+ character names, empty values, a single character, accents, emoji and very large numbers. Containers grow with text; no fixed widths on text.

## Languages

- Budget 30-40% extra space for translations. Test the longest language.
- Use `Intl.DateTimeFormat` and `Intl.NumberFormat`, not hand-built dates, numbers or currency. `1,000` and `1.000` mean different things across locales.
- Use the i18n library for plurals. `item${count !== 1 ? 's' : ''}` works only in English.
- Use logical properties (`margin-inline-start`, `padding-inline`) so RTL stays possible.
- If the project targets RTL or Arabic-script languages, test them for real and preserve the Zero-Width Non-Joiner (U+200C).

## Errors

| Case | Show |
|---|---|
| Validation or 400 | Inline errors near the field, keeping user input |
| 401 | Redirect to login, returning to the same place |
| 403 | Permission message saying why |
| 404 | Not-found state with a way forward |
| 429 | Rate-limit message with when to retry |
| 500 or network | What happened and a retry button |

One failing component must not block the whole interface. Client-side validation is a convenience: the server always validates too.

## States

- **Empty:** first use, no results, active filters, no permission, failure. Each gets its own message and next action.
- **Loading:** initial, pagination, refresh. Say what is loading.
- **Large data:** 1000+ rows and 50+ options. Paginate or virtualize, with search or filters.
- **Concurrent actions:** disable submit while pending to prevent a double submit. Handle race conditions. Roll back failed optimistic updates.
- **Permissions:** no view, no edit, read-only, with a clear reason.

## Interrupted gestures

For custom sliders and drag surfaces: a second pointer does not hijack the drag. `pointercancel`, `lostpointercapture`, release outside and window `blur` all clear the dragging state. The next drag works without a reload.

## Resilience

- Clean up listeners, timers and subscriptions; abort pending requests on unmount.
- Debounce search input.
- Do not rely on color alone. Test forced-colors mode.
- Keep logical tab order, focus management in dialogs, skip links on long pages, and live regions for dynamic changes.

## Verify

Try long text, emoji, offline, throttled network, forced API errors, removed data and ten rapid clicks on submit. Report what you ran and what stayed untested.
