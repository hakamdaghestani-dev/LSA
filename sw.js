// Merkt sich nur Kartenbilder auf dem Geraet; Seite und Daten werden immer frisch geladen.
var CACHE = 'karten-v1';
var MAX = 3000;
var KARTEN = /\/tiles\/(karte|luftbild)\/|wmts_basemapde|\/dop_wms/;

self.addEventListener('fetch', function(e){
  if (e.request.method !== 'GET' || !KARTEN.test(e.request.url)) return;
  e.respondWith(caches.open(CACHE).then(function(c){
    return c.match(e.request).then(function(treffer){
      return treffer || fetch(e.request).then(function(r){
        if (r.ok || r.type === 'opaque'){
          c.put(e.request, r.clone()).then(function(){
            return c.keys().then(function(k){ if (k.length > MAX) return c.delete(k[0]); });
          }).catch(function(){});
        }
        return r;
      });
    });
  }));
});
