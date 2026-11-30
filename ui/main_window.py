from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QSplitter, QMenuBar, QAction,
    QProgressDialog, QMessageBox, QFileDialog
)
from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtGui import QIcon

from .image_panel import ImagePanel
from .results_panel import ResultsPanel


class FolderPDFWorker(QThread):
    """Render folder PDFs to their own page folders, off the UI thread."""
    completed = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, folder, parent=None):
        super().__init__(parent)
        self.folder = folder

    def run(self):
        import os
        from pdf_utils import convert_pdf_with_poppler, find_poppler_path
        from pdf2image import pdfinfo_from_path
        try:
            found, poppler_path = find_poppler_path()
            if not found:
                raise RuntimeError('Poppler is required to load PDF pages.')
            for filename in sorted(os.listdir(self.folder)):
                source = os.path.join(self.folder, filename)
                if not os.path.isfile(source) or not filename.lower().endswith('.pdf'):
                    continue
                output = os.path.splitext(source)[0] + '_pages'
                os.makedirs(output, exist_ok=True)
                count = int(pdfinfo_from_path(source, poppler_path=poppler_path)['Pages'])
                for page in range(1, count + 1):
                    if self.isInterruptionRequested():
                        return
                    target = os.path.join(output, f'page_{page:04d}.png')
                    if os.path.isfile(target) and os.path.getsize(target) > 0 and os.path.getmtime(target) >= os.path.getmtime(source):
                        continue
                    rendered = convert_pdf_with_poppler(
                        source, dpi=200, first_page=page, last_page=page,
                        fmt='png', output_folder=output, paths_only=True,
                    )
                    os.replace(rendered[0], target)
            self.completed.emit(self.folder)
        except Exception as error:
            self.error.emit(str(error))


class PDFExtractionWorker(QThread):
    """Worker thread for extracting images from PDF"""
    progress_updated = pyqtSignal(int, str)  # progress percentage, status message
    finished = pyqtSignal(list, str)  # image_paths, output_folder
    error = pyqtSignal(str)  # error message
    
    def __init__(self, pdf_path, output_folder):
        super().__init__()
        self.pdf_path = pdf_path
        self.output_folder = output_folder
    
    def run(self):
        """Extract images from PDF"""
        import os
        import sys
        
        try:
            # Import the PDF utilities module
            # Get the project root (ui/main_window.py -> go up 2 levels)
            current_dir = os.path.dirname(os.path.abspath(__file__))  # ui/
            project_root = os.path.dirname(current_dir)  # pyqt/
            sys.path.insert(0, project_root)
            from pdf_utils import convert_pdf_with_poppler
            
            # Step 1: Convert PDF to images
            self.progress_updated.emit(10, "Converting PDF to images...")
            images = convert_pdf_with_poppler(self.pdf_path)
            
            total_pages = len(images)
            image_paths = []
            
            # Step 2: Save images
            for i, img in enumerate(images):
                progress = 10 + int((i / total_pages) * 80)  # 10% to 90%
                status = f"Saving page {i+1} of {total_pages}..."
                self.progress_updated.emit(progress, status)
                
                img_path = os.path.join(self.output_folder, f"page_{i+1}.png")
                img.save(img_path, "PNG")
                image_paths.append(img_path)
            
            # Step 3: Complete
            self.progress_updated.emit(100, f"Extracted {len(image_paths)} images successfully")
            self.finished.emit(image_paths, self.output_folder)
            
        except Exception as e:
            self.error.emit(str(e))


