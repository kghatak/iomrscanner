import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
from ui.image_panel import ImagePanel
from ui.main_window import FolderPDFWorker


class FolderPDFLoadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_pdf_pages_load_and_unchanged_pdf_is_cached(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'sheet.pdf'
            source.write_bytes(b'fixture')
            (Path(folder) / 'photo.png').write_bytes(b'image')

            def render(pdf, **kwargs):
                output = Path(kwargs['output_folder']) / 'rendered.png'
                output.write_bytes(b'page fixture')
                return [str(output)]

            completed = []
            errors = []
            worker = FolderPDFWorker(folder)
            worker.completed.connect(completed.append)
            worker.error.connect(errors.append)
            with patch('pdf_utils.find_poppler_path', return_value=(True, None)), \
                 patch('pdf2image.pdfinfo_from_path', return_value={'Pages': 2}), \
                 patch('pdf_utils.convert_pdf_with_poppler', side_effect=render) as convert:
                worker.run()
                worker.run()
                self.assertEqual(convert.call_count, 2)
            self.assertEqual(errors, [])
            self.assertEqual(completed, [folder, folder])
            panel = ImagePanel()
            panel.load_folder(folder)
            paths = [panel.image_list.item(i).data(Qt.UserRole) for i in range(panel.image_list.count())]
            self.assertEqual(len(paths), 3)
            self.assertTrue(all(Path(path).suffix == '.png' for path in paths))
            self.assertTrue(any('page_0002.png' in path for path in paths))
            panel.close()


if __name__ == '__main__':
    unittest.main()