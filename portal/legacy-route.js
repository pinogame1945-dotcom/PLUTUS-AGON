// Preserve previously shared URLs for activity profiles and historical sessions.
(() => {
  'use strict';
  const params = new URLSearchParams(location.search);
  if (params.has('session') || /^#(?:member|analysis)=/.test(location.hash)) {
    const target = new URL('./activity/', location.href);
    target.search = location.search;
    target.hash = location.hash;
    location.replace(target.href);
  }
})();
