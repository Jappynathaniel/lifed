// Supabase's default sign-in link ends in #access_token=... The fragment never reaches the server, so
// copy the token into the Continue form and drop it from the address bar. If Supabase sent the person
// to the home page instead (no redirect URL allowed), pass the fragment on to /auth/confirm.
(function () {
  var h = new URLSearchParams(location.hash.slice(1));
  var t = h.get("access_token");
  if (!t) return;
  var f = document.getElementById("access_token");
  if (!f) { location.replace("/auth/confirm" + location.hash); return; }
  f.value = t;
  history.replaceState(null, "", location.pathname);
})();
