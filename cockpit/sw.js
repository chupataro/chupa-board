importScripts("https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.sw.js");
// 最新の内容を常にネットから取る（オフライン時だけ前回の表示を使う）
self.addEventListener('install',e=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET'||new URL(e.request.url).origin!==location.origin)return;
  e.respondWith(fetch(e.request).then(r=>{const c=r.clone();caches.open('gc1').then(x=>x.put(e.request,c));return r;}).catch(()=>caches.match(e.request)));
});
