from unittest import TestCase
from unittest.mock import patch
import previews as pv


class WebsitePreviewTests(TestCase):
    def test_prefers_share_image_or_editorial_content(self):
        doc = pv.PublicArt("https://museum.example/")
        doc.feed('''<header><img src="header.jpg"></header><main>
                    <img aria-hidden="true" src="generic.jpg">
                    <img width="1" src="visit.png"><img src="real.jpg">
                    <img src="logo.png"></main><footer><img src="small.png"></footer>''')
        self.assertEqual(doc.ranked(), ["https://museum.example/real.jpg", "https://museum.example/header.jpg"])
        doc.feed('<meta property="og:image" content="https://media.example/featured.webp">')
        self.assertEqual(doc.ranked()[0], "https://media.example/featured.webp")

    def test_rejects_private_links_or_non_images(self):
        doc = pv.PublicArt("https://museum.example/")
        doc.feed('''<img src="http://other.example/file.jpg"><img src="https://127.0.0.1/file.jpg">
                    <img src="https://a.local/test.jpg"><img src="data:text/html,invalid">
                    <img src="https://instagram.com/profile/"><img src="file:///secret.jpg">
                    <img src="https://user@www.example.org/a.png"><img src="bad.svg">''')
        self.assertFalse(doc.ranked())
        self.assertFalse(pv.is_photo("image/jpeg", b"<html>"*5000))
        self.assertFalse(pv.is_photo("image/svg+xml", b"<svg>"*5000))
        self.assertFalse(pv.is_photo("image/png", b"\x89PNG\r\n\x1a\n" + bytes(3500)))

    def test_caches_usable_images_without_an_extra_request(self):
        photo = ('image/jpeg', b"\xff\xd8\xff" + bytes(4000))
        html = '<meta property="og:image" content="https://cdn.example/photo.jpg">'
        url = "https://museum.example/"
        with patch("previews.fetch",side_effect=[(url,html),photo]) as loader:
            cache = pv.Covers()
            self.assertEqual(cache.get(url),photo)
            self.assertEqual(cache.get(url),photo)
            self.assertEqual(loader.call_count,2)

    def test_website_has_no_photo(self):
        with patch("previews.fetch",side_effect=OSError("unavailable")) as request:
            cache=pv.Covers()
            self.assertIsNone(cache.get("https://example.org/"))
            self.assertIsNone(cache.get("https://example.org/"))
            self.assertIsNone(cache.get("https://www.instagram.com/no_check/"))
            self.assertEqual(request.call_count,1)