class MainWindow(QMainWindow):
    folder_selected = pyqtSignal(str)
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Bignan Mancha OMR Reader v2.1.0")
        self.setGeometry(100, 100, 1200, 800)
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
            }
        """)
        
        # Set window icon
        self.set_app_icon()
        
        self.init_ui()
        self.create_menu()
    
    def set_app_icon(self):
        """Set the application window icon"""
        try:
            import os
            # Get the icon path (relative to this file)
            icon_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)), 
                'assets', 
                'app_icon.png'
            )
            
            if os.path.exists(icon_path):
                icon = QIcon(icon_path)
                self.setWindowIcon(icon)
                # Also set for all windows
                from PyQt5.QtWidgets import QApplication
                QApplication.setWindowIcon(icon)
            else:
                print(f"Warning: Icon not found at {icon_path}")
        except Exception as e:
            print(f"Warning: Could not set app icon: {e}")
        
    def init_ui(self):
        # Central widget with splitter
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Main layout
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(10)
        
        # Create splitter for resizable panels
        splitter = QSplitter(Qt.Horizontal)
        
        # Create panels
        self.image_panel = ImagePanel()
        self.results_panel = ResultsPanel()
        
        # Set image panel constraints
        self.image_panel.setMaximumWidth(300)
        self.image_panel.setMinimumWidth(200)
        
        # Add panels to splitter
        splitter.addWidget(self.image_panel)
        splitter.addWidget(self.results_panel)
        
        # Calculate initial sizes (20% for images, 80% for results, but respect max width)
        window_width = 1200  # Default window width
        image_panel_width = min(300, int(window_width * 0.2))  # 20% but max 300px
        results_panel_width = window_width - image_panel_width
        splitter.setSizes([image_panel_width, results_panel_width])
        
        # Set stretch factors to maintain proportions when resizing
        splitter.setStretchFactor(0, 0)  # Image panel doesn't stretch
        splitter.setStretchFactor(1, 1)  # Results panel takes remaining space
        
        # Add splitter to main layout
        main_layout.addWidget(splitter)
        
        # Store splitter reference for resize events
        self.splitter = splitter
        
        # Connect signals
        self.folder_selected.connect(self.load_source_folder)
        self.image_panel.image_selected.connect(self.results_panel.show_image_details)
        
        # Connect results panel folder loading to image panel
        self.results_panel.folder_loaded.connect(self.image_panel.load_folder)
        
    def create_menu(self):
        menubar = self.menuBar()
        
        # File menu
        file_menu = menubar.addMenu('&File')
        
        # Open folder action
        open_folder_action = QAction('&Open Folder', self)
        open_folder_action.setShortcut('Ctrl+O')
        open_folder_action.setStatusTip('Open a folder containing images')
        open_folder_action.triggered.connect(self.open_folder)
        file_menu.addAction(open_folder_action)
        
        # Open files action
        open_files_action = QAction('Open &Files', self)
        open_files_action.setShortcut('Ctrl+Shift+O')
        open_files_action.setStatusTip('Open one or more image files')
        open_files_action.triggered.connect(self.open_files)
        file_menu.addAction(open_files_action)
        
        # Process PDF action
        process_pdf_action = QAction('Process PDF', self)
        process_pdf_action.setStatusTip('Split PDF into PNG images and save to folder')
        process_pdf_action.triggered.connect(self.process_pdf)
        file_menu.addAction(process_pdf_action)
        
        # Upload Result action
        upload_result_action = QAction('Upload Result', self)
        upload_result_action.setStatusTip('Upload CSV result file with exam data')
        upload_result_action.triggered.connect(self.upload_result_csv)
        file_menu.addAction(upload_result_action)
        
        file_menu.addSeparator()
        
        # Exit action
        exit_action = QAction('&Exit', self)
        exit_action.setShortcut('Ctrl+Q')
        exit_action.setStatusTip('Exit application')
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # View menu
        view_menu = menubar.addMenu('&View')
        
        # Button to create QR code to connect to http server from mobile
        qr_code_action = QAction('Create QR Code', self)
        qr_code_action.setStatusTip('Create a QR code to connect to the HTTP server from your mobile device')
        qr_code_action.triggered.connect(self.image_panel.create_qr_code)
        view_menu.addAction(qr_code_action)
        
        # Refresh action
        refresh_action = QAction('&Refresh', self)
        refresh_action.setShortcut('F5')
        refresh_action.setStatusTip('Refresh current folder')
        refresh_action.triggered.connect(self.refresh_current_folder)
        view_menu.addAction(refresh_action)
        
        # Tools menu
        tools_menu = menubar.addMenu('&Tools')
        
        # ML Dataset Review action
        review_action = QAction('🔍 Review ML Dataset Labels', self)
        review_action.setStatusTip('Open manual review tool for ML dataset labels')
        review_action.triggered.connect(self.open_review_tool)
        tools_menu.addAction(review_action)
        
        # Help menu
        help_menu = menubar.addMenu('&Help')
        
        # About action
        about_action = QAction('&About', self)
        about_action.setStatusTip('About this application')
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)
        
        # Status bar
        self.statusBar().showMessage('Ready')

    def qr_code_action(self):
        """Create a QR code for the HTTP server connection"""
        self.image_panel.create_qr_code()
        self.statusBar().showMessage('QR Code created for HTTP server connection')
         
    def open_folder(self):
        from PyQt5.QtWidgets import QFileDialog
        folder = QFileDialog.getExistingDirectory(
            self, 
            "Select Folder Containing Images",
            "",
            QFileDialog.ShowDirsOnly
        )
        if folder:
            self.statusBar().showMessage(f'Loading folder: {folder}')
            self.folder_selected.emit(folder)

    def load_source_folder(self, folder):
        import os
        if getattr(self, 'folder_pdf_worker', None) and self.folder_pdf_worker.isRunning():
            self.statusBar().showMessage('PDF pages are still loading. Please wait before changing folders.')
            return
        if any(name.lower().endswith('.pdf') and os.path.isfile(os.path.join(folder, name)) for name in os.listdir(folder)):
            self.statusBar().showMessage('Loading PDF pages; first extraction may take a minute...')
            self.folder_pdf_worker = FolderPDFWorker(folder, self)
            self.folder_pdf_worker.completed.connect(self._load_ready_folder)
            self.folder_pdf_worker.error.connect(self._folder_pdf_error)
            self.folder_pdf_worker.start()
        else:
            self._load_ready_folder(folder)

    def _load_ready_folder(self, folder):
        self.image_panel.load_folder(folder)
        self.results_panel.current_folder = folder
        self.statusBar().showMessage(f'Loaded images and PDF pages: {folder}')

    def _folder_pdf_error(self, message):
        self.statusBar().showMessage('PDF folder loading failed')
        QMessageBox.warning(self, 'Cannot load PDF pages', message)

    def closeEvent(self, event):
        worker = getattr(self, 'folder_pdf_worker', None)
        if worker and worker.isRunning():
            worker.requestInterruption()
            worker.wait()
        super().closeEvent(event)
    
    def open_files(self):
        """Open one or more image files"""
        import os
        
        # Open file dialog for multiple files
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Image Files",
            "",
            "Image Files (*.png *.jpg *.jpeg *.gif *.bmp *.tiff *.webp);;PNG Files (*.png);;All Files (*)"
        )
        
        if not file_paths:
            return
        
        # Get unique directories from selected files
        directories = set(os.path.dirname(path) for path in file_paths)
        
        # Determine folder path (use first file's directory as primary)
        folder_path = os.path.dirname(file_paths[0])
        
        # Load files into image panel
        self.image_panel.load_files(file_paths, folder_path)
        
        # Set current folder in results panel so pipeline processing knows where to look
        self.results_panel.current_folder = folder_path
        
        # Update status
        if len(file_paths) == 1:
            self.statusBar().showMessage(f'Loaded: {os.path.basename(file_paths[0])}')
        else:
            if len(directories) == 1:
                self.statusBar().showMessage(f'Loaded {len(file_paths)} file(s) from {os.path.basename(folder_path)}')
            else:
                self.statusBar().showMessage(f'Loaded {len(file_paths)} file(s) from {len(directories)} folder(s)')
            
    def refresh_current_folder(self):
        current_folder = self.image_panel.current_folder
        if current_folder:
            self.folder_selected.emit(current_folder)
            self.statusBar().showMessage('Refreshed')
        else:
            self.statusBar().showMessage('No folder selected')
            
    def show_about(self):
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.about(
            self,
            "About Bignan Mancha OMR Reader",
            "Bignan Mancha OMR Reader v2.1.0\n\n"
            "OMR (Optical Mark Recognition) sheet processing and analysis tool.\n"
            "Built with PyQt5.\n\n"
            "What's New in v2.0:\n"
            "• Automatic Poppler bundling for Windows\n"
            "• PDF extraction works out of the box\n"
            "• Improved error handling and messages"
        )
        
    def process_pdf(self):
        """Process PDF: Split into PNG images and save to folder (no UI loading)"""
        import os
        import sys
        
        # Import the PDF utilities module for error handling
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from pdf_utils import get_poppler_install_instructions
        
        # Step 1: Select PDF file
        pdf_path, _ = QFileDialog.getOpenFileName(self, "Select PDF to Process", "", "PDF Files (*.pdf)")
        if not pdf_path:
            return
        
        # Step 2: Create output folder for extracted PNGs
        output_folder = os.path.splitext(pdf_path)[0] + "_pages"
        os.makedirs(output_folder, exist_ok=True)
        
        # Step 3: Show progress dialog for PDF splitting
        self.pdf_progress_dialog = QProgressDialog("Splitting PDF into images...", "Cancel", 0, 100, self)
        self.pdf_progress_dialog.setWindowTitle("Processing PDF")
        self.pdf_progress_dialog.setWindowModality(Qt.WindowModal)
        self.pdf_progress_dialog.setMinimumDuration(0)
        self.pdf_progress_dialog.setValue(0)
        self.pdf_progress_dialog.setAutoClose(True)  # Auto-close when value reaches maximum
        self.pdf_progress_dialog.setAutoReset(True)  # Reset when closed
        
        # Step 4: Create and start worker thread
        self.pdf_worker = PDFExtractionWorker(pdf_path, output_folder)
        self.pdf_worker.progress_updated.connect(self._update_pdf_progress)
        self.pdf_worker.finished.connect(self._on_pdf_processing_finished)
        self.pdf_worker.error.connect(self._on_pdf_extraction_error)
        
        # Handle cancel button
        self.pdf_progress_dialog.canceled.connect(self.pdf_worker.terminate)
        
        # Start extraction
        self.pdf_worker.start()
        
        # Show progress dialog (it will auto-close when finished or cancelled)
        self.pdf_progress_dialog.exec_()
        
        # Clean up progress dialog reference
        self.pdf_progress_dialog = None
    
    def _update_pdf_progress(self, progress, status):
        """Update progress dialog during PDF extraction"""
        if hasattr(self, 'pdf_progress_dialog') and self.pdf_progress_dialog:
            self.pdf_progress_dialog.setValue(progress)
            self.pdf_progress_dialog.setLabelText(status)
    
    def _on_pdf_processing_finished(self, image_paths, output_folder):
        """Handle successful PDF processing - just show completion message, no UI loading"""
        # Properly close the progress dialog by setting value to 100 first, then closing
        if hasattr(self, 'pdf_progress_dialog') and self.pdf_progress_dialog:
            self.pdf_progress_dialog.setValue(100)
            self.pdf_progress_dialog.setLabelText("Complete!")
            # Use QTimer to close it after a brief moment (allows final update to show)
            from PyQt5.QtCore import QTimer
            QTimer.singleShot(100, self._close_pdf_progress_dialog)
        
        # Show success message with folder location (after progress closes)
        from PyQt5.QtCore import QTimer
        def show_message():
            import os
            QMessageBox.information(
                self, 
                "PDF Processed Successfully", 
                f"PDF split into {len(image_paths)} images.\n\n"
                f"Images saved to:\n{output_folder}\n\n"
                "Use 'Open Folder' menu to load these images."
            )
            # Update status bar
            self.statusBar().showMessage(f'PDF processed: {len(image_paths)} images saved to {os.path.basename(output_folder)}')
        
        QTimer.singleShot(200, show_message)
    
    def _close_pdf_progress_dialog(self):
        """Close the PDF progress dialog properly"""
        if hasattr(self, 'pdf_progress_dialog') and self.pdf_progress_dialog:
            self.pdf_progress_dialog.accept()  # Use accept() to properly exit exec_() loop
    
    def _on_pdf_extraction_error(self, error_details):
        """Handle PDF extraction error"""
        import sys
        import os
        
        # Close progress dialog
        if hasattr(self, 'pdf_progress_dialog') and self.pdf_progress_dialog:
            self.pdf_progress_dialog.accept()  # Use accept() to properly exit exec_() loop
        
        # Import get_poppler_install_instructions for error messages
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from pdf_utils import get_poppler_install_instructions
        
        if "Unable to get page count" in error_details or "poppler" in error_details.lower():
            error_msg = (
                f"Failed to extract images: {error_details}\n\n"
                "This error typically means Poppler is not properly installed or configured.\n\n"
                "Please ensure:\n"
                "1. Poppler is installed on your system\n"
                "2. The 'bin' folder is in your system PATH\n"
                "3. You have restarted the application after installing Poppler\n\n"
                + get_poppler_install_instructions()
            )
            QMessageBox.critical(self, "PDF Processing Error", error_msg)
        elif "pdf2image" in error_details.lower() or "ImportError" in error_details:
            QMessageBox.critical(
                self, 
                "Missing Dependency", 
                "Please install pdf2image:\n\npip install pdf2image\n\n"
                "Also ensure Poppler is installed:\n\n" + get_poppler_install_instructions()
            )
        else:
            QMessageBox.critical(self, "Error", f"Failed to extract images: {error_details}")

    def upload_result_csv(self):
        """Upload CSV/Excel result file and display in new tab."""
        from PyQt5.QtWidgets import QFileDialog, QMessageBox
        import csv
        import os
        
        # Open file dialog for CSV/Excel selection
        file_path, _ = QFileDialog.getOpenFileName(
            self, 
            "Select Result File", 
            "", 
            "CSV or Excel Files (*.csv *.xlsx *.xls);;CSV Files (*.csv);;Excel Files (*.xlsx *.xls);;All Files (*)"
        )
        
        if not file_path:
            return
        
        try:
            # Load tabular data (supports CSV + Excel)
            ext = os.path.splitext(file_path)[1].lower()
            rows = []
            headers = []

            if ext in ('.xlsx', '.xls'):
                try:
                    import pandas as pd
                except ImportError:
                    QMessageBox.warning(
                        self,
                        "Missing Dependency",
                        "Reading Excel files requires pandas.\n\n"
                        "Install with:\n pip install pandas openpyxl"
                    )
                    return
                
                try:
                    df = pd.read_excel(file_path)
                except ImportError:
                    QMessageBox.warning(
                        self,
                        "Missing Dependency",
                        "Reading Excel files requires the openpyxl package.\n\n"
                        "Install with:\n pip install openpyxl"
                    )
                    return
                headers = [str(col) for col in df.columns]
                rows = df.to_dict(orient='records')
            else:
                with open(file_path, 'r', newline='', encoding='utf-8') as csvfile:
                    reader = csv.DictReader(csvfile)
                    
                    if not reader.fieldnames:
                        QMessageBox.warning(self, "Invalid CSV Format", "The CSV file has no header row.")
                        return
                    
                    headers = reader.fieldnames
                    rows = list(reader)

            if not rows:
                QMessageBox.warning(self, "Empty File", "The file contains no data.")
                return

            # Support both legacy and new formats; match columns case-insensitively
            field_map = {name.lower(): name for name in headers}
            required_new = [
                'examname', 'tenant', 'class', 'questionindex',
                'correctchoice', 'questioncategory', 'marks', 'wrongquestion'
            ]
            required_legacy = ['examname', 'class', 'questionindex', 'correctchoice', 'questiontype']

            def has_columns(required_cols):
                return all(col in field_map for col in required_cols)

            format_used = None
            if has_columns(required_new):
                format_used = 'new'
            elif has_columns(required_legacy):
                format_used = 'legacy'
            else:
                missing_new = [col for col in required_new if col not in field_map]
                missing_legacy = [col for col in required_legacy if col not in field_map]
                QMessageBox.warning(
                    self,
                    "Invalid File Format",
                    "Missing required columns.\n\n"
                    f"New format needs: {', '.join(required_new)}\n"
                    f"Legacy format needs: {', '.join(required_legacy)}\n\n"
                    f"Missing (new): {', '.join(missing_new)}\n"
                    f"Missing (legacy): {', '.join(missing_legacy)}"
                )
                return

            # Normalize rows to a consistent schema so the table header is stable
            results_data = []
            for row in rows:
                if format_used == 'new':
                    normalized = {
                        'examname': row.get(field_map['examname'], ''),
                        'tenant': row.get(field_map['tenant'], ''),
                        'class': row.get(field_map['class'], ''),
                        'questionIndex': row.get(field_map['questionindex'], ''),
                        'correctchoice': row.get(field_map['correctchoice'], ''),
                        'questionCategory': row.get(field_map['questioncategory'], ''),
                        'Marks': row.get(field_map['marks'], ''),
                        'WrongQuestion': row.get(field_map['wrongquestion'], '')
                    }
                else:  # legacy
                    normalized = {
                        'examname': row.get(field_map['examname'], ''),
                        'class': row.get(field_map['class'], ''),
                        'questionIndex': row.get(field_map['questionindex'], ''),
                        'correctchoice': row.get(field_map['correctchoice'], ''),
                        # Keep legacy column but surface it as questionCategory for consistency
                        'questionCategory': row.get(field_map['questiontype'], ''),
                    }
                    # Carry over any extra legacy columns if present
                    for extra_key in ('marks', 'wrongquestion'):
                        if extra_key in field_map:
                            normalized[extra_key.capitalize() if extra_key == 'marks' else 'WrongQuestion'] = row.get(field_map[extra_key], '')
                results_data.append(normalized)
            
            if not results_data:
                QMessageBox.warning(self, "Empty File", "The file contains no data.")
                return
            
            # Add uploaded results to the results panel
            self.results_panel.add_uploaded_results_tab(results_data)
            
            # Show success message
            QMessageBox.information(
                self, 
                "Upload Successful", 
                f"Successfully uploaded {len(results_data)} result records from {os.path.basename(file_path)}"
            )
            
            # Switch to the uploaded results tab
            self.results_panel.show_uploaded_results_tab()
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to upload result file: {str(e)}")

    def open_review_tool(self):
        """Open the ML Dataset Manual Review Tool as a popup window"""
        try:
            # Try to import the review tool
            import sys
            import os
            
            # Add tools directory to path if not already there
            tools_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'tools')
            if tools_dir not in sys.path:
                sys.path.insert(0, tools_dir)
            
            # Check if pandas is available
            try:
                import pandas as pd
            except (ImportError, ValueError) as e:
                from PyQt5.QtWidgets import QMessageBox
                QMessageBox.warning(
                    self,
                    "Missing Dependency",
                    "The ML Dataset Review Tool requires pandas.\n\n"
                    "To fix this issue:\n"
                    "1. Run: ./setup_fresh_env.sh\n"
                    "2. Activate: source venv/bin/activate\n"
                    "3. Restart the application\n\n"
                    f"Error: {str(e)[:100]}"
                )
                return
            
            # Import and create review tool window
            from manual_review_tool import CircleReviewTool
            
            # Create review tool as a separate window (not modal)
            self.review_window = CircleReviewTool()
            self.review_window.show()
            
            self.statusBar().showMessage('Opened ML Dataset Review Tool')
            
        except Exception as e:
            from PyQt5.QtWidgets import QMessageBox
            QMessageBox.critical(
                self,
                "Error",
                f"Failed to open review tool:\n{str(e)}\n\n"
                f"Make sure pandas is installed:\n"
                f"./setup_fresh_env.sh"
            )
    
    def resizeEvent(self, event):
        """Handle window resize to maintain image panel proportions"""
        super().resizeEvent(event)
        if hasattr(self, 'splitter'):
            # Calculate new sizes maintaining 20% for image panel (max 300px)
            total_width = self.splitter.width()
            image_panel_width = min(300, int(total_width * 0.2))
            results_panel_width = total_width - image_panel_width
            self.splitter.setSizes([image_panel_width, results_panel_width])
            
    def add_log_message(self, message):
        """Append a log message to the bottom of the results panel log area."""
        try:
            
            print("[DEBUG UI LOG] Slot entered")
            print(f"[DEBUG UI LOG] Message type: {type(message)}, value: {message}")

            if hasattr(self, 'results_panel') and hasattr(self.results_panel, 'add_to_processing_log'):
                print("[DEBUG UI LOG] Calling results_panel.add_to_processing_log")
                self.results_panel.add_to_processing_log(message)
                print("[DEBUG UI LOG] Called results_panel.add_to_processing_log successfully")
            else:
                print("[DEBUG UI LOG] results_panel or add_to_processing_log not found")
                print(f"[UI LOG] {message}")

            print("[DEBUG UI LOG] Slot completed")
        except Exception as e:
            print(f"[UI LOG ERROR] Exception in add_log_message: {e}")
