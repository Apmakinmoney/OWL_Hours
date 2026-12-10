/* Owl Hours 4.0 offline support.
   App files (page, icons): open instantly from this phone's saved copy, then quietly refresh it in the background.
   Data files (.json): always try the network first so numbers are fresh; fall back to the saved copy offline. */
var CACHE="owl-hours-v5.1.20";
var SHELL=["./","index.html","manifest.webmanifest","icon-180.png","icon-192.png","icon-512.png"];
self.addEventListener("install",function(e){e.waitUntil(caches.open(CACHE).then(function(c){return c.addAll(SHELL)}).then(function(){return self.skipWaiting()}))});
self.addEventListener("activate",function(e){e.waitUntil(caches.keys().then(function(k){return Promise.all(k.filter(function(n){return n!==CACHE}).map(function(n){return caches.delete(n)}))}).then(function(){return self.clients.claim()}))});
function save(key,res){if(res&&res.ok){var copy=res.clone();caches.open(CACHE).then(function(c){c.put(key,copy)})}return res}
self.addEventListener("fetch",function(e){
  var req=e.request;if(req.method!=="GET")return;
  var url=new URL(req.url);if(url.origin!==location.origin)return;
  var key=url.origin+url.pathname;
  if(/\.json$/.test(url.pathname)){
    e.respondWith(fetch(req).then(function(r){return save(key,r)}).catch(function(){return caches.match(key)}));
    return;
  }
  /* 5.1.17 (CEO): the page itself (and app code) is network-first so phones never get stuck on an old version;
     the saved copy is only used offline. Icons and other files stay cache-first. */
  if(req.mode==="navigate"||/\/(index\.html)?$/.test(url.pathname)||/\.(js|css)$/.test(url.pathname)){
    e.respondWith(fetch(req,{cache:"no-cache"}).then(function(r){return save(key,r)}).catch(function(){return caches.match(key).then(function(h){return h||caches.match(url.origin+url.pathname.replace(/[^/]*$/,"")+"index.html")})}));
    return;
  }
  var net=fetch(req).then(function(r){return save(key,r)});
  e.respondWith(caches.match(key).then(function(hit){
    if(hit){e.waitUntil(net.catch(function(){}));return hit}
    return net.catch(function(){return caches.match(url.origin+url.pathname.replace(/[^/]*$/,"")+"index.html")});
  }));
});
