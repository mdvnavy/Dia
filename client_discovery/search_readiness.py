"""Deterministic, offline search-readiness audit for a declared public sample.

Reports observable HTML signals, not rankings, search indexing or AI citations.
"""
from dataclasses import dataclass
from itertools import islice
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
import json
import re
import xml.etree.ElementTree as ET

MAX_SAMPLES = 16
MAX_BODY = 2_097_152
TECH, META, ANSWER = "technical_discovery", "metadata_indexability", "answer_evidence"

@dataclass(frozen=True)
class Snapshot:
    url: str
    status: int | None
    body: str = ""
    final_url: str = ""
    content_type: str = ""
    x_robots_tag: str = ""
    role: str = "page"
    index_expected: bool = True
    product_verified: bool = False
    truncated: bool = False
    expected_canonical: str = ""

class _Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.title, self.description, self.canonicals, self.robots, self.alts, self.lang = "", "", [], [], {}, ""
        self.h1, self.qa, self.schema, self.bad_schema = 0, 0, set(), False
        self.inside, self.buf = "", []
        self.feed(body)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang") or ""
        if tag == "h1":
            self.h1 += 1
        if tag == "dd":
            self.qa += 1
        if tag == "title" or (tag == "script" and (a.get("type") or "").lower().strip() == "application/ld+json"):
            self.inside, self.buf = tag, []
        if tag == "meta":
            name, content = (a.get("name") or "").lower(), (a.get("content") or "").strip()
            if name == "description":
                self.description = content
            if name in ("robots", "googlebot", "bingbot"):
                self.robots.append(content)
        if tag == "link":
            rel = (a.get("rel") or "").lower().split()
            href = a.get("href")
            if href and "canonical" in rel:
                self.canonicals.append(href)
            if href and "alternate" in rel and a.get("hreflang"):
                self.alts[a["hreflang"].lower()] = href

    def handle_data(self, data):
        if self.inside:
            self.buf.append(data)

    def handle_endtag(self, tag):
        if tag != self.inside:
            return
        data = "".join(self.buf).strip()
        self.inside = ""
        if tag == "title":
            self.title = data
            return
        try:
            self._types(json.loads(data))
        except (ValueError, RecursionError):
            self.bad_schema = True

    def _types(self, obj):
        if isinstance(obj, dict):
            ts = obj.get("@type", [])
            for t in (ts if isinstance(ts, list) else [ts]):
                if isinstance(t, str):
                    self.schema.add(t.rstrip("/").rsplit("/", 1)[-1])
            if "@graph" in obj:
                self._types(obj["@graph"])
        elif isinstance(obj, list):
            for row in obj:
                self._types(row)
        else:
            self.bad_schema = True


def _stable_html(body):
    # Cloudflare randomizes these hex-encoded contact tokens between requests.
    # Do not ignore arbitrary query strings, text or whole HTML elements.
    body = re.sub(r"(/cdn-cgi/l/email-protection#)[a-f0-9]+", r"\1<token>", body, flags=re.I)
    return re.sub(r"""(data-cfemail=["'])[a-f0-9]+""", r"\1<token>", body, flags=re.I)

