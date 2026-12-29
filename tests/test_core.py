"""The core with a stand-in face model: each person is a random direction in 512-d, each portrait or face is that
direction plus noise. Needs numpy."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

from castspot import cli  # noqa: E402
from castspot.core import Castspot  # noqa: E402

rng = np.random.default_rng(7)
BASE = {pid: rng.normal(size=512) for pid in (1, 2, 3, 4)}
BASE[2] = BASE[1] + rng.normal(size=512) * 0.25          # 2 is 1's twin


def unit(v):
    return (v / np.linalg.norm(v)).astype(np.float32)


def looks_like(pid, noise=0.6):
    return unit(BASE[pid] + rng.normal(size=512) * noise)


class Engine:
    def __init__(self):
        self.frames, self.calls = {}, 0

    def portrait(self, path):
        self.calls += 1
        name = os.path.basename(path)
        return None if name.startswith("nobody") else looks_like(int(name.split("-")[1]))

    def faces(self, image, min_h=40, min_det=0.6):
        if image not in self.frames:
            raise ValueError(f"{image}: not an image that can be read")
        return [dict(f) for f in self.frames[image] if f["box"][3] - f["box"][1] >= min_h]


class Tmdb:
    def __init__(self):
        self.asked = []

    def cast(self, kind, tid):
        return [{"id": 1, "name": "Linda", "character": "Sarah"}, {"id": 2, "name": "Leslie", "character": "Twin"},
                {"id": 3, "name": "Edward", "character": "John"}, {"id": 4, "name": "Robert", "character": "T-1000"}]

    def portraits(self, pid, folder):
        self.asked.append(pid)
        return [] if pid == 4 else [f"{folder}/p-{pid}-{i}.jpg" for i in range(6)]


class Core(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.engine, self.tmdb = Engine(), Tmdb()
        self.spot = Castspot(home=d.name, engine=self.engine, tmdb=self.tmdb)
        self.spot.prepare("movie", 280)

    def test_prepare_once_per_actor(self):
        self.assertEqual([c["faces"] for c in self.spot.cast_of("movie", 280)], [6, 6, 6, 0])
        calls = self.engine.calls
        self.spot.prepare("movie", 281)                                   # same people, another film
        self.assertEqual(self.engine.calls, calls)
        self.assertIsNone(self.spot.cast_of("movie", 999))

    def test_who(self):
        self.engine.frames["f.jpg"] = [{"box": [400, 0, 480, 100], "vec": looks_like(3, 0.9)},
                                       {"box": [10, 0, 90, 100], "vec": unit(rng.normal(size=512))}]   # a stranger
        r = self.spot.who("f.jpg", "movie", 280)
        self.assertEqual([n["name"] for n in r["faces"]], ["Edward"])
        self.assertEqual((r["found"], r["unnamed"]), (2, 1))
        self.assertEqual(r["caption"], "On screen: Edward (John)")
        with self.assertRaisesRegex(LookupError, "isn't prepared"):
            self.spot.who("f.jpg", "movie", 999)

    def test_follow(self):
        self.engine.frames.update({"a.jpg": [{"box": [0, 0, 30, 30], "vec": looks_like(3, 0.7)}],
                                   "b.jpg": [{"box": [0, 0, 30, 20], "vec": looks_like(3, 0.7)}],     # under 24 px
                                   "c.jpg": [{"box": [0, 0, 30, 30], "vec": looks_like(1, 0.7)}]})
        hits = self.spot.follow(["a.jpg", "b.jpg", "c.jpg", "gone.jpg"], "movie", 280, 3)
        self.assertTrue(hits[0] and hits[0]["score"] >= 0.4)
        self.assertEqual(hits[1:], [None, None, None])
        with self.assertRaisesRegex(LookupError, "billed cast"):
            self.spot.follow(["a.jpg"], "movie", 280, 77)

    def test_eval_leave_one_out(self):
        r = self.spot.evaluate("movie", 280)
        self.assertEqual((r["people"], r["portraits"]), (3, 18))       # the actor with no portraits isn't counted
        self.assertEqual(r["right"] + len(r["wrong"]) + r["unnamed"], 18)
        for w in r["wrong"]:                                            # mistakes, if any, are between the twins
            self.assertIn(w["portrait_of"], ("Linda", "Leslie"))


class Cli(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.engine = Engine()
        self.engine.frames["f.jpg"] = [{"box": [0, 0, 80, 100], "vec": looks_like(3, 0.5)}]
        self.spot = Castspot(home=d.name, engine=self.engine, tmdb=Tmdb())
        p = mock.patch.object(cli, "_spot", lambda args: self.spot)
        p.start()
        self.addCleanup(p.stop)

    def run_cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out), mock.patch("sys.stderr", io.StringIO()):
            code = cli.main(list(argv))
        return code, out.getvalue()

    def test_prepare_who_eval(self):
        self.assertEqual(self.run_cli("who", "movie", "280", "f.jpg")[0], 1)          # not prepared yet: said, not raised
        code, out = self.run_cli("prepare", "film", "280")
        self.assertEqual(code, 0)
        self.assertIn("4 cast members ready (1 without a usable portrait", out)
        self.assertEqual(self.run_cli("who", "movie", "280", "f.jpg")[1].strip(), "On screen: Edward (John)")
        j = json.loads(self.run_cli("who", "movie", "280", "f.jpg", "--json")[1])
        self.assertEqual(j["faces"][0]["id"], 3)
        self.assertNotIn("scores", j)
        self.assertIn("portraits named right", self.run_cli("eval", "movie", "280")[1])

    def test_serve(self):
        lines = [{"op": "hello"}, {"op": "prepare", "id": 280}, {"op": "who", "id": 280, "image": "f.jpg"},
                 {"op": "follow", "id": 280, "person": 3, "images": ["f.jpg"]}, {"op": "nope"}]
        stdin = io.StringIO("".join(json.dumps(x) + "\n" for x in lines))
        with mock.patch("sys.stdin", stdin), mock.patch.object(cli.select, "select", lambda r, w, x, t: (r, [], [])):
            out = self.run_cli("serve")[1].splitlines()
        res = [json.loads(x) for x in out]
        self.assertEqual([r["ok"] for r in res], [True, True, True, True, False])
        self.assertEqual(res[2]["faces"][0]["name"], "Edward")
        self.assertTrue(res[3]["hits"][0])


if __name__ == "__main__":
    unittest.main()
