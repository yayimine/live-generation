import copy
import unittest
from protocol import condense_run, validate_review

class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.good = {'rating':7,'feedback':'Plan the return route.', 'nextLevel':{
            'title':'Corners','description':'Collect two corner goals.','seconds':35,
            'goals':[{'x':-5,'y':3},{'x':5,'y':-3}]}}
    def test_valid(self):
        self.assertEqual(validate_review(self.good)['rating'], 7)
    def test_reject_geometry(self):
        for point in ({'x':9,'y':0},{'x':0,'y':0},{'x':float('nan'),'y':2}):
            bad=copy.deepcopy(self.good); bad['nextLevel']['goals']=[point]
            with self.assertRaises(ValueError): validate_review(bad)
    def test_overlap(self):
        self.good['nextLevel']['goals'] *= 2
        with self.assertRaises(ValueError): validate_review(self.good)
    def test_bad_rating(self):
        for value in (0,11,True,7.5):
            self.good['rating']=value
            with self.assertRaises(ValueError): validate_review(self.good)
    def test_condensed_replay_retains_hits_and_aggregates_all_masks(self):
        run = {
            "id": "long",
            "level": {"goals": [{"x": 2, "y": 0}], "seconds": 40},
            "hits": [{"time": 2.5, "goal": 0}],
            "inputs": [{"time": 0, "mask": 8}, {"time": 1, "mask": 0},
                       {"time": 2, "mask": 8}],
            "duration": 2.5,
            "distance": 3,
            "completed": True,
        }
        original = copy.deepcopy(run)
        payload = condense_run(run)
        self.assertEqual(payload["input_summary"],
                         {"event_count": 3, "seconds_by_mask": {0: 1.0, 8: 1.5}})
        self.assertEqual(payload["hits"], run["hits"])
        self.assertNotIn("inputs", payload)
        self.assertEqual(run, original)

if __name__ == '__main__': unittest.main()
