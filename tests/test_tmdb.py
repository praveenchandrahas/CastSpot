import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from castspot.tmdb import TMDB, TMDBError  # noqa: E402


class Opener:
    """Answers TMDB's URLs from a dict of path -> JSON, and image URLs with bytes; records each request."""

    def __init__(self, routes):
        self.routes, self.seen = routes, []

    def __call__(self, req, timeout=None):
        self.seen.append(req)
        u = urllib.parse.urlparse(req.full_url)
        if u.netloc == "image.tmdb.org":
            if "broken" in u.path:
                raise OSError("404")
            return io.BytesIO(b"\xff\xd8jpeg" + u.path.encode())
        path = u.path.replace("/3", "", 1)
        if path not in self.routes:
            raise OSError("404 " + path)
        return io.BytesIO(json.dumps(self.routes[path]).encode())


CREDITS = {"cast": [
    {"id": 3, "name": "C", "character": "Third", "order": 2},
    {"id": 1, "name": "A", "character": "Lead", "order": 0},
    {"id": 2, "name": "B", "character": "Robot (voice)", "order": 1},
    {"id": None, "name": "nobody", "order": 3},
] + [{"id": 100 + i, "name": f"X{i}", "character": "Extra", "order": 10 + i} for i in range(20)]}


class Cast(unittest.TestCase):
    def test_billing_order_no_voices_fifteen_at_most(self):
        t = TMDB(key="k", opener=Opener({"/movie/5/credits": CREDITS}))
        cast = t.cast("movie", 5)
        self.assertEqual([c["id"] for c in cast[:3]], [1, 3, 100])
        self.assertEqual(len(cast), 15)
        self.assertNotIn(2, [c["id"] for c in cast])
        q = urllib.parse.parse_qs(urllib.parse.urlparse(t.open.seen[0].full_url).query)
        self.assertEqual(q["api_key"], ["k"])

    def test_a_series_uses_its_cast_across_episodes(self):
        t = TMDB(token="tok", key="", opener=Opener({"/tv/9/aggregate_credits": {"cast": [
            {"id": 7, "name": "S", "order": 0, "roles": [{"character": "Sheriff"}]}]}}))
        self.assertEqual(t.cast("tv", 9), [{"id": 7, "name": "S", "character": "Sheriff", "profile_path": None}])
        self.assertEqual(t.open.seen[0].get_header("Authorization"), "Bearer tok")

    def test_a_dropped_connection_is_asked_again_and_a_404_is_not(self):
        good, calls, waits = Opener({"/movie/5/credits": CREDITS}), [], []

        def flaky(req, timeout=None):
            calls.append(req)
            if len(calls) < 3:
                raise urllib.error.URLError(ConnectionResetError(104, "Connection reset by peer"))
            return good(req, timeout)
        t = TMDB(key="k", opener=flaky)
        t.sleep = waits.append
        self.assertEqual(len(t.cast("movie", 5)), 15)
        self.assertEqual(waits, [1, 2])

        def gone(req, timeout=None):
            calls.append(req)
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b""))
        t, n = TMDB(key="k", opener=gone), len(calls)
        t.sleep = waits.append
        with self.assertRaisesRegex(TMDBError, "404"):
            t.cast("movie", 6)
        self.assertEqual(len(calls) - n, 1)

        def down(req, timeout=None):
            calls.append(req)
            raise urllib.error.URLError("no route")
        t, n = TMDB(key="k", opener=down), len(calls)
        t.sleep = lambda s: None
        with self.assertRaises(TMDBError):
            t.cast("movie", 6)
        self.assertEqual(len(calls) - n, 4)

    def test_no_key_says_how_to_get_one(self):
        with self.assertRaisesRegex(TMDBError, "TMDB_API_KEY"):
            TMDB(key="", token="").cast("movie", 1)

    def test_search(self):
        t = TMDB(key="k", opener=Opener({"/search/movie": {"results": [{"id": 280, "title": "Terminator 2", "release_date": "1991-07-03"},
                                                                      {"id": 1, "title": "Undated", "release_date": ""}]}}))
        self.assertEqual(t.search("terminator 2", 1991), [(280, "Terminator 2", 1991), (1, "Undated", None)])


class Portraits(unittest.TestCase):
    def test_most_voted_first_safe_paths_only_kept_once(self):
        profiles = [{"file_path": "/low.jpg", "vote_count": 1}, {"file_path": "/high.jpg", "vote_count": 9},
                    {"file_path": "/../../etc/passwd", "vote_count": 99}, {"file_path": "/broken.jpg", "vote_count": 5}]
        op = Opener({"/person/4/images": {"profiles": profiles}})
        with tempfile.TemporaryDirectory() as d:
            got = TMDB(key="k", opener=op).portraits(4, d)
            self.assertEqual([os.path.basename(p) for p in got], ["high.jpg", "low.jpg"])
            self.assertEqual(sorted(os.listdir(d)), ["high.jpg", "low.jpg"])
            n = len(op.seen)
            TMDB(key="k", opener=op).portraits(4, d)
            self.assertEqual(len(op.seen) - n, 2)       # the list again and the broken one; the rest are kept


if __name__ == "__main__":
    unittest.main()
