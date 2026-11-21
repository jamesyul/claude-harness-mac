# Motion

Use motion to explain state, relationship and hierarchy, or to create one authored moment the surface has earned. Motion without purpose is debt.

On Persuade and Experience, prefer one rehearsed focal sequence to repeated section reveals. On Operate and Read, motion serves feedback and continuity; users do not wait for page-load choreography.

## Find the job

Add motion only where it acknowledges an action, makes a state change or spatial relationship legible, preserves continuity, or directs attention at a meaningful moment. A generic fade-and-rise, hover lift, parallax layer or scroll reveal is not a reason.

## Timing

| Duration | Use |
|---|---|
| 100-150 ms | Immediate feedback |
| 150-300 ms | Routine state change |
| 300-500 ms | Layout, overlay or view transition |
| 500-800 ms | Deliberate focal entrance |

Exit faster than entrance. Use deceleration such as `cubic-bezier(0.16, 1, 0.3, 1)` for arrivals. Do not use bounce or elastic curves by reflex. Long feedback feels like latency.

## Implement

- CSS transitions and keyframes for state and bounded sequences.
- Web Animations API or the project's motion library for interruption and dynamic values.
- View Transitions when continuity across states is the point.
- Scroll-driven motion only when the scroll relationship carries meaning, with a fallback.
- No new dependency for an effect the stack can already express.
- Keep content visible by default, so a failed script does not hide the page.
- Avoid animating `width`, `height`, `top`, `left` and margins. Use transforms or FLIP.
- Bound blur, filter and shadow work to small isolated regions. Apply `will-change` only during a known animation.
- Stagger only lists that appear as lists, and cap the total delay.

## Accessibility

Every animation has a `prefers-reduced-motion` path: remove or reduce movement, keep opacity, color and state changes that carry meaning. A global `0.01ms` kill destroys useful feedback. Stop nonessential loops when offscreen or hidden.

## Verify

Every animation explains feedback, state or relationship, or is the one focal moment. Interruption and repeated use work. Keyboard and mobile paths stay usable. Removing any animation would lose meaning, not just decoration.