def audit(snapshots):
    rows = list(islice(snapshots, MAX_SAMPLES + 1))
    if not rows or len(rows) > MAX_SAMPLES or len({s.url for s in rows}) != len(rows):
        raise ValueError("Declare 1–16 unique snapshots.")
    if any(len(s.body.encode("utf-8")) > MAX_BODY for s in rows):
        raise ValueError("Snapshot exceeds byte limit.")
    checks = []
    def put(s, group, check, status, evidence):
        checks.append(dict(url=s.url, group=group, check=check, status=status, evidence=evidence))
    def verdict(s, group, check, good, evidence):
        put(s, group, check, "pass" if good else "fail", evidence)
    def available(s):
        return s.status == 200 and not s.truncated
    def final(s):
        return s.final_url or s.url
    pages = [s for s in rows if s.role in ("page", "home", "product", "faq")]
    page_groups = [(META, "title"), (META, "description"), (META, "index_directive"),
                   (META, "canonical"), (META, "hreflang"), (ANSWER, "visible_structure"),
                   (ANSWER, "structured_data")]
    parsed = {s.url: _Page(s.body) for s in pages if available(s) and s.content_type in ("text/html", "application/xhtml+xml")}
    by_final = {final(s): parsed[s.url] for s in pages if s.url in parsed}
    for s in rows:
        if s.role == "robots":
            if not available(s):
                put(s, TECH, "robots_format", "fail" if s.status in (404, 410) else "unknown", f"HTTP {s.status}; truncated={s.truncated}")
                continue
            html = bool(re.search(r"(?im)^[ \t]*(?:<!doctype\s+html|<html\b|<head\b)", s.body))
            rule = bool(re.search(r"(?im)^[ \t]*user-agent[ \t]*:", s.body))
            verdict(s, TECH, "robots_format", s.content_type == "text/plain" and rule and not html,
                    f"type={s.content_type}; user-agent directive={rule}; HTML markup={html}")
        elif s.role == "sitemap":
            if not available(s):
                put(s, TECH, "sitemap_format", "fail" if s.status in (404, 410) else "unknown", f"HTTP {s.status}; truncated={s.truncated}")
                continue
            try:
                root = ET.fromstring(s.body)
                ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
                entry = ("url", "sitemap")
                links = root.findall(f"{ns}{entry[0]}/{ns}loc") + root.findall(f"{ns}{entry[1]}/{ns}loc")
                valid = root.tag in (ns+"urlset", ns+"sitemapindex") and bool(links) and all(
                    urlsplit((link.text or "").strip()).scheme in ("http", "https") and urlsplit((link.text or "").strip()).hostname
                    for link in links)
            except (ET.ParseError, ValueError):
                links, valid = [], False
            verdict(s, TECH, "sitemap_format", bool(valid), f"Valid sitemap XML={bool(valid)}; locations={len(links)}")
        elif s.role == "missing":
            home = next((x for x in pages if x.role == "home" and urlsplit(x.url).netloc == urlsplit(s.url).netloc and available(x)), None)
            if s.status in (404, 410):
                put(s, TECH, "missing_page_status", "pass", f"HTTP {s.status}")
            elif s.status == 200 and not s.truncated and home and _stable_html(s.body) == _stable_html(home.body):
                put(s, TECH, "missing_page_status", "fail", f"Known-missing URL returns HTTP 200 with same HTML (ignoring Cloudflare email tokens) as {home.url}")
            else:
                put(s, TECH, "missing_page_status", "unknown", f"HTTP {s.status}; no proven fallback body match")
        elif s.role in ("page", "home", "faq", "product"):
            if s.url not in parsed:
                put(s, TECH, "page_response", "fail" if s.status in (404, 410) else "unknown",
                    f"HTTP {s.status}; type={s.content_type}; truncated={s.truncated}")
                for g, k in page_groups:
                    put(s, g, k, "unknown", "No complete HTML response")
                continue
            doc = parsed[s.url]
            put(s, TECH, "page_response", "pass", f"HTTP 200 HTML at {final(s)}")
            verdict(s, META, "title", bool(doc.title), doc.title or "No HTML title")
            verdict(s, META, "description", bool(doc.description), doc.description or "No meta description")
            blocked = any(re.search(r"(?:^|[\s,:])(?:noindex|none)(?=$|[\s,])", x, re.I) for x in (*doc.robots, s.x_robots_tag))
            verdict(s, META, "index_directive", s.index_expected != blocked,
                    f"noindex observed={blocked}; intentionally indexable={s.index_expected}; actual indexing not measured")
            can = [urljoin(final(s), x) for x in doc.canonicals]
            if not s.index_expected:
                put(s, META, "canonical", "not_applicable", "Declared intentionally non-indexable")
            else:
                expected = s.expected_canonical or final(s)
                verdict(s, META, "canonical", can == [expected], f"Observed={can}; expected={expected}")
            if not doc.alts:
                put(s, META, "hreflang", "not_applicable", "No alternates declared; translation availability not inferred")
            else:
                known, missing, mismatch = 0, 0, []
                for lang, ref in doc.alts.items():
                    target = urljoin(final(s), ref)
                    other = by_final.get(target)
                    if other is None:
                        missing += 1
                        continue
                    known += 1
                    back = other.alts.get(doc.lang.lower())
                    if (lang != "x-default" and other.lang.lower() != lang) or not back or urljoin(target, back) != final(s):
                        mismatch.append(f"{lang} -> {target}")
                status = "fail" if mismatch else "unknown" if missing else "pass"
                put(s, META, "hreflang", status, f"{known} sampled alternates; {missing} not observed; mismatches={mismatch}; indexing separate")
            duplicate = next((x for x in pages if x.url != s.url and final(x) in can
                              and available(x) and _stable_html(x.body) == _stable_html(s.body)), None)
            detail = f"Raw HTML h1={doc.h1}; definition-list answers={doc.qa}; no rendered/semantic completeness claim"
            if s.expected_canonical and s.expected_canonical != final(s):
                put(s, ANSWER, "visible_structure", "not_applicable", "Declared canonical alias")
            elif duplicate and s.role == "product" and s.product_verified:
                put(s, ANSWER, "visible_structure", "fail", f"No distinct product HTML; body matches {final(duplicate)}")
            else:
                verdict(s, ANSWER, "visible_structure", bool(doc.h1 and (doc.qa if s.role == "faq" else True)), detail)
            if doc.bad_schema:
                put(s, ANSWER, "structured_data", "fail", "Malformed JSON-LD; structured types=" + ", ".join(sorted(doc.schema)))
            elif s.product_verified and s.role == "product":
                verdict(s, ANSWER, "structured_data", "Product" in doc.schema,
                        "Verified product sample; raw JSON-LD types=" + (", ".join(sorted(doc.schema)) or "none"))
            elif doc.schema:
                put(s, ANSWER, "structured_data", "pass", "Parseable JSON-LD types=" + ", ".join(sorted(doc.schema)))
            else:
                put(s, ANSWER, "structured_data", "not_applicable", "No JSON-LD; no schema type required by sample")
        else:
            raise ValueError(f"Unsupported sample role: {s.role}")
    def aggregate(selected):
        counts = {k: sum(c["status"] == k for c in selected) for k in ("pass", "fail", "unknown", "not_applicable")}
        known = counts["pass"] + counts["fail"]
        eligible = known + counts["unknown"]
        return dict(counts=counts, score=round(100*counts["pass"]/known,1) if known else None,
                    coverage=round(100*known/eligible,1) if eligible else None)
    return dict(version="search-readiness-v1", scope="Declared public raw-HTTP sample only; not rankings or citation visibility.",
                total=aggregate(checks), categories={g:aggregate([c for c in checks if c["group"]==g]) for g in (TECH,META,ANSWER)},
                checks=checks)



def main():
    import argparse
    parser = argparse.ArgumentParser(description="Audit a bounded offline set of DIA HTTP snapshots.")
    parser.add_argument("file", help="JSON array of Snapshot records collected from explicitly scoped public GETs")
    args = parser.parse_args()
    with open(args.file, "rb") as source:
        data = source.read(MAX_SAMPLES * (MAX_BODY + 4096) + 1)
    if len(data) > MAX_SAMPLES * (MAX_BODY + 4096):
        parser.error("Snapshot manifest exceeds size limit.")
    try:
        payload = json.loads(data)
        if not isinstance(payload, list) or not (1 <= len(payload) <= MAX_SAMPLES):
            raise ValueError("Declare 1–16 snapshots in a JSON array.")
        print(json.dumps(audit(Snapshot(**row) for row in payload), indent=2))
    except (ValueError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
