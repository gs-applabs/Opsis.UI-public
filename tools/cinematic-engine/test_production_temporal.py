"""Focused orchestration contracts; R134 tests separately cover actual decoding."""
import unittest
from unittest.mock import patch
from production_temporal import require_recipe_period, screen_candidate


class ProductionTemporalTests(unittest.TestCase):
    @patch('production_temporal.motion_field_period')
    def test_short_recipe_rejected_before_render(self, period):
        period.return_value = {'wholeRecipeUniqueSeconds': 15}
        with self.assertRaisesRegex(ValueError, 'repeats after 15s'):
            require_recipe_period({}, 30)
        period.assert_called_once_with({}, 30)

    @patch('production_temporal.motion_field_period')
    def test_unknown_or_full_period_deferred_to_decode(self, period):
        for value in (None, {'wholeRecipeUniqueSeconds': None}, {'wholeRecipeUniqueSeconds': 30}):
            with self.subTest(value=value):
                period.return_value = value
                self.assertEqual(require_recipe_period({}, 30), value)

    @patch('production_temporal.analyze')
    def test_screened_candidate_is_not_approved(self, analyze):
        report = {'technicalVerdict': 'PASS', 'failures': [], 'metrics': {'uniqueSeconds': 30}}
        analyze.return_value = report
        result = screen_candidate('staged.webm', 1920, 1080, 60, 30, None)
        analyze.assert_called_once_with('staged.webm', 1920, 1080, 60, 30)
        self.assertEqual(result['temporalScreening'], report)
        for key in ('approved', 'installerEligible', 'productionEligible'):
            self.assertIs(result[key], False)
        self.assertIs(result['manualVisualReviewRequired'], True)

    @patch('production_temporal.analyze')
    def test_temporal_failure_prevents_publication(self, analyze):
        for verdict, failures, unique in (('FAIL', ['LOOP_SEAM'], 30), ('PASS', ['REPEATED_SEGMENT'], 15), ('PASS', [], 15), ('PASS', [], float('nan')), ('PASS', [], float('inf')), ('PASS', [], 31), ('PASS', [], True)):
            with self.subTest(verdict=verdict, failures=failures, unique=unique):
                analyze.return_value = {'technicalVerdict': verdict, 'failures': failures, 'metrics': {'uniqueSeconds': unique}}
                with self.assertRaises(ValueError):
                    screen_candidate('staged.webm', 1920, 1080, 60, 30, None)
        analyze.side_effect = TimeoutError('decode deadline')
        with self.assertRaises(TimeoutError):
            screen_candidate('staged.webm', 1920, 1080, 60, 30, None)


if __name__ == '__main__':
    unittest.main()
