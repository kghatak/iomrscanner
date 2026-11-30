import contextlib
import io
import unittest
from unittest.mock import patch

import numpy as np

from pipeline.answer_validation_stage import AnswerValidationStage
from pipeline.api_upload_stage import APIUploadStage
from pipeline.pipeline_stages import PipelineManager


class UploadAnswerKeyRequirementTests(unittest.TestCase):
    def test_upload_pipeline_rejects_missing_or_empty_key(self):
        with contextlib.redirect_stdout(io.StringIO()):
            manager = PipelineManager(None)
            for initial in (None, {}, {'uploaded_results_data': []}):
                context = {}
                self.assertFalse(manager._validate_and_load_uploaded_results(initial, context))
                self.assertIn("Upload Results", context['uploaded_results_validation_error'])

    def test_detection_only_pipeline_allows_missing_key(self):
        with contextlib.redirect_stdout(io.StringIO()):
            manager = PipelineManager(None)
            manager.remove_stage('api_upload')
            self.assertTrue(manager._validate_and_load_uploaded_results({}, {}))

    def test_preloaded_answer_key_is_preserved(self):
        key = [{'correctchoice': 0, 'questioncategory': 'Math', 'marks': 2}]
        context = {'uploaded_answer_key': key}
        with contextlib.redirect_stdout(io.StringIO()):
            manager = PipelineManager(None)
            self.assertTrue(manager._validate_and_load_uploaded_results({}, context))
        self.assertIs(context['uploaded_answer_key'], key)

    def test_scoring_result_reaches_upload_without_network_write(self):
        context = {
            'roll_number': 'TEST-0001', 'visualization_image_path': 'mock-viz.png',
            'uploaded_answer_key': [
                {'correctchoice': 0, 'questioncategory': 'Math', 'marks': 2}
            ] * 100,
        }
        for col in range(1, 5):
            context[f'col{col}_grid'] = {'grid_circles': [(10, 10)] * 100}
        with contextlib.redirect_stdout(io.StringIO()), \
                patch('pipeline.answer_validation_stage.cv2.imread',
                      return_value=np.zeros((20, 20, 3), dtype=np.uint8)), \
                patch('pipeline.answer_validation_stage.cv2.imwrite', return_value=True), \
                patch.object(AnswerValidationStage, '_detect_marked_circle', return_value=0), \
                patch.object(APIUploadStage, '_upload_to_api',
                             return_value={'success': True, 'status_code': 200}) as upload:
            result = AnswerValidationStage(None).process('mock.png', context)
            self.assertTrue(result['success'])
            context.update(result)
            uploaded = APIUploadStage(None).process('mock.png', context)
        self.assertTrue(uploaded['success'])
        self.assertEqual(upload.call_args.args[0]['Math'], 200)

    def test_missing_scores_never_trigger_upload(self):
        with contextlib.redirect_stdout(io.StringIO()), \
                patch.object(APIUploadStage, '_upload_to_api') as upload:
            result = APIUploadStage(None).process('mock.png', {'roll_number': 'TEST-0001'})
        self.assertFalse(result['success'])
        upload.assert_not_called()


if __name__ == '__main__':
    unittest.main()