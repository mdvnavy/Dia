import unittest
from client_discovery.search_readiness import Snapshot, audit

BASE = "https://shop.example"

def snap(path, body="", role="page", status=200, content_type="text/html", **kwargs):
    return Snapshot(BASE+path, status, body, content_type=content_type, role=role, **kwargs)

def result(audit_result, key, path):
    return next(c for c in audit_result["checks"] if c["check"] == key and c["url"] == BASE+path)["status"]

class SearchReadinessTest(unittest.TestCase):
    def test_robots_contamination_and_soft404(self):
        source = "<!doctype html><html><title>Store</title><h1>Shop</h1></html>"
        rows = [snap("/", source, "home"), snap("/robots.txt", "User-agent: *\n"+source, "robots", content_type="text/plain"),
                snap("/missing", source, "missing"), snap("/gone", role="missing", status=410)]
        report = audit(rows)
        self.assertEqual(result(report, "robots_format", "/robots.txt"), "fail")
        self.assertEqual(result(report, "missing_page_status", "/missing"), "fail")
        self.assertEqual(result(report, "missing_page_status", "/gone"), "pass")

    def test_valid_robots_and_sitemap(self):
        xml = '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>'+BASE+'/</loc></url></urlset>'
        r = audit([snap("/robots.txt", "User-agent: *\nAllow: /", "robots", content_type="text/plain"),
                   snap("/sitemap.xml", xml, "sitemap", content_type="application/xml")])
        self.assertEqual(r["total"]["score"], 100)
        self.assertEqual(r["total"]["coverage"], 100)

    def test_noindex_and_reciprocal_hreflang(self):
        alts = '<link rel="alternate" hreflang="en-CA" href="/en/"><link rel="alternate" hreflang="fr-CA" href="/fr/">'
        rows = [snap("/en/", '<html lang="en-CA">'+alts, "faq", x_robots_tag="noindex, nofollow", index_expected=False),
                snap("/fr/", '<html lang="fr-CA"><meta name="robots" content="none">'+alts, "faq", index_expected=False)]
        r = audit(rows)
        self.assertEqual(result(r, "canonical", "/en/"), "not_applicable")
        self.assertEqual(result(r, "index_directive", "/en/"), "pass")
        self.assertEqual(result(r, "hreflang", "/en/"), "pass")
        self.assertEqual(result(audit(rows[:1]), "hreflang", "/en/"), "unknown")

    def test_hreflang_mismatch(self):
        r = audit([snap("/en", '<html lang="en"><link rel="alternate" hreflang="fr" href="/fr">'),
                   snap("/fr", '<html lang="en">')])
        self.assertEqual(result(r, "hreflang", "/en"), "fail")

    def test_product_schema_and_parseability(self):
        shared = '<link rel="canonical" href="/"><script type="application/ld+json">{"@graph":[{"@type":["WebSite"]}]}</script>'
        r = audit([snap("/?product=verified", shared, "product", product_verified=True),
                   snap("/?product=unknown", shared.split("<script")[0], "product"),
                   snap("/broken", '<script type="application/ld+json">invalid</script>'),
                   snap("/valid", '<script type="application/ld+json">[{"@type":"https://schema.org/Product"}]</script>', "product", product_verified=True)])
        for k in ("canonical", "structured_data"):
            self.assertEqual(result(r, k, "/?product=verified"), "fail")
        self.assertEqual(result(r, "structured_data", "/?product=unknown"), "not_applicable")
        self.assertEqual(result(r, "structured_data", "/broken"), "fail")
        self.assertEqual(result(r, "structured_data", "/valid"), "pass")

    def test_unknown_not_scored(self):
        r = audit([snap("/", status=None), snap("/truncated", truncated=True), snap("/probe", role="missing")])
        self.assertIsNone(r["total"]["score"])
        self.assertEqual(r["total"]["coverage"], 0)

    def test_sample_is_bounded_and_deduplicated(self):
        with self.assertRaises(ValueError):
            audit([snap("/")]*2)
        with self.assertRaises(ValueError):
            audit([snap("/"+str(i)) for i in range(17)])


    def test_near_duplicate_ignores_only_cf_contact_tokens(self):
        copy = '<html><a href="/cdn-cgi/l/email-protection#{}"><span data-cfemail="{}">Contact</span></a></html>'
        home = snap("/", copy.format("aabb", "ccdd"), "home")
        soft = snap("/missing", copy.format("eeff", "1234"), "missing")
        unique = snap("/other", copy.format("aabb", "ccdd").replace("Contact", "Other"), "missing")
        r = audit([home, soft, unique])
        self.assertEqual(result(r, "missing_page_status", "/missing"), "fail")
        self.assertEqual(result(r, "missing_page_status", "/other"), "unknown")

    def test_declared_alias_differs_from_product_canonical_failure(self):
        source = '<html><h1>Shop</h1><link rel="canonical" href="/shop"></html>'
        r = audit([snap("/", source, "home", expected_canonical=BASE+"/shop"), snap("/shop", source),
                   snap("/shop?product=real", source, "product", product_verified=True)])
        self.assertEqual(result(r, "canonical", "/"), "pass")
        self.assertEqual(result(r, "visible_structure", "/"), "not_applicable")
        self.assertEqual(result(r, "visible_structure", "/shop?product=real"), "fail")
