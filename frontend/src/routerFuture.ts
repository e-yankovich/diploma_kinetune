// React Router v7 behaviour, switched on now: no deprecation warnings, and
// no change in behaviour when the project moves to v7. Used by the app and
// by every router in the tests, so both behave the same.
//   v7_startTransition: navigation state updates run in React.startTransition
//   v7_relativeSplatPath: relative links inside "*" routes resolve from the
//     route itself (our only "*" route, the 404 page, has absolute links)
export const routerFuture = {
  v7_startTransition: true,
  v7_relativeSplatPath: true,
} as const;
