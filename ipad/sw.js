/* Service worker : mise en cache pour un usage hors ligne.
   Réseau d'abord (pour recevoir les mises à jour), cache en secours. */
var CACHE = 'caviardage-ipad-v1.1.0';
var FICHIERS = ['./', 'index.html', 'style.css', 'app.js', 'moteur.js', 'outils.js', 'manifest.webmanifest',
  'icons/icon-180.png', 'icons/icon-192.png', 'icons/icon-512.png',
  'vendor/mupdf/mupdf.js', 'vendor/mupdf/mupdf-wasm.js', 'vendor/mupdf/mupdf-wasm.wasm'];

self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(FICHIERS); }));
  self.skipWaiting();
});
self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (cles) {
    return Promise.all(cles.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }));
  self.clients.claim();
});
self.addEventListener('fetch', function (e) {
  if (e.request.method !== 'GET') return;
  e.respondWith(
    fetch(e.request).then(function (rep) {
      if (rep && rep.status === 200) {
        var copie = rep.clone();
        caches.open(CACHE).then(function (c) { c.put(e.request, copie); });
      }
      return rep;
    }).catch(function () { return caches.match(e.request, { ignoreSearch: true }); })
  );
});
