/* RosmarOps visit counter (GTM-111). Sends this page's path, the referrer's domain and the channel (GTM-220), once, when the page is
   actually seen, to /wp-json/rosmarops/v1/visits on this same site. Nothing else: no cookie, no storage, no
   identifier. The server keeps only a count per day, page, language and kind of referrer, and an hourly total with none of these, deleted after 48 hours.
   On since the privacy policy texts were signed (Albert, 07-11): ON must match ROSMAROPS_VISITS_ON in
   wp/mu-plugins/rosmarops-downloads.php.
   GTM-126: the team's own browsers are not counted. A page opened with ?rosmarops_internal=1, or a browser marked
   by consent.js (the key rosmarops_internal in localStorage, read only), sends nothing; ?rosmarops_internal=0 counts.
   GTM-178: an automated browser sends no visit: navigator.webdriver is true, or the user agent says HeadlessChrome.
   GTM-240: instead, it sends only {"d": "webdriver"}, with no path, referrer or channel, and the server adds one to
   that day's total of automated browsers.
   GTM-220: also the channel a link was shared on, from ?via= in this page's address, or ?utm_source= when there is no
   via, in lowercase (v; empty when there is none). The server keeps it only if it is on its closed list, else "other".
   Nothing about it is kept in the browser. */
(function () {
  var ON = true;
  if (!ON || !window.fetch || window.rosmaropsVisit) return;
  var automated = false;
  try {
    automated = navigator.webdriver === true || String(navigator.userAgent).indexOf('HeadlessChrome') !== -1;
  } catch (e) { /* no navigator: count */ }
  var mark = null;
  try { mark = new URLSearchParams(location.search).get('rosmarops_internal'); } catch (e) { mark = null; }
  if (mark === '1') return;
  if (mark !== '0') {
    try { if (window.localStorage.getItem('rosmarops_internal') === '1') return; } catch (e) { /* no storage: count */ }
  }
  window.rosmaropsVisit = true; // one count per page view, even if the script is included twice
  var sent = false;
  function send() {
    if (sent || document.visibilityState !== 'visible') return;
    sent = true;
    if (automated) {  // GTM-240: only that an automated browser opened a page; nothing about it
      post({ d: 'webdriver' });
      return;
    }
    var host = '';
    try { if (document.referrer) host = new URL(document.referrer).hostname; } catch (e) { host = ''; }
    var via = '';
    try {
      var q = new URLSearchParams(location.search);
      via = String(q.get('via') || q.get('utm_source') || '').toLowerCase().slice(0, 40);
    } catch (e) { via = ''; }
    post({ p: location.pathname, r: host, v: via });
  }
  function post(body) {
    var m = /^\/(es|ca)\//.exec(location.pathname);
    var base = m ? '/' + m[1] : '';
    fetch(base + '/wp-json/rosmarops/v1/visits', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      credentials: 'same-origin',
      keepalive: true
    }).catch(function () {});
  }
  if (document.visibilityState === 'visible') send();
  else document.addEventListener('visibilitychange', send);
})();
