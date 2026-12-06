import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from loj_spec_site import build


RAW_THEME = (build.ASSETS / "theme.js").read_text(encoding="utf-8")
BUTTON = "<button id='theme-toggle' class='theme button' data-type='outline' data-size='sm' type='button' aria-label='テーマ：表示の配色を切り替える'><span class='theme-text'>テーマ</span></button>"
STATIC_LABEL = "テーマ：表示の配色を切り替える"
QUOTES = chr(34)
RAW_KEY_MARK = "const KEY = " + QUOTES + "loj-theme" + QUOTES
LIGHT_ACTION = "テーマ：ライトにする"
DARK_ACTION = "テーマ：ダークにする"
ERROR_PROBE = "window.addEventListener('error', (e) => { document.documentElement.setAttribute('data-probe-error', String(e.message || 'unknown').slice(0, 120)); });"
SETUP_MARKER = "window.__lojSetupMarker = \"yes\";"
FINAL_PROBE = "document.documentElement.setAttribute('data-probe-setup', String(window.__lojSetupMarker || ''));"


def attr(tag, name):
    mo = re.search(re.escape(name) + r'\s*=\s*' + QUOTES + r"[^" + QUOTES + r"]*" + QUOTES, tag, re.S)
    if not mo:
        return None
    value = mo.group(0)
    left = value.index(QUOTES, len(name)) + 1
    right = value.rindex(QUOTES)
    return value[left:right]


def html_tag(out):
    mo = re.search(r"<html[^>]*>", out, re.S)
    return mo.group(0) if mo else ""


def button_tag(out):
    mo = re.search(r"<button[^>]*id=" + QUOTES + r"theme-toggle" + QUOTES + r"[^>]*>", out, re.S)
    return mo.group(0) if mo else ""


def combine(*parts):
    out = []
    for part in parts:
        if part:
            out.append(str(part).strip())
    return "\n".join(out)


def probe_page(setup="", extra=""):
    scripts = [ERROR_PROBE, SETUP_MARKER]
    setup_text = combine(setup)
    if setup_text:
        scripts.append(setup_text)
    scripts.append(RAW_THEME)
    extra_text = combine(extra)
    if extra_text:
        scripts.append(extra_text)
    scripts.append(FINAL_PROBE)
    body = "\n".join("<script>\n" + s + "\n</script>" for s in scripts if s)
    return "<!doctype html>\n<html>\n<head>\n<meta charset='utf-8'>\n<title>probe</title>\n</head>\n<body>\n" + BUTTON + "\n" + body + "\n</body>\n</html>\n"


