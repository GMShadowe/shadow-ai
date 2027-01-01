"""Opens one web page out of sight in macOS's own WebKit, uses it, and prints what happened as JSON.
A program of its own, because WebKit needs a main thread. Input: JSON on stdin."""
import json
import sys
import time

import objc
from AppKit import NSApplication
from Foundation import NSURL, NSDate, NSMakeRect, NSObject, NSRunLoop, NSURLRequest

objc.loadBundle("WebKit", globals(), "/System/Library/Frameworks/WebKit.framework", scan_classes=True)


def _takes_block(cls: bytes, selector: bytes, index: int, *arguments: bytes) -> None:
    objc.registerMetaDataForSelector(cls, selector, {"arguments": {index: {"callable": {
        "retval": {"type": b"v"}, "arguments": {i: {"type": t} for i, t in enumerate((b"^v", *arguments))}}}}})


_takes_block(b"WKContentRuleListStore", b"compileContentRuleListForIdentifier:encodedContentRuleList:completionHandler:", 4, b"@", b"@")

# WebKit hides what went wrong in a file's own scripts ("Script error."), so handlers are wrapped to keep the message.
WATCH = """
window.__shadow = {errors: [], keep(f) { return f && function (e) {
  try { return f.call(this, e); } catch (x) { __shadow.errors.push(x.name + ': ' + x.message); throw x; } }; }};
addEventListener('error', e => { if (e.message !== 'Script error.') __shadow.errors.push(e.message || 'could not load ' + (e.target.src || e.target.href));
  else if (!__shadow.errors.length) __shadow.hidden = true; }, true);
addEventListener('unhandledrejection', e => __shadow.errors.push('unhandled: ' + e.reason));
const __log = console.error; console.error = (...a) => { __shadow.errors.push(a.join(' ')); __log(...a); };
const __add = EventTarget.prototype.addEventListener, __remove = EventTarget.prototype.removeEventListener, __kept = new WeakMap();
EventTarget.prototype.addEventListener = function (type, f, o) {
  if (typeof f !== 'function') return __add.call(this, type, f, o);
  if (!__kept.has(f)) __kept.set(f, __shadow.keep(f));
  return __add.call(this, type, __kept.get(f), o);
};
EventTarget.prototype.removeEventListener = function (type, f, o) { return __remove.call(this, type, __kept.get(f) || f, o); };
"""

DRIVE = """
(async () => {
 try {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const tidy = s => (s || '').replace(/\\s+/g, ' ').trim();
  const shown = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const CLICK = 'button, a, [role=button], [onclick], input[type=button], input[type=submit], input[type=checkbox], input[type=radio], summary, label, select';
  const FIELD = 'input:not([type=button]):not([type=submit]):not([type=checkbox]):not([type=radio]), textarea, [contenteditable=true]';
  const names = e => [e.innerText, e.getAttribute('aria-label'), e.value, e.title, e.placeholder, e.id, e.name, e.dataset.value, e.dataset.key,
    e.id && document.querySelector('label[for="' + CSS.escape(e.id) + '"]')?.innerText].map(tidy).filter(Boolean);
  const find = (what, sel) => {
    const all = [...document.querySelectorAll(sel)].filter(shown), w = tidy(what).toLowerCase();
    return all.find(e => names(e).some(n => n.toLowerCase() === w)) || (w.length > 2 && all.find(e => names(e).some(n => n.toLowerCase().includes(w))));
  };
  const reads = () => {
    const parts = [], walk = n => {
      if (n.nodeType === 3) { const t = tidy(n.data); if (t) parts.push(t); return; }
      if (n.nodeType !== 1 || /^(SCRIPT|STYLE|BUTTON|SELECT|NOSCRIPT|SVG)$/i.test(n.tagName) || !shown(n) && !n.children.length) return;
      if (/^(INPUT|TEXTAREA)$/.test(n.tagName)) { if (!/button|submit|checkbox|radio/.test(n.type) && n.value) parts.push('[' + n.value + ']'); return; }
      n.childNodes.forEach(walk);
    };
    walk(document.body); return parts.join(' | ');
  };
  const labels = () => [...new Set([...document.querySelectorAll(CLICK)].filter(shown).map(e => names(e)[0]).filter(Boolean))].slice(0, 60);
  const steps = %s, done = [], first = labels();
  await wait(300);
  if (__shadow.hidden && !__shadow.errors.length) {
    for (const s of document.querySelectorAll('script:not([src]):not([type=module])')) {
      try { new Function(s.textContent); } catch (x) { __shadow.errors.push(x.name + ' in a script: ' + x.message); }
    }
    if (!__shadow.errors.length) __shadow.errors.push('a script stopped with an error as the page loaded');
  }
  for (const e of document.querySelectorAll('[onclick]')) e.onclick = __shadow.keep(e.onclick);
  const start = reads();
  let before = start;
  for (const step of steps) {
    const type = /^type\\s+(.*?)\\s+(?:in|into)\\s+(.+)$/i.exec(step), key = /^key\\s+(.+)$/i.exec(step);
    const what = step.replace(/^(?:press|click|tap)\\s+/i, '').replace(/^["'](.+)["']$/, '$1');
    const errors = __shadow.errors.length;
    let missing = false;
    const see = /^see\\s+(.+)$/i.exec(step);
    if (see) {
      for (let i = 0; i < 10 && !(reads() + labels()).includes(see[1]); i++) await wait(100);
    } else if (type) {
      const el = find(type[2].replace(/^["'](.+)["']$/, '$1'), FIELD), text = type[1].replace(/^["'](.*)["']$/, '$1');
      if (el) { el.focus(); if ('value' in el) el.value = text; else el.innerText = text;
        el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); } else missing = true;
    } else if (key) {
      const t = document.activeElement || document.body;
      for (const k of ['keydown', 'keypress', 'keyup']) t.dispatchEvent(new KeyboardEvent(k, {key: key[1], bubbles: true}));
    } else {
      const el = find(what, CLICK);
      if (el) { for (const k of ['pointerdown', 'mousedown', 'pointerup', 'mouseup']) el.dispatchEvent(new MouseEvent(k, {bubbles: true})); el.click(); } else missing = true;
    }
    await wait(200);
    const now = reads();
    done.push({step, missing, changed: now !== before, reads: now, labels: labels(), errors: __shadow.errors.slice(errors)});
    before = now;
  }
  const ids = [...document.querySelectorAll('[id]')].map(e => e.id);
  webkit.messageHandlers.shadow.postMessage(JSON.stringify({title: document.title, start, done, errors: __shadow.errors,
    buttons: first,
    fields: [...document.querySelectorAll(FIELD)].filter(shown).map(e => names(e).pop() || e.type).slice(0, 20),
    twice: [...new Set(ids.filter((id, i) => ids.indexOf(id) !== i))].slice(0, 10)}));
 } catch (x) { webkit.messageHandlers.shadow.postMessage(JSON.stringify({problem: 'the page could not be used: ' + x.message})); }
})();
"""


