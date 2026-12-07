"""Open the tab or menu that holds a control before a browser check presses it, as a person would.

Since wave 7 F the page keeps most controls one press in: the start picker and Options are menus in the top bar,
the wave 7 lenses are tabs, and the spill card, what Relate ran, the list's settings, Check a system, the drill,
the basin sweep and Ask sit in the Tools tab. Importing this module wraps Playwright's click, fill, select_option,
check, press, type, focus, hover and scroll_into_view_if_needed (Page and Locator) so each first opens what holds its target; wait_for_selector does the same once its target is in the page. A target already in view is left
alone, so a check that opens the tab itself still works.
"""
from playwright.sync_api import Locator, Page

REVEAL = """(sel) => {
  let e;
  try { e = document.querySelector(sel); } catch { return; }
  if (!e || e.checkVisibility()) return;
  // Wave 11: a secondary tab sits under More; open More, as a person would, and the tab is in view.
  if (e.matches('.lenses .lens-extra')) { const more = document.querySelector('.lenses [data-more]'); if (more?.getAttribute('aria-expanded') !== 'true') more.click(); return; }
  const menu = e.closest('details.menu');
  if (menu) menu.open = true;
  const right = document.querySelector('.right');
  if (!right || !right.contains(e)) return;
  const tools = '#incident, #answer, .sheethead, .check, .drill, .sweep, .ask';
  const list = '.cols, #sheet, #rests-line, .listnote, .notes, .foot';
  const lens = e.closest('.lens')?.id.replace('lens-', '')
    ?? (e.closest(tools) ? 'tools' : e.closest(list) ? 'list' : null);
  if (lens) document.querySelector(`.lenses [data-lens="${lens}"]`)?.click();
}"""


def reveal(page, selector):
    try:
        page.evaluate(REVEAL, selector.split(" >> ")[0])
    except Exception:
        pass  # a selector only Playwright understands (text=, >>): leave it to Playwright


def _wrap(cls, name, on_page):
    orig = getattr(cls, name)

    def wrapped(self, *args, **kwargs):
        if on_page:
            sel = args[0] if args else kwargs.get("selector")
            if isinstance(sel, str):
                reveal(self, sel)
        else:
            sel = getattr(getattr(self, "_impl_obj", None), "_selector", None)
            if isinstance(sel, str):
                reveal(self.page, sel)
        return orig(self, *args, **kwargs)

    setattr(cls, name, wrapped)


_wait = Page.wait_for_selector


def _wait_then_reveal(self, selector, *args, **kwargs):
    """wait_for_selector: once the target is in the page, open what holds it, then wait as asked."""
    if kwargs.get("state") in (None, "visible") and isinstance(selector, str):
        _wait(self, selector, state="attached", timeout=kwargs.get("timeout"))
        reveal(self, selector)
    return _wait(self, selector, *args, **kwargs)


Page.wait_for_selector = _wait_then_reveal

for _n in ("click", "fill", "select_option", "check", "press", "type", "focus", "hover", "scroll_into_view_if_needed"):
    if hasattr(Page, _n):
        _wrap(Page, _n, True)
    if hasattr(Locator, _n):
        _wrap(Locator, _n, False)
