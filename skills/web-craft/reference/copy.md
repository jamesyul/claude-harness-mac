# UX copy

Users must understand what happened, what matters and what to do next. Preserve factual meaning, product terms and brand voice. Ask before changing claims, legal meaning or a term that may be domain-specific.

## Audit the whole path, not isolated strings

Look for ambiguous actions, internal jargon, vague outcomes, missing consequences or recovery, inconsistent terms, redundant intros, text that breaks when translated, and tone that ignores stress or risk.

## For each state, decide

1. The one fact the user needs now.
2. The action available next.
3. Context that changes the decision.
4. The tone for this moment.

Say each idea once. If the heading explains the state, the intro adds something new or disappears.

## By function

**Actions.** Use a verb and object when the outcome is not obvious. Use one noun and verb per concept across the product.

**Destructive actions.** Name the object and consequence. Prefer undo over confirmation when recovery is safe. In a confirmation, name the action on the button instead of `Yes`, `OK` or `Submit`.

**Forms.** Labels are persistent; placeholders are examples only. State format requirements before submission. Validation says what needs attention and how to fix it, near the field, announced accessibly, without blaming the user. Keep user input after an error.

**Errors.** Answer what failed, why (when known and useful), and how to recover. Internal codes are not the primary message. Do not promise a cause the system cannot know. No jokes around privacy, payment, deletion or blocked work.

**Loading.** Name the real operation. Show real progress when available; never invent it.

**Empty states.** Tell apart first use, no results, active filters, no permission and failure. Explain the state and offer the next useful action.

**Success.** Confirm the outcome briefly. Mention the next consequence only if it changes what the user should do.

**Help.** Helper text answers an implicit question instead of restating the control. Link text makes sense out of context. Icon-only controls have accessible names.

## Localization and accessibility

- Write complete translatable messages, not concatenated fragments.
- Keep variables structured so translators can reorder them. Use the i18n library for plurals.
- Allow text expansion instead of abbreviating early.
- Alt text conveys the image's information; decorative images use empty alt.
- Screen-reader names match visible labels.

## Verify

Read the flow in context: understandable without product knowledge, actionable at errors and empty states, consistent terms, usable at 200% zoom with long names and translated text. The final copy is as short as it can be without losing meaning or recovery.
