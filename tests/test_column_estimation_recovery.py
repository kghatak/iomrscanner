import contextlib
import io
import itertools
from pathlib import Path
import shutil
import tempfile
import unittest

from image_processor import ImageProcessor
from pipeline.omr_column_estimation import (
    estimated_column_rectangle_at_least_one_point,
    estimated_column_rectangle_two_missing_points,
)
from pipeline.omr_processing_stage import OMRProcessingStage
from pipeline.omr_processing_second_stage import OMRProcessingSecondStage
from pipeline.omr_answer_extraction_stage import OMRAnswerExtractionStage


class ColumnEstimationRecoveryTests(unittest.TestCase):
    def test_all_two_marker_combinations(self):
        points = {1: (10, 20), 2: (10, 220), 3: (110, 20), 4: (110, 220)}
        for pair in itertools.combinations(points, 2):
            with self.subTest(pair=pair), contextlib.redirect_stdout(io.StringIO()):
                result = estimated_column_rectangle_two_missing_points(
                    'col1_rect', list(pair), {'col1_rect': None, 'col4_rect': (400, 20, 500, 220)},
                    {'detected_ids': list(pair), 'marker_midpoints': [points[mid] for mid in pair]},
                    [1, 2, 3, 4],
                )
                self.assertEqual(result, (10, 20, 110, 220))

    def test_diagonal_pair_needs_no_reference(self):
        with contextlib.redirect_stdout(io.StringIO()):
            result = estimated_column_rectangle_two_missing_points(
                'col1_rect', [1, 4], {'col1_rect': None},
                {'detected_ids': [1, 4], 'marker_midpoints': [(10, 20), (110, 220)]}, [1, 2, 3, 4])
        self.assertEqual(result, (10, 20, 110, 220))

    def test_one_marker_filters_missing_reference_columns(self):
        for references, expected in (
            ({'col1_rect': None, 'col2_rect': (200, 20, 300, 220)}, (10, 20, 110, 220)),
            ({'col1_rect': None, 'col2_rect': (0, 0, 0, 0)}, None),
        ):
            with contextlib.redirect_stdout(io.StringIO()):
                result = estimated_column_rectangle_at_least_one_point(
                    'col1_rect', [1], references,
                    {'detected_ids': [1], 'marker_midpoints': [(10, 20)]}, [1, 2, 3, 4])
            self.assertEqual(result, expected)

    def test_real_sheets_recover_all_columns_and_extract_answers(self):
        root = Path(__file__).resolve().parents[1]
        for name in ('BIN22507-0130.png', 'BIN22507-0136.png'):
            path = root / 'qrtestdata' / name
            if not path.exists():
                self.skipTest(f'Optional image fixture unavailable: {name}')
            with self.subTest(image=name), tempfile.TemporaryDirectory() as tmp, \
                    contextlib.redirect_stdout(io.StringIO()):
                path = Path(shutil.copy2(path, Path(tmp) / name))
                processor = ImageProcessor()
                markers, info = processor.detect_aruco_markers(str(path))
                context = {
                    'roll_number': path.stem, 'detected_markers': markers, 'detection_info': info,
                    'visualization_image_path': str(Path(tmp) / 'visualization.png'),
                }
                first = OMRProcessingStage(processor).process(str(path), context)
                self.assertTrue(first['success'], first.get('error'))
                context.update(first)
                second = OMRProcessingSecondStage(processor).process(str(path), context)
                self.assertTrue(second['success'], second.get('error'))
                self.assertEqual(set(second['estimated_columns']), {'col1_rect', 'col2_rect', 'col3_rect'})
                context.update(second)
                for col in range(1, 5):
                    x1, y1, x2, y2 = context[f'col{col}_rect']
                    self.assertTrue(0 <= x1 < x2 < info['image_shape'][1])
                    self.assertTrue(0 <= y1 < y2 < info['image_shape'][0])
                extraction = OMRAnswerExtractionStage(processor).process(str(path), context)
                self.assertTrue(extraction['success'], extraction.get('error'))
                context.update(extraction)
                for col in range(1, 5):
                    self.assertEqual(len(context[f'col{col}_grid']['grid_circles']), 100)


if __name__ == '__main__':
    unittest.main()