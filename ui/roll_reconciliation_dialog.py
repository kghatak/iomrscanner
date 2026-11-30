"""GUI-thread dialog for confirming conflicting QR/page exam rolls."""

import re

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit,
    QMessageBox, QScrollArea, QVBoxLayout,
)


class RollReconciliationDialog(QDialog):
    def __init__(self, image_path, comparison, parent=None):
        super().__init__(parent)
        self.comparison = comparison
        self.selection = None
        self.setWindowTitle('Confirm Exam Roll: QR vs Page Extraction')
        self.resize(900, 750)
        layout = QVBoxLayout(self)
        title = QLabel('The QR and page extraction differ. Select one source, or leave both unchecked and enter both fields manually.')
        title.setWordWrap(True)
        layout.addWidget(title)
        details = QLabel(
            f"QR exam roll: {comparison['qr_prefix']}\n"
            f"QR exam number: {comparison['qr_number']}\n"
            f"QR full roll: {comparison['qr_roll_number']}\n\n"
            f"Page extracted full roll: {comparison.get('ocr_roll_number') or '(not extracted)'}\n"
            f"Page OCR text: {comparison.get('ocr_text') or '(none)'}\n"
            f"Expected prefix (reference only): {comparison.get('expected_prefix') or '(none)'}"
        )
        details.setTextFormat(Qt.PlainText)
        details.setTextInteractionFlags(Qt.TextSelectableByMouse)
        details.setWordWrap(True)
        layout.addWidget(details)
        self.qr_checkbox = QCheckBox('1. Use QR code Exam Roll Number')
        self.ocr_checkbox = QCheckBox('2. Use Page Extracted Exam Roll Number')
        self.ocr_checkbox.setEnabled(bool(comparison.get('ocr_roll_number')))
        layout.addWidget(self.qr_checkbox)
        layout.addWidget(self.ocr_checkbox)
        self.prefix_input = QLineEdit()
        self.number_input = QLineEdit()
        self.prefix_input.setPlaceholderText('Exam roll prefix, e.g. NAYA2508')
        self.number_input.setPlaceholderText('Exam number, e.g. 0159 (four digits)')
        form = QFormLayout()
        form.addRow('Manual Exam Roll:', self.prefix_input)
        form.addRow('Manual Exam Number:', self.number_input)
        layout.addLayout(form)
        self.qr_checkbox.toggled.connect(lambda checked: self._toggle(self.ocr_checkbox, checked))
        self.ocr_checkbox.toggled.connect(lambda checked: self._toggle(self.qr_checkbox, checked))
        preview = QLabel()
        pixmap = QPixmap(image_path)
        if not pixmap.isNull():
            preview.setPixmap(pixmap.scaledToWidth(800, Qt.SmoothTransformation))
        else:
            preview.setText('Image preview unavailable')
        scroll = QScrollArea()
        scroll.setWidget(preview)
        layout.addWidget(scroll, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _toggle(self, other, checked):
        if checked:
            other.setChecked(False)
        manual = not (self.qr_checkbox.isChecked() or self.ocr_checkbox.isChecked())
        self.prefix_input.setEnabled(manual)
        self.number_input.setEnabled(manual)

    def _accept(self):
        if self.qr_checkbox.isChecked():
            self.selection = {'source': 'qr'}
        elif self.ocr_checkbox.isChecked():
            self.selection = {'source': 'ocr'}
        else:
            prefix = self.prefix_input.text().strip().rstrip('-')
            number = self.number_input.text().strip()
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_/-]*', prefix) or not re.fullmatch(r'[0-9]{4}', number):
                QMessageBox.warning(self, 'Manual entry required', 'Enter an exam roll prefix and an exam number of exactly four digits, preserving leading zeros.')
                return
            self.selection = {'source': 'manual', 'prefix': prefix, 'number': number}
        self.accept()