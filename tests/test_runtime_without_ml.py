"""Keep scanner startup independent of removed training packages."""
import ast
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
ML_MODULES = {'torch', 'torchvision', 'sklearn', 'matplotlib'}


class RuntimeWithoutMLTests(unittest.TestCase):
    def test_requirements_do_not_install_training_packages(self):
        requirements = (ROOT / 'requirements.txt').read_text(encoding='utf-8')
        for package in ('torch', 'torchvision', 'scikit-learn', 'matplotlib'):
            self.assertNotIn(package, requirements)
        self.assertIn('pandas', requirements)
        self.assertIn('openpyxl', requirements)

    def test_launcher_probe_has_no_training_imports(self):
        launcher = (ROOT / 'run_app.bat').read_text(encoding='utf-8')
        probe = launcher.split("$probe = @'", 1)[1].split("'@", 1)[0]
        for node in ast.walk(ast.parse(probe)):
            if isinstance(node, ast.Import):
                names = {alias.name.split('.')[0] for alias in node.names}
                self.assertFalse(names & ML_MODULES)
            elif isinstance(node, ast.ImportFrom):
                self.assertNotIn((node.module or '').split('.')[0], ML_MODULES)

    def test_scanner_imports_with_training_packages_blocked(self):
        code = '''
import importlib.abc
import sys
class RejectTrainingImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'torch', 'torchvision', 'sklearn', 'matplotlib'}:
            raise RuntimeError('Scanner tried to import ML package: ' + fullname)
sys.meta_path.insert(0, RejectTrainingImports())
import main
import pandas
import openpyxl
from pipeline.pipeline_stages import PipelineManager
manager = PipelineManager(None)
assert len(manager.stages) == 11
assert not any('ml_dataset' in stage.get_stage_name() for stage in manager.stages)
from ui.main_window import MainWindow
assert not hasattr(MainWindow, 'open_review_tool')
'''
        result = subprocess.run(
            [sys.executable, '-c', code], cwd=ROOT, capture_output=True,
            text=True, encoding='utf-8', errors='replace', timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()