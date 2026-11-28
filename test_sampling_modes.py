from collections import Counter
import unittest
from sampling_modes import whole_screen_plan, whole_screen_schedule, expansion_policy


class SamplingModeTests(unittest.TestCase):
    def test_coverage_and_balanced_visits(self):
        for width,height in [(1920,1080),(3440,1440)]:
            for budget in (16,400,800,1600):
                for preference in ('coverage','balanced','repeats'):
                    plan=whole_screen_plan(width,height,80,40,budget,preference)
                    schedule=whole_screen_schedule(width,height,plan,budget,42)
                    self.assertEqual(len(schedule),budget)
                    self.assertEqual([r['kind'] for r in schedule],['center','peripheral']*(budget//2))
                    peripheral=schedule[1::2]
                    counts=Counter(r['cell'] for r in peripheral)
                    self.assertEqual(len(counts),plan['planned_locations'])
                    self.assertEqual(min(counts.values()),plan['minimum_repeats'])
                    self.assertEqual(max(counts.values()),plan['maximum_repeats'])
                    for row in schedule:
                        self.assertTrue(40<=row['x']<=width-40)
                        self.assertTrue(20<=row['y']<=height-20)
                        self.assertTrue(1<=row['a']+row['b']<=9)
                    corners={(plan['margin_x'],plan['margin_y']),
                             (width-plan['margin_x'],height-plan['margin_y'])}
                    self.assertTrue(corners<={(r['x'],r['y']) for r in peripheral})

    def test_budget_and_preference_change_density(self):
        plans=[whole_screen_plan(1920,1080,80,40,n) for n in (400,800,1600)]
        self.assertLess(plans[0]['planned_locations'],plans[1]['planned_locations'])
        self.assertLess(plans[1]['planned_locations'],plans[2]['planned_locations'])
        wide=whole_screen_plan(1920,1080,80,40,800,'coverage')
        repeat=whole_screen_plan(1920,1080,80,40,800,'repeats')
        self.assertGreater(wide['planned_locations'],repeat['planned_locations'])

    def test_schedule_extension_is_continuous(self):
        plan=whole_screen_plan(1920,1080,80,40,400)
        initial=whole_screen_schedule(1920,1080,plan,400,42)
        extra=whole_screen_schedule(1920,1080,plan,200,42,start_pair=200)
        self.assertEqual(initial+extra,whole_screen_schedule(1920,1080,plan,600,42))

    def test_policy_and_invalid_budgets(self):
        for preference in ('coverage','balanced','repeats'):
            policies=[expansion_policy(pace,preference) for pace in ('slow','balanced','fast')]
            self.assertLess(policies[0]['weights'][0],policies[2]['weights'][0])
            for policy in policies:self.assertEqual(sum(policy['weights']),20)
        for budget in (2,15,17):
            with self.assertRaises(ValueError):whole_screen_plan(1920,1080,80,40,budget)
