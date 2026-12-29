/** Runs in the head before the first paint, like the theme script beside it (30 Dec 2026).
 *
 *  The server decides who may read or change anything: without a sign-in it answers 401. This script only sends the
 *  browser to the sign-in form: at once when nobody has signed in on it yet, and later, whenever a sign-in has ended.
 *  A local copy of the app skips the first check, because a server on the same computer asks for no password. */
export const SIGN_IN_GUARD = `(function(){try{
var form='/login',h=location.hostname;
function ask(){if(location.pathname===form)return;document.documentElement.style.visibility='hidden';location.replace(form+'?next='+encodeURIComponent(location.pathname+location.search+location.hash));}
if(h!=='localhost'&&h!=='127.0.0.1'&&!/(?:^|; )ta_in=1/.test(document.cookie))ask();
var f=window.fetch;
window.fetch=function(){return f.apply(this,arguments).then(function(r){if(r.status===401&&r.headers.get('x-login')==='needed')ask();return r;});};
}catch(e){}})();`;
