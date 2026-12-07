// Offline copy of the hosted dashboard. Network first for everything, so a
// new export or new code shows up at once; the cache answers only offline.
// "Network" means asking the server again: GitHub Pages lets a browser keep
// a file for ten minutes, which would otherwise hide a new deploy.
// Data read from the repository's data branch is saved by the page itself.
// Fonts and icons never change, so they come from the cache first.
const CACHE = "fantasy-daily-v3";
const DATA_CACHE = "fantasy-daily-data"; // the page's own, kept
const CORE = [
  "./",
  "index.html",
  "static/style.css",
  "static/app.js",
  "static/data.js",
  "static/hosted.js",
  "static/manifest.webmanifest",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE).then((cache) => Promise.allSettled(CORE.map((url) => cache.add(url))))
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE && k !== DATA_CACHE).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.endsWith("version.json")) return; // always the network
  const immutable = /\/(fonts|icons)\//.test(url.pathname);
  if (immutable) {
    event.respondWith(
      caches.match(request).then(
        (hit) =>
          hit ||
          fetch(request).then((response) => {
            const copy = response.clone();
            caches.open(CACHE).then((cache) => cache.put(request, copy));
            return response;
          })
      )
    );
    return;
  }
  // A page load can't be copied with new options; ask for its address instead.
  const fresh = request.mode === "navigate"
    ? new Request(request.url, { cache: "no-cache", credentials: "same-origin" })
    : new Request(request, { cache: "no-cache" });
  event.respondWith(
    fetch(fresh)
      .then((response) => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put(request, copy));
        }
        return response;
      })
      .catch(() => caches.match(request, { ignoreSearch: true }))
  );
});
