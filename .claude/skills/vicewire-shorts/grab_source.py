#!/usr/bin/env python3
"""
Screenshot a REAL source (news article, notice, post) for a VICEWIRE video.

    python grab_source.py URL OUT.png --mode headline
    python grab_source.py URL OUT.png --mode quote --phrase "commercial release"

headline: the site header + article headline (+ standfirst/byline)
quote:    the paragraph containing --phrase, with the phrase marked like a
          highlighter pen (annotation only; the page text is never changed)

Captures at 2x for crisp text. Cookie banners, sticky bars, ads and iframes are
hidden so the shot is clean. Never fabricate a source: if a page will not load,
pick another real outlet that reports the same thing.
"""
import argparse
import sys

from playwright.sync_api import sync_playwright

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

CLEANUP_JS = r"""
() => {
  const keep = e => e === document.documentElement || e === document.body ||
                    e.contains(document.querySelector('h1'));
  const kill = s => document.querySelectorAll(s).forEach(e => { if (!keep(e)) e.remove(); });
  kill('iframe, [id*="cookie" i], [class*="cookie" i], [id*="consent" i], [class*="consent" i],'
     + '[class*="newsletter" i], [class*="popup" i], [id*="onetrust" i], [class*="ad-" i],'
     + '[class*="ads" i]:not(body):not(html), [id*="ad_" i], [class*="sticky" i], aside');
  for (const e of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(e);
    if ((cs.position === 'fixed' || cs.position === 'sticky') && !keep(e)) {
      e.style.setProperty('display', 'none', 'important');
    }
  }
  document.documentElement.style.overflow = 'auto';
  if (document.body) document.body.style.overflow = 'auto';
}
"""

MARK_JS = r"""
(phrase) => {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const low = phrase.toLowerCase();
  let node;
  while ((node = walker.nextNode())) {
    const i = node.nodeValue.toLowerCase().indexOf(low);
    if (i < 0) continue;
    const el = node.parentElement;
    if (!el || el.offsetParent === null) continue;
    const range = document.createRange();
    range.setStart(node, i); range.setEnd(node, i + phrase.length);
    const mark = document.createElement('mark');
    mark.style.cssText = 'background: rgba(255,46,136,.5); color: inherit; padding: 0 .12em;'
      + 'border-radius: .15em; box-shadow: 0 0 0 2px rgba(255,46,136,.55);';
    range.surroundContents(mark);
    let block = mark.parentElement;
    while (block && !/^(P|LI|BLOCKQUOTE|H1|H2|H3|DIV|TD)$/.test(block.tagName)) block = block.parentElement;
    block.scrollIntoView({block: 'center'});
    const r = block.getBoundingClientRect();
    return {x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height};
  }
  return null;
}
"""

HEAD_JS = r"""
() => {
  const h = document.querySelector('article h1, main h1, h1');
  if (!h) return null;
  h.scrollIntoView({block: 'center'});
  const r = h.getBoundingClientRect();
  return {x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height};
}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("out")
    ap.add_argument("--mode", choices=["headline", "quote"], default="headline")
    ap.add_argument("--phrase")
    ap.add_argument("--width", type=int, default=820, help="viewport width (CSS px)")
    ap.add_argument("--below", type=int, default=230, help="headline mode: px kept under h1")
    ap.add_argument("--above", type=int, default=120, help="headline mode: px kept above h1")
    a = ap.parse_args()

    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context(viewport={"width": a.width, "height": 1600}, device_scale_factor=2,
                            user_agent=UA, locale="en-GB")
        pg = ctx.new_page()
        resp = pg.goto(a.url, wait_until="domcontentloaded", timeout=45000)
        if resp is None or resp.status >= 400:
            sys.exit(f"page returned {resp.status if resp else 'nothing'}: {a.url}")
        try:
            pg.wait_for_load_state("networkidle", timeout=12000)
        except Exception:
            pass
        pg.wait_for_timeout(1200)
        pg.evaluate(CLEANUP_JS)
        pg.wait_for_timeout(300)
        if a.mode == "quote":
            if not a.phrase:
                sys.exit("--phrase is required for quote mode")
            box = pg.evaluate(MARK_JS, a.phrase)
            if not box:
                sys.exit(f"phrase not found on page: {a.phrase!r}")
            pad = 28
            clip = {"x": max(0, box["x"] - pad), "y": max(0, box["y"] - pad),
                    "width": min(a.width - max(0, box["x"] - pad), box["w"] + 2 * pad),
                    "height": box["h"] + 2 * pad}
        else:
            box = pg.evaluate(HEAD_JS)
            if not box:
                sys.exit("no <h1> found")
            y0 = max(0, box["y"] - a.above)
            clip = {"x": 0, "y": y0, "width": a.width,
                    "height": box["h"] + a.above + a.below}
        pg.wait_for_timeout(400)
        pg.screenshot(path=a.out, clip=clip, full_page=True)
        b.close()
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
