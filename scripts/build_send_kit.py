"""Build the operator's minimal-effort kit for review-gap.

Pipeline (all read-only, robots-honoring):
  Houzz listing pages -> profile URLs -> per-profile name/phone/website/
  rating -> business website scrape for contact emails + google cid
  links -> JSON targets + mailto send kit.

Outputs:
  data/ventures/review-gap-targets.json   (structured target list)
  data/ventures/review-gap-send-kit.md    (click-to-send mailto links)

The operator still performs every send; mailto links just remove all
composition work. Emails come from the businesses' OWN public sites.
"""
from __future__ import annotations

import json
import os
import re
import sys
from urllib.parse import quote

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

LISTINGS = [
    "https://www.houzz.com/professionals/plumbers/c/Dallas--TX",
    "https://www.houzz.com/professionals/plumbers/c/Dallas--TX/p/15",
    "https://www.houzz.com/professionals/heating-air-conditioning/c/Dallas--TX",
]

_PHONE = re.compile(r'"telephone":\s*"([^"\\]{7,20})"')
_WEBSITE = re.compile(r'"url":\s*"(https?://[^"\\]{5,200})"')
_SITE_BAD = re.compile(r"houzz|hzcdn|google|facebook|yelp|instagram|"
                       r"linkedin|pinterest|twitter|youtube|schema\.org|"
                       r"w3\.org", re.I)
_EMAIL = re.compile(
    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.(?:com|net|org|us|info|co|biz)"
    r"(?![a-zA-Z])", re.I)
_CID = re.compile(r"(?:maps\?[^\"' ]*cid=|cid=)(\d{6,})")
_JUNK_EMAIL = re.compile(
    r"sentry|wixpress|@2x\.|@3x\.|example\.|\.png|\.jpg|schema|"
    r"godaddy|sitelock|wpengine|cloudflare", re.I)
_CONTACT_PATHS = ["", "/contact", "/contact-us", "/about", "/about-us"]


def _client(domains=(), max_bytes=1_500_000, max_requests=100):
    from ops.public_web import PublicWebClient, WebPolicy
    return PublicWebClient(WebPolicy(
        allowed_domains=domains, max_bytes=max_bytes,
        timeout=20., max_seconds=280., max_requests=max_requests))


def _get(client, url):
    try:
        return client.get(url).body.decode("utf-8", "replace")
    except Exception:
        return ""


def main():
    from ops.web_intake import houzz_profile_urls, houzz_profile_stats
    houzz = _client(("www.houzz.com", "houzz.com"))
    profiles, seen = [], set()
    for listing in LISTINGS:
        for u in houzz_profile_urls(_get(houzz, listing)):
            if u not in seen:
                seen.add(u)
                profiles.append(u)
    print(f"[scan] {len(profiles)} profile urls", flush=True)

    targets = []
    for u in profiles[:24]:
        html = _get(houzz, u)
        if not html:
            continue
        st = houzz_profile_stats(html, u)
        ph = _PHONE.search(html)
        site = next((u2 for u2 in _WEBSITE.findall(html)
                     if not _SITE_BAD.search(u2)), None)
        targets.append({
            "name": (st["name"] or "").split(" - ")[0].strip() or None,
            "profile_url": u, "rating": st["rating"],
            "review_count": st["review_count"],
            "phone": ph.group(1) if ph else None,
            "website": site})
    print(f"[profiles] {len(targets)} parsed", flush=True)

    for t in targets:
        site = (t.get("website") or "").strip()
        if not site or "houzz" in site:
            continue
        if not site.startswith("http"):
            site = "https://" + site
        c = _client((), 800_000, 12)
        emails, cids = set(), set()
        from urllib.parse import urlsplit
        host = urlsplit(site).netloc or urlsplit(site).path
        base = f"https://{host}"
        for path in _CONTACT_PATHS:
            html = _get(c, base + path)
            emails.update(e for e in _EMAIL.findall(html)
                          if not _JUNK_EMAIL.search(e))
            cids.update(_CID.findall(html))
        t["emails"] = sorted(emails)[:3]
        t["gmap_cids"] = sorted(cids)
        print(f"[site] {t['name']}: {len(t['emails'])} emails, "
              f"{len(t['gmap_cids'])} map cids", flush=True)

    os.makedirs("data/ventures", exist_ok=True)
    with open("data/ventures/review-gap-targets.json", "w",
              encoding="utf-8") as f:
        json.dump(targets, f, indent=2)

    # click-to-send kit (Touch 1 from the approved outreach sequence)
    lines = ["# review-gap — click-to-send kit (Touch 1 only)", "",
             "Each link opens your mail client pre-filled. You press send",
             "- every send is your action. Stop at 40 or 2 weeks.",
             "Log results in review-gap-outreach-log.json.", ""]
    n = 0
    for t in targets:
        to = (t.get("emails") or [None])[0]
        if not to:
            continue
        name = t["name"] or "there"
        biz = name
        body = (f"Hi {name}, I was looking at {biz}'s Google profile and "
                f"noticed a couple of customer reviews that don't have a "
                f"response - including one pretty unhappy one. Honest "
                f"question, not a pitch: is answering reviews something "
                f"you've decided to skip, or just never had time for? "
                f"Either answer helps me - I'm researching how local "
                f"businesses handle this. Thanks")
        href = (f"mailto:{to}?subject="
                f"{quote('quick question about your Google reviews')}"
                f"&body={quote(body)}")
        n += 1
        lines.append(f"{n}. **{biz}** ({t['rating']}*/"
                     f"{t['review_count']} rev) — [send]({href}) — "
                     f"`{to}`")
    lines += ["", f"mailto links: {n} of {len(targets)} targets have "
                  "scraped emails; the rest need a manual contact-form "
                  "visit or phone call."]
    with open("data/ventures/review-gap-send-kit.md", "w",
              encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(json.dumps({"targets": len(targets), "mailto": n}))


if __name__ == "__main__":
    main()
