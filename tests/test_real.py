"""With the real models (CASTSPOT_REAL=1, and the insightface extra installed). Uses the two pictures InsightFace ships
with its package: a group photo (t1.jpg), whose faces stand in for a cast, and a portrait of Tom Hanks, who isn't in it.
Each face's "portraits" are the face cropped, flipped, scaled and re-lit; the group photo is then the frame."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

REAL = os.environ.get("CASTSPOT_REAL") == "1"


@unittest.skipUnless(REAL, "set CASTSPOT_REAL=1 to run with the real models")
class Real(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import cv2
        import insightface
        from castspot.core import CastSpot
        from castspot.engine import InsightFace
        cls.cv2 = cv2
        cls.pics = os.path.join(os.path.dirname(insightface.__file__), "data", "images")
        cls.home = tempfile.mkdtemp()
        cls.engine = InsightFace(root=os.environ.get("CASTSPOT_MODELS") or os.path.join(cls.home, "models"))
        cls.frame = os.path.join(cls.pics, "t1.jpg")
        cls.faces = cls.engine.faces(cls.frame)
        img = cv2.imread(cls.frame)
        cast, files = [], {}
        for n, f in enumerate(cls.faces, 1):
            x1, y1, x2, y2 = f["box"]
            m = (x2 - x1) // 2
            crop = img[max(0, y1 - m):y2 + m, max(0, x1 - m):x2 + m]
            variants = [crop, cv2.flip(crop, 1), cv2.resize(crop, None, fx=1.6, fy=1.6), cv2.convertScaleAbs(crop, alpha=1.2, beta=15)]
            files[n] = []
            for i, v in enumerate(variants):
                p = os.path.join(cls.home, f"p-{n}-{i}.jpg")
                cv2.imwrite(p, v)
                files[n].append(p)
            cast.append({"id": n, "name": f"Person {n}", "character": ""})
        cls.files = files

        class Tmdb:
            def cast(self, kind, tid):
                return [dict(c) for c in cast]

            def portraits(self, pid, folder):
                return files[pid]
        cls.spot = CastSpot(home=cls.home, engine=cls.engine, tmdb=Tmdb())
        cls.spot.prepare("movie", 1)

    def test_every_face_in_the_frame_is_named_as_itself(self):
        self.assertGreaterEqual(len(self.faces), 4)
        r = self.spot.who(self.frame, "movie", 1)
        self.assertEqual(len(r["faces"]), len(self.faces))
        for named, face in zip(r["faces"], sorted(self.faces, key=lambda f: f["box"][0])):
            self.assertEqual(named["box"], face["box"])
            self.assertNotIn("or", named)
        print("\n  scores:", [n["score"] for n in r["faces"]], f"{r['secs']} s")

    def test_someone_outside_the_cast_is_not_named(self):
        img = self.cv2.imread(os.path.join(self.pics, "Tom_Hanks_54745.png"))       # a tight crop: give it room
        img = self.cv2.copyMakeBorder(img, 120, 120, 120, 120, self.cv2.BORDER_CONSTANT, value=(40, 40, 40))
        r = self.spot.who(img, "movie", 1)
        self.assertEqual(r["found"], 1)
        best = r["scores"][0]["best"][0][1]
        print("\n  a stranger's best score against the cast:", best)
        self.assertLess(best, 0.35)
        self.assertEqual(r["faces"], [])

    def test_leave_one_out(self):
        r = self.spot.evaluate("movie", 1)
        print("\n  eval:", r)
        self.assertEqual(r["right"], r["portraits"])


if __name__ == "__main__":
    unittest.main()