class Listener(NSObject):
    def userContentController_didReceiveScriptMessage_(self, controller, message):
        got.append(str(message.body()))


got: list[str] = []


def _until(ready, seconds: float) -> bool:
    end = time.time() + seconds
    while not ready() and time.time() < end:
        NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(0.03))
    return bool(ready())


def main() -> dict:
    job = json.load(sys.stdin)
    NSApplication.sharedApplication().setActivationPolicy_(2)
    config = WKWebViewConfiguration.alloc().init()
    config.setWebsiteDataStore_(WKWebsiteDataStore.nonPersistentDataStore())
    # macOS slows the timers of a page nobody can see, which would make a working page look stuck.
    for setter in ("_setHiddenPageDOMTimerThrottlingEnabled:", "_setPageVisibilityBasedProcessSuppressionEnabled:"):
        if config.preferences().respondsToSelector_(setter):
            getattr(config.preferences(), setter.replace(":", "_"))(False)
    controller = config.userContentController()
    listener = Listener.alloc().init()
    controller.addScriptMessageHandler_name_(listener, "shadow")
    controller.addUserScript_(WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(WATCH, 0, True))
    rules: list = []
    WKContentRuleListStore.defaultStore().compileContentRuleListForIdentifier_encodedContentRuleList_completionHandler_(
        "shadow-try-page", json.dumps(job["rules"]), lambda made, error: rules.append(made))
    if not _until(lambda: rules, 5) or rules[0] is None:
        return {"problem": "the page's network rules couldn't be set, so it wasn't opened"}
    controller.addContentRuleList_(rules[0])
    view = WKWebView.alloc().initWithFrame_configuration_(NSMakeRect(0, 0, 1200, 850), config)
    if job.get("url"):
        view.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(job["url"])))
    else:
        view.loadFileURL_allowingReadAccessToURL_(NSURL.fileURLWithPath_(job["path"]), NSURL.fileURLWithPath_(job["root"]))
    if not _until(lambda: not view.isLoading(), 10):
        return {"problem": "it was still loading after 10 seconds"}
    view.evaluateJavaScript_completionHandler_(DRIVE % json.dumps(job["steps"]), None)
    if not _until(lambda: got, 6 + 2 * len(job["steps"])):
        return {"problem": "it stopped responding, which usually means a loop that never ends"}
    return json.loads(got[0])


if __name__ == "__main__":
    print(json.dumps(main()))