def dump_target(browser, target, budget=2000, timeout=60):
    uri = target.resolve().as_uri() if isinstance(target, Path) else target
    with tempfile.TemporaryDirectory(prefix="loj-theme-profile-") as profile:
        flags = [browser, "--headless", "--disable-gpu", "--dump-dom"]
        flags.append("--user-data-dir=" + profile)
        flags.append("--virtual-time-budget=" + str(budget))
        flags.append(uri)
        if os.name == "posix":
            flags.append("--no-sandbox")
        try:
            proc = subprocess.run(flags, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, "timeout"
        out = proc.stdout.decode("utf-8", "replace") if proc.stdout else ""
        err = proc.stderr.decode("utf-8", "replace")[:240].replace("\n", " ") if proc.stderr else ""
        if proc.returncode != 0 or not out.strip():
            return None, err
        return out, err


def dump_page(browser, page_text, budget=2000, timeout=60):
    with tempfile.TemporaryDirectory(prefix="loj-theme-page-") as d:
        path = Path(d) / "probe.html"
        path.write_text(page_text, encoding="utf-8")
        return dump_target(browser, path, budget=budget, timeout=timeout)


def media(matches):
    return ("Object.defineProperty(window,'matchMedia',{value:function(){return {matches:" + matches + ","
            "addEventListener(){},removeEventListener(){},dispatchEvent(){return true;}};}});")


def fixed_storage(value_literal):
    return ("Object.defineProperty(window,'localStorage',{value:{getItem:function(){return " + value_literal + ";},"
            "setItem:function(){},removeItem:function(){}}});")


def mutable_storage(initial_literal):
    return ("Object.defineProperty(window,'__lojStore',{writable:true,value:" + initial_literal + "});"
            "Object.defineProperty(window,'localStorage',{value:{getItem:function(){return window.__lojStore;},"
            "setItem:function(k,v){window.__lojStore=String(v);},removeItem:function(k){window.__lojStore=null;}}});")


def unavailable_storage():
    return ("Object.defineProperty(window,'localStorage',{value:{getItem:function(){throw new Error('unavailable');},"
            "setItem:function(){throw new Error('unavailable');},removeItem:function(){throw new Error('unavailable');}}});")


def listener_media(matches):
    return ("Object.defineProperty(window,'matchMedia',{value:function(q){var mm={matches:" + matches + ","
            "listeners:[],addEventListener:function(t,l){mm.listeners.push(l);},"
            "removeEventListener:function(t,l){var out=[];for(var i=0;i<mm.listeners.length;i++){"
            "if(mm.listeners[i]!==l){out.push(mm.listeners[i]);}}mm.listeners=out;},"
            "dispatchEvent:function(e){for(var i=0;i<mm.listeners.length;i++){try{mm.listeners[i](e);}catch(_){}}"
            "return true;}};window.__lojMM=mm;return mm;}});"
            "window.addEventListener('click',function(){window.__lojMM.matches=true;"
            "window.__lojMM.dispatchEvent({type:'change'});});")


def click_probe(clicks):
    return ("document.addEventListener('DOMContentLoaded',function(){var b=document.getElementById('theme-toggle');"
            "if(b){" + ("b.click();" * int(clicks)) +
            "document.documentElement.setAttribute('data-js',document.documentElement.getAttribute('data-js')||'');"
            "document.documentElement.setAttribute('data-theme',document.documentElement.getAttribute('data-theme')||'');"
            "document.documentElement.setAttribute('aria-pressed',String(b.getAttribute('aria-pressed')||'false'));"
            "document.documentElement.setAttribute('data-probe-stored',String(window.__lojStore || ''));}});")


def dispatch_stored(value_literal):
    return ("window.__lojStore=" + value_literal + ";window.dispatchEvent(new StorageEvent('storage',{key:'loj-theme'}));")


def dispatch_media_click():
    return "window.dispatchEvent(new Event('click'));"


class ThemeBehavior(unittest.TestCase):
    browser = None
    supported = False

    @classmethod
    def setUpClass(cls):
        cls.browser = build.find_browser(os.environ.get("LOJ_THEME_BROWSER"))
        if not cls.browser:
            raise unittest.SkipTest("browser was not found")
        marker = "<!doctype html><html><head><meta charset='utf-8'></head><body><script>document.documentElement.setAttribute('data-probe-marker','yes');</script></body></html>"
        res = dump_page(cls.browser, marker, budget=1200, timeout=30)
        out = res[0] if isinstance(res, tuple) else res
        cls.supported = bool(out and attr(out, "data-probe-marker"))
        if not cls.supported:
            raise unittest.SkipTest("browser DOM dump is unavailable")

    def dump_custom(self, setup="", extra="", budget=3500, timeout=60):
        res = dump_page(self.browser, probe_page(setup=setup, extra=extra), budget=budget, timeout=timeout)
        out = res[0] if isinstance(res, tuple) else res
        self.assertIsNotNone(out, msg=str(res[1] if isinstance(res, tuple) else "empty dump"))
        return out

    def assert_probe_state(self, out, theme, pressed, stored=None):
        root = html_tag(out)
        button = button_tag(out)
        self.assertEqual(attr(root, "data-js"), "")
        self.assertEqual(attr(root, "data-theme"), theme)
        self.assertEqual(attr(button, "aria-pressed"), pressed)
        if stored is None:
            self.assertTrue(attr(root, "data-probe-stored") in (None, ""))
        else:
            self.assertEqual(attr(root, "data-probe-stored"), stored)

    def test_stored_light_system_dark(self):
        out = self.dump_custom(combine(media("true"), fixed_storage("'light'")))
        self.assert_probe_base(out)
        self.assert_probe_state(out, "light", "false")

    def test_stored_dark_system_light(self):
        out = self.dump_custom(combine(media("false"), fixed_storage("'dark'")))
        self.assert_probe_base(out)
        self.assert_probe_state(out, "dark", "true")

    def test_invalid_value_system_dark(self):
        out = self.dump_custom(combine(media("true"), fixed_storage("'blue'")))
        self.assert_probe_base(out)
        self.assert_probe_state(out, None, "true")

    def test_invalid_value_system_light(self):
        out = self.dump_custom(combine(media("false"), fixed_storage("'blue'")))
        self.assert_probe_base(out)
        self.assert_probe_state(out, None, "false")

    def test_system_change_updates_state(self):
        out = self.dump_custom(listener_media("false"), extra=dispatch_media_click())
        self.assert_probe_base(out)
        self.assert_probe_state(out, None, "true")

    def test_two_clicks_store_back_to_light(self):
        out = self.dump_custom(combine(media("true"), mutable_storage("'light'")), extra=click_probe(2))
        self.assert_probe_base(out)
        self.assert_probe_state(out, "light", "false", stored="light")

    def test_external_storage_event_applies_value(self):
        out = self.dump_custom(combine(media("true"), mutable_storage("null")), extra=dispatch_stored("'dark'"))
        self.assert_probe_base(out)
        self.assert_probe_state(out, "dark", "true")

    def test_click_after_storage_event_switches_once(self):
        # a storage event connects the buttons again: one click must still switch the scheme once
        out = self.dump_custom(combine(media("true"), mutable_storage("null")),
                               extra=combine(dispatch_stored("null"), click_probe(1)))
        self.assert_probe_base(out)
        self.assert_probe_state(out, "light", "false", stored="light")

    def test_unavailable_storage_one_click_memory(self):
        out = self.dump_custom(combine(media("true"), unavailable_storage()), extra=click_probe(1))
        self.assert_probe_base(out)
        self.assert_probe_state(out, "light", "false", stored="")


    def assert_probe_setup_and_error(self, out):
        root = html_tag(out)
        self.assertEqual(attr(root, "data-probe-setup"), "yes")
        error = attr(root, "data-probe-error")
        self.assertTrue(error is None or error == "")

    def test_generated_landing_dump_has_connected_theme_button(self):
        combo = {"slug": "kumi1", "name": "組1", "tag": "loj/v1alpha2", "commit": "abc1234", "date": "2026-12-03", "requirements": 1, "pdf": True}
        with tempfile.TemporaryDirectory(prefix="loj-theme-landing-") as d:
            out_dir = Path(d)
            build.write_landing(out_dir, [combo], "https://example.invalid/loj-spec")
            res = dump_target(self.browser, out_dir / "index.html", budget=3500, timeout=60)
        html = res[0] if isinstance(res, tuple) else res
        self.assertIsNotNone(html, msg=str(res[1] if isinstance(res, tuple) else "empty dump"))
        root = html_tag(html)
        button = button_tag(html)
        self.assertTrue(button)
        self.assertNotIn("{{THEME}}", html)
        self.assertNotIn("{{TOKENS}}", html)
        self.assertEqual(html.count(RAW_KEY_MARK), 1)
        self.assertIn(STATIC_LABEL, html)
        self.assertNotIn(LIGHT_ACTION, html)
        self.assertNotIn(DARK_ACTION, html)
        self.assertIsNotNone(attr(root, "data-js"))
        self.assertEqual(attr(button, "aria-label"), STATIC_LABEL)
        self.assertTrue(attr(button, "aria-pressed") in ("true", "false"))
        self.assertIsNotNone(attr(button, "data-theme-connected"))

    def assert_probe_base(self, out):
        self.assert_probe_setup_and_error(out)
        self.assertIn(RAW_KEY_MARK, out)
        self.assertEqual(out.count(RAW_KEY_MARK), 1)
        self.assertIn(STATIC_LABEL, out)
        self.assertNotIn(LIGHT_ACTION, out)
        self.assertNotIn(DARK_ACTION, out)
        button = button_tag(out)
        self.assertTrue(button)
        connected = attr(button, "data-theme-connected")
        self.assertIsNotNone(connected)

