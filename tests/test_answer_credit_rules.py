import contextlib
import io
import unittest

from pipeline.answer_validation_stage import AnswerValidationStage
from pipeline.pipeline_stages import PipelineManager


class AnswerCreditRulesTests(unittest.TestCase):
    def test_credit_rules(self):
        stage = AnswerValidationStage(None)
        for wrong in (False, '0'):
            entry = {'correctchoice': 'A,B', 'wrongquestion': wrong}
            for answer in range(4):
                self.assertTrue(stage._is_answer_credited(answer, entry))
            self.assertFalse(stage._is_answer_credited(-1, entry))
        for wrong in (True, 1, '1'):
            self.assertTrue(stage._is_answer_credited(-1, {'wrongquestion': wrong}))
        self.assertTrue(stage._is_answer_credited(2, {'correctchoice': 2}))
        self.assertFalse(stage._is_answer_credited(1, {'correctchoice': 2}))

    def test_loader_and_scoring_preserve_comma_rule_and_blank_wrong_credit(self):
        rows = [
            {'examname': 'TEST', 'class': 8, 'questionIndex': index,
             'correctchoice': choice, 'questionCategory': 'Math',
             'Marks': 2, 'WrongQuestion': wrong}
            for index, (choice, wrong) in enumerate(
                [('A,B', 0), ('A,B', 0), ('A', 1), ('A', 0)], 1)
        ]
        context = {'tenant': 'test'}
        with contextlib.redirect_stdout(io.StringIO()):
            manager = PipelineManager(None)
            self.assertTrue(manager._validate_and_load_uploaded_results(
                {'uploaded_results_data': rows, 'class_number': 8, 'num_questions': 4}, context))
            result = AnswerValidationStage(None)._validate_answers_with_answer_key(
                [3, -1, -1, 1], context['uploaded_answer_key'], 'TEST-0001', context)
        self.assertTrue(context['uploaded_answer_key'][0]['award_on_attempt'])
        self.assertEqual(result['Math'], 4)
        self.assertEqual(result['correct_answers'], 2)
        self.assertEqual(result['skipped_answers'], 1)
        self.assertEqual(result['incorrect_answers'], 1)


if __name__ == '__main__':
    unittest.main()