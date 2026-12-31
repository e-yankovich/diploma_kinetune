// An empty page for a short moment on the first load (the login is checked, the
// file of a screen without the shell is loading); empty avoids a flash.
export function PageFallback() {
  return <main className="auth-wait" id="main" aria-busy="true" />;
}
