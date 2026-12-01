---
paths: web/**
---

# Frontend rules (`web/`)

## Component structure

- Write function components with hooks only; do not add class components, except error boundaries.
- Keep one exported component per file, and name the file after the component in PascalCase, such as `ShipmentTable.tsx`.
- Group code by feature under `web/src/features/<feature>/` (for example `shipments`, `tracking`, `billing`). Put only truly cross-feature pieces in `web/src/components/`.
- Pin each dependency in `web/package.json` to one exact version.
- Keep presentational components free of data fetching. Fetch in a feature-level container or hook and pass plain props down.
- Do not call `fetch` directly in components. Go through the typed API client in `web/src/api/`, so request errors, auth headers and tenant scoping are handled in one place.
- Split a component when it exceeds roughly 200 lines or mixes more than one concern. Extract logic into a custom hook named `useXxx`.
- Wrap each route-level page in an error boundary that reports to Sentry, so one failing widget does not blank the whole storefront.
- Never read the tenant ID from the URL or `localStorage` inside a component. Use the `useTenant()` hook, because it is the only source that is validated against the session.

## State

- Treat server data as cache, not as app state. Use TanStack Query for anything that comes from the API, and do not copy query results into `useState` or a global store.
- Define query keys through the factory in each feature's `queries.ts`, and always include the tenant ID in the key. A missing tenant ID lets one tenant's cached data appear in another tenant's session after a tenant switch.
- Keep state as local as possible. Reach for context or the global store only when two distant components genuinely share it.
- Store URL-shareable state, such as filters, sort order and pagination on the shipment list, in search params, not in component state. Support links that customers paste into support tickets.
- Do not derive values in an effect and store them in state. Compute them during render, or use `useMemo` if the computation is expensive.
- Use optimistic updates only for low-risk actions, such as marking a notification read. For status changes on shipments, wait for the server response.

## Accessibility

- Use semantic elements first: `button` for actions, `a` for navigation, `table` for tabular data. Do not attach click handlers to `div` or `span`.
- Give every form control a visible `<label>` associated with it, and connect error messages with `aria-describedby`.
- Make every interactive element reachable and operable by keyboard, with a visible focus ring. Do not remove `outline` without providing a replacement.
- Convey shipment status with text or an icon label in addition to color, because status colors alone fail for color-blind users.
- Announce asynchronous updates, such as live tracking changes and save results, in an `aria-live="polite"` region.
- Move focus into a modal when it opens, trap it while it is open, and return it to the trigger on close. Use the shared `Dialog` component rather than building your own.
- Provide meaningful `alt` text for informative images, and an empty `alt=""` for decorative ones.

## Styling

- Style with Tailwind utility classes and the design tokens in `tailwind.config.ts`. Do not hard-code hex colors or pixel spacing values in components.
- Use the shared `Button`, `Input` and `Dialog` components from `web/src/components/ui/`. Extend them with variants instead of restyling them locally.
- Do not use inline `style` props except for values that are truly dynamic, such as a progress bar width.
- Design mobile-first. Couriers use the storefront on phones in vans, so write the base styles for small screens and add `sm:` and `md:` overrides after.
- Support dark mode through the token variables, not by duplicating classes with `dark:` in every component.
- All text a user can see lives in `web/locales/*.json`; components never contain literal English.

## Performance

- Lazy-load route-level pages with `React.lazy` and `Suspense`, so the initial bundle stays small for customers on slow mobile connections.
- Virtualize lists that can exceed 100 rows, such as the shipment list and tracking event history. Do not render them in full.
- Do not add `useMemo`, `useCallback` or `React.memo` by default. Add them only after measuring a real problem in the React Profiler, because they add complexity and often do not help.
- Debounce search inputs by 300 ms before they trigger an API request, to avoid flooding the API with one request per keystroke.
- Give images explicit `width` and `height` and use `loading="lazy"` below the fold to prevent layout shift.
