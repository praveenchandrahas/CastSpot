import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from castspot import naming  # noqa: E402

CAST = [{"id": 1, "name": "Linda Hamilton", "character": "Sarah Connor"},
        {"id": 2, "name": "Leslie Hamilton Gearren", "character": "Twin Sarah"},
        {"id": 3, "name": "Edward Furlong", "character": "John Connor"}]


def face(x, *best):
    return {"box": [x, 0, x + 50, 60], "best": [list(b) for b in best]}


class Naming(unittest.TestCase):
    def test_a_face_is_named_at_the_threshold_and_not_below(self):
        named, unnamed = naming.name_faces([face(10, (3, 0.35)), face(200, (1, 0.349))], CAST)
        self.assertEqual([n["name"] for n in named], ["Edward Furlong"])
        self.assertEqual(unnamed, 1)

    def test_two_close_scores_give_both_names(self):
        named, _ = naming.name_faces([face(10, (1, 0.61), (2, 0.58))], CAST)
        self.assertEqual((named[0]["name"], named[0]["or"]["name"]), ("Linda Hamilton", "Leslie Hamilton Gearren"))
        named, _ = naming.name_faces([face(10, (1, 0.61), (2, 0.55))], CAST)        # 0.06 apart: one name
        self.assertNotIn("or", named[0])
        named, _ = naming.name_faces([face(10, (1, 0.37), (2, 0.34))], CAST)        # the second isn't a name at all
        self.assertNotIn("or", named[0])

    def test_an_actor_is_given_once_at_their_best_face_left_to_right(self):
        named, _ = naming.name_faces([face(300, (1, 0.4)), face(100, (3, 0.5)), face(500, (1, 0.7))], CAST)
        self.assertEqual([(n["name"], n["score"], n["box"][0]) for n in named], [("Edward Furlong", 0.5, 100), ("Linda Hamilton", 0.7, 500)])

    def test_people_outside_the_cast_are_ignored(self):
        named, unnamed = naming.name_faces([face(10, (99, 0.9), (3, 0.2))], CAST)
        self.assertEqual((named, unnamed), ([], 1))

    def test_following_one_actor_is_stricter(self):
        self.assertTrue(naming.is_person(face(0, (3, 0.45), (1, 0.2)), 3))
        self.assertFalse(naming.is_person(face(0, (3, 0.38)), 3))                   # named, but not followed
        self.assertFalse(naming.is_person(face(0, (3, 0.45), (1, 0.42)), 3))       # someone else too close
        self.assertFalse(naming.is_person(face(0, (1, 0.6), (3, 0.5)), 3))
        self.assertFalse(naming.is_person({"best": []}, 3))

    def test_caption(self):
        named, unnamed = naming.name_faces([face(10, (1, 0.61), (2, 0.6)), face(90, (3, 0.5))], CAST)
        self.assertEqual(naming.caption(named), "On screen: Linda Hamilton or Leslie Hamilton Gearren (Sarah Connor) · Edward Furlong (John Connor)")
        self.assertEqual(naming.caption([], 2), "On screen: no one from the cast that can be told")
        self.assertEqual(naming.caption([]), "On screen: no one from the cast")


if __name__ == "__main__":
    unittest.main()
