#!/usr/bin/env python3
"""
Pipeline Stages Module

This module provides a modular, class-based approach to the image processing pipeline.
Each stage inherits from a base class and can be easily added, removed, or modified.
"""

import os
import cv2
import numpy as np
import re
import shutil
import time
from typing import Dict, Any, Optional, Tuple, List

# Import base class
from .base_stage import PipelineStage

# Import stage implementations
from .aruco_check_stage import ArUcoCheckStage
from .orientation_check_stage import OrientationCheckStage
from .qr_reading_stage import QrReadingStage
from .qr_context_stage import QrContextStage
from .roll_number_extraction_stage import RollNumberExtractionStage
from .fetch_student_stage import FetchStudentStage
from .omr_processing_stage import OMRProcessingStage
from .omr_processing_second_stage import OMRProcessingSecondStage
from .omr_answer_extraction_stage import OMRAnswerExtractionStage
from .answer_validation_stage import AnswerValidationStage
from .api_upload_stage import APIUploadStage
from .omr_qr import OmrQrReader, OmrQrResult, QrStatus


class PipelineManager:
    """
    Manages the pipeline stages and orchestrates the processing flow.
    """
    
    def __init__(self, processor_instance):
        """
        Initialize the pipeline manager.
        
        Args:
            processor_instance: Reference to the ImageProcessor instance
        """
        class_name = self.__class__.__name__
        print(f"[{class_name}] Initializing PipelineManager")
        
        self.processor = processor_instance
        self.stages = []
        
        print(f"[{class_name}] Calling _initialize_default_stages()")
        self._initialize_default_stages()
        print(f"[{class_name}] PipelineManager initialized with {len(self.stages)} stages")
    
    def _initialize_default_stages(self):
        """Initialize the default pipeline stages."""
        class_name = self.__class__.__name__
        print(f"[{class_name}] Creating default pipeline stages")
        
        # Core stages (always included)
        self.stages = [
            QrContextStage(self.processor),  # Capture metadata even if later marker checks fail
            ArUcoCheckStage(self.processor),
            OrientationCheckStage(self.processor),
            QrReadingStage(self.processor),
            RollNumberExtractionStage(self.processor),
            FetchStudentStage(self.processor),  # Fetch student data after roll number extraction
            OMRProcessingStage(self.processor),  # Pass 1: Regular column detection
            OMRProcessingSecondStage(self.processor),  # Pass 2: Estimate missing columns if needed
            OMRAnswerExtractionStage(self.processor),
            AnswerValidationStage(self.processor),  # Validate and detect answers
            APIUploadStage(self.processor)
        ]
        
        # NOTE: ML Dataset Generator stage is DISABLED by default
        # To enable, manually add it: processor.pipeline_manager.add_stage(MLDatasetGeneratorStage(processor), position=6)
        
        print(f"[{class_name}] Default stages created:")
        for i, stage in enumerate(self.stages, 1):
            print(f"[{class_name}]   Stage {i}: {stage.get_stage_name()} - {stage.get_stage_description()}")
    
    def add_stage(self, stage: PipelineStage, position: Optional[int] = None):
        """
        Add a new stage to the pipeline.
        
        Args:
            stage: PipelineStage instance to add
            position: Position to insert the stage (None for end)
        """
        class_name = self.__class__.__name__
        print(f"[{class_name}] add_stage() called")
        print(f"[{class_name}] Adding stage: {stage.get_stage_name()}")
        print(f"[{class_name}] Position: {'end' if position is None else position}")
        
        if position is None:
            self.stages.append(stage)
            print(f"[{class_name}] Stage appended to end of pipeline")
        else:
            self.stages.insert(position, stage)
            print(f"[{class_name}] Stage inserted at position {position}")
        
        print(f"[{class_name}] Pipeline now has {len(self.stages)} stages")
    
    def remove_stage(self, stage_name: str) -> bool:
        """
        Remove a stage from the pipeline.
        
        Args:
            stage_name: Name of the stage to remove
            
        Returns:
            True if stage was removed, False if not found
        """
        class_name = self.__class__.__name__
        print(f"[{class_name}] remove_stage() called")
        print(f"[{class_name}] Looking for stage: {stage_name}")
        
        for i, stage in enumerate(self.stages):
            if stage.get_stage_name() == stage_name:
                print(f"[{class_name}] Stage found at position {i}")
                del self.stages[i]
                print(f"[{class_name}] Stage removed successfully")
                print(f"[{class_name}] Pipeline now has {len(self.stages)} stages")
                return True
        
        print(f"[{class_name}] Stage not found: {stage_name}")
        return False
    
    def get_stage(self, stage_name: str) -> Optional[PipelineStage]:
        """
        Get a stage by name.
        
        Args:
            stage_name: Name of the stage to retrieve
            
        Returns:
            PipelineStage instance or None if not found
        """
        for stage in self.stages:
            if stage.get_stage_name() == stage_name:
                return stage
        return None
    
    def get_stages_info(self) -> List[Dict[str, str]]:
        """
        Get information about all stages.
        
        Returns:
            List of dictionaries with stage information
        """
        return [
            {
                "name": stage.get_stage_name(),
                "description": stage.get_stage_description()
            }
            for stage in self.stages
        ]
    
    def _validate_and_load_uploaded_results(self, initial_context: Dict[str, Any], context: Dict[str, Any]) -> bool:
        """
        Validate and load uploaded results data into context.
        
        Args:
            initial_context: Initial context containing uploaded_results_data and other parameters
            context: Main context dictionary to update
            
        Returns:
            True if validation passed and data loaded, False otherwise
        """
        class_name = self.__class__.__name__
        
        print(f"[{class_name}] ========================================")
        print(f"[{class_name}] Validating Uploaded Results")
        print(f"[{class_name}] ========================================")
        
        # Check if uploaded results data exists
        uploaded_results_data = initial_context.get('uploaded_results_data') if initial_context else None
        
        if not uploaded_results_data:
            if context.get('uploaded_answer_key'):
                print(f"[{class_name}] Using answer key already supplied in context.")
                return True
            if self.get_stage('api_upload') is not None:
                error_msg = (
                    "No answer key loaded. Use 'Upload Results' to load the answer-key "
                    "Excel/CSV file before processing and uploading marks."
                )
                context['uploaded_results_validation_error'] = error_msg
                print(f"[{class_name}] ❌ ERROR: {error_msg}")
                return False
            print(f"[{class_name}] ℹ️  No uploaded results data found. Pipeline will proceed without answer key.")
            return True  # Not an error - just proceed without answer key
        
        print(f"[{class_name}] Uploaded results data found: {len(uploaded_results_data)} rows")
        
        # Validate columns
        expected_columns = ['examname', 'class', 'questionIndex', 'correctchoice', 
                          'questionCategory', 'Marks', 'WrongQuestion']
        
        if len(uploaded_results_data) == 0:
            print(f"[{class_name}] ❌ ERROR: Uploaded results data is empty")
            return False
        
        # Check first row for column names
        first_row = uploaded_results_data[0]
        actual_columns = list(first_row.keys())
        
        # Check for required columns (case-insensitive)
        missing_columns = []
        column_map = {col.lower(): col for col in actual_columns}
        
        for expected_col in expected_columns:
            if expected_col.lower() not in column_map:
                missing_columns.append(expected_col)
        
        if missing_columns:
            print(f"[{class_name}] ❌ ERROR: Missing required columns: {missing_columns}")
            print(f"[{class_name}] Found columns: {actual_columns}")
            return False
        
        print(f"[{class_name}] ✅ All required columns found")
        
        # Validate class number match
        context_class_number = initial_context.get('class_number') if initial_context else None
        if context_class_number is None:
            print(f"[{class_name}] ⚠️  WARNING: No class_number in context. Skipping class validation.")
        else:
            # Get class from first row (assuming all rows have same class)
            uploaded_class = str(first_row.get(column_map.get('class', 'class'), '')).strip()
            context_class_str = str(context_class_number).strip()
            
            # Try to match class values (handle leading zeros)
            uploaded_class_int = None
            try:
                uploaded_class_int = int(uploaded_class)
            except (ValueError, TypeError):
                pass
            
            context_class_int = None
            try:
                context_class_int = int(context_class_str)
            except (ValueError, TypeError):
                pass
            
            # Compare as integers if both can be converted, otherwise as strings
            if uploaded_class_int is not None and context_class_int is not None:
                if uploaded_class_int != context_class_int:
                    print(f"[{class_name}] ❌ ERROR: Class mismatch!")
                    print(f"[{class_name}]    Expected (from dropdown): {context_class_int}")
                    print(f"[{class_name}]    Found (in uploaded data): {uploaded_class_int}")
                    return False
            elif uploaded_class != context_class_str:
                print(f"[{class_name}] ❌ ERROR: Class mismatch!")
                print(f"[{class_name}]    Expected (from dropdown): {context_class_str}")
                print(f"[{class_name}]    Found (in uploaded data): {uploaded_class}")
                return False
            
            print(f"[{class_name}] ✅ Class validation passed: {context_class_int or context_class_str}")
        
        # Validate row count matches num_questions
        context_num_questions = initial_context.get('num_questions') if initial_context else None
        if context_num_questions is None:
            print(f"[{class_name}] ⚠️  WARNING: No num_questions in context. Skipping row count validation.")
        else:
            num_rows = len(uploaded_results_data)
            if num_rows != context_num_questions:
                print(f"[{class_name}] ❌ ERROR: Row count mismatch!")
                print(f"[{class_name}]    Expected (from dropdown): {context_num_questions}")
                print(f"[{class_name}]    Found (in uploaded data): {num_rows}")
                return False
            
            print(f"[{class_name}] ✅ Row count validation passed: {num_rows} rows")
        
        # Transform data into ordered array
        print(f"[{class_name}] Transforming uploaded results data...")
        answer_key = []
        
        # Sort by questionIndex to ensure correct order
        try:
            sorted_data = sorted(uploaded_results_data, 
                               key=lambda x: int(str(x.get(column_map.get('questionindex', 'questionIndex'), 0)) or 0))
        except (ValueError, TypeError) as e:
            print(f"[{class_name}] ⚠️  WARNING: Could not sort by questionIndex: {e}")
            sorted_data = uploaded_results_data
        
        for row in sorted_data:
            # Get values with fallbacks
            correctchoice_str = str(row.get(column_map.get('correctchoice', 'correctchoice'), '')).strip().upper()
            questioncategory = str(row.get(column_map.get('questioncategory', 'questionCategory'), '')).strip()
            marks_str = str(row.get(column_map.get('marks', 'Marks'), '0')).strip()
            wrongquestion_str = str(row.get(column_map.get('wrongquestion', 'WrongQuestion'), '0')).strip()
            
            # Convert A,B,C,D to 1,2,3,4 (0-indexed: 0,1,2,3)
            choice_to_index = {'A': 0, 'B': 1, 'C': 2, 'D': 3}
            correctchoice_index = choice_to_index.get(correctchoice_str, -1)
            
            if correctchoice_index == -1:
                print(f"[{class_name}] ⚠️  WARNING: Invalid correctchoice '{correctchoice_str}'. Expected A, B, C, or D.")
                # Try to parse as number (0-3 or 1-4)
                try:
                    num_choice = int(correctchoice_str)
                    if 1 <= num_choice <= 4:
                        correctchoice_index = num_choice - 1  # Convert 1-4 to 0-3
                    elif 0 <= num_choice <= 3:
                        correctchoice_index = num_choice
                    else:
                        correctchoice_index = -1
                except (ValueError, TypeError):
                    correctchoice_index = -1
            
            # Convert marks and wrongquestion to int/bool
            try:
                marks = int(marks_str) if marks_str else 0
            except (ValueError, TypeError):
                marks = 0
            
            try:
                wrongquestion = bool(int(wrongquestion_str)) if wrongquestion_str else False
            except (ValueError, TypeError):
                wrongquestion = False
            
            answer_key.append({
                'correctchoice': correctchoice_index,
                'award_on_attempt': ',' in correctchoice_str,
                'questioncategory': questioncategory,
                'marks': marks,
                'wrongquestion': wrongquestion
            })
        
        print(f"[{class_name}] ✅ Transformed {len(answer_key)} questions into answer key")
        
        # Log first 10 elements
        print(f"[{class_name}] First 10 answer key elements:")
        for i, item in enumerate(answer_key[:10], 1):
            print(f"[{class_name}]   [{i}] correctchoice={item['correctchoice']}, "
                  f"questioncategory='{item['questioncategory']}', "
                  f"marks={item['marks']}, wrongquestion={item['wrongquestion']}")
        
        # Load into context
        context['uploaded_answer_key'] = answer_key
        print(f"[{class_name}] ✅ Uploaded answer key loaded into context")
        print(f"[{class_name}] ========================================")
        
        return True
    
    def process_image(self, image_path: str, output_folder: str, initial_context: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Process an image through all pipeline stages.
        
        Args:
            image_path: Path to the image to process
            output_folder: Base output folder for results
            initial_context: Optional initial context values to merge into context (tenant, zone, class_number, year, etc.)
            
        Returns:
            Dictionary with processing results and stage information
        """
        class_name = self.__class__.__name__
        filename = os.path.basename(image_path)
        name_without_ext = os.path.splitext(filename)[0]
        
        print(f"[{class_name}] ========================================")
        print(f"[{class_name}] STARTING PIPELINE PROCESSING")
        print(f"[{class_name}] ========================================")
        print(f"[{class_name}] Image: {filename}")
        print(f"[{class_name}] Full path: {image_path}")
        print(f"[{class_name}] Output folder: {output_folder}")
        print(f"[{class_name}] Total pipeline stages: {len(self.stages)}")
        
        # Initialize pipeline result
        pipeline_result = {
            "filename": filename,
            "success": False,
            "stages": {},
            "stage_times": {},
            "error_stage": None,
            "error_message": None,
            "output_path": None,
            "api_upload_success": False,
            "total_time_seconds": None
        }
        
        print(f"[{class_name}] Pipeline result initialized")
        
        # Context to pass between stages
        context = {
            "original_image_path": image_path,
            "current_image_path": image_path
        }
        
        # Merge initial context if provided
        if initial_context:
            context.update(initial_context)
            print(f"[{class_name}] Initial context merged: {list(initial_context.keys())}")

        try:
            original_image = cv2.imread(image_path)
            initial_qr_result = OmrQrReader().read([("original", original_image)])
        except Exception as error:
            initial_qr_result = OmrQrResult(
                status=QrStatus.DETECTED_UNREADABLE,
                message=f"QR reading failed: {type(error).__name__}",
            )
        context["qr_result"] = initial_qr_result
        pipeline_result["qr_result"] = initial_qr_result
        if initial_qr_result.is_valid:
            qr_identity = initial_qr_result.data.as_dict()
            context["qr_identity"] = qr_identity
            context["qr_studentID"] = initial_qr_result.data.student_code
            context["qr_exam_roll_number"] = initial_qr_result.data.full_exam_roll_number
            pipeline_result["identity"] = qr_identity
        print(f"[{class_name}] Initial QR status: {initial_qr_result.status.value}")

        print(f"[{class_name}] Context initialized - Keys: {list(context.keys())}")
        
        # Log initial context state
        if self.stages:
            self.stages[0].log_context(context, prefix=" [Initial Context]")
        
        print(f"[{class_name}] ========================================\n")
        
        try:
            pipeline_start_time = time.time()
            
            # Validate and load uploaded results if available
            uploaded_results_loaded = self._validate_and_load_uploaded_results(initial_context, context)
            if uploaded_results_loaded is False:
                # Validation failed - stop processing
                error_msg = context.get('uploaded_results_validation_error', "Uploaded results validation failed")
                print(f"[{class_name}] ❌ PIPELINE FAILED: {error_msg}")
                print(f"[{class_name}] Stopping pipeline processing")
                
                pipeline_result["error_stage"] = "uploaded_results_validation"
                pipeline_result["error_message"] = error_msg
                pipeline_result["total_time_seconds"] = time.time() - pipeline_start_time
                
                print(f"[{class_name}] Calling handle_pipeline_error()")
                if self.stages:
                    return self.stages[0].handle_pipeline_error(image_path, output_folder, pipeline_result)
                else:
                    return pipeline_result
            
            # Process through each stage
            for stage_index, stage in enumerate(self.stages, 1):
                stage_name = stage.get_stage_name()
                stage_desc = stage.get_stage_description()
                
                print(f"[{class_name}] ========================================")
                print(f"[{class_name}] STAGE {stage_index}/{len(self.stages)}: {stage_name}")
                print(f"[{class_name}] Description: {stage_desc}")
                print(f"[{class_name}] Processing: {filename}")
                print(f"[{class_name}] Current image path: {context['current_image_path']}")
                print(f"[{class_name}] ========================================")
                
                # Process the stage with timing
                print(f"[{class_name}] Calling stage.run_with_timing()...")
                stage_result = stage.run_with_timing(context["current_image_path"], context)
                print(f"[{class_name}] Stage run_with_timing() returned")
                print(f"[{class_name}] Stage result success: {stage_result.get('success')}")
                print(f"[{class_name}] Stage elapsed time: {stage_result.get('elapsed_seconds', 0):.3f}s")
                
                pipeline_result["stages"][stage_name] = stage_result
                if stage_name == "qr_reading":
                    pipeline_result["qr_result"] = stage_result.get("qr_result")
                    if stage_result.get("qr_identity"):
                        pipeline_result["identity"] = stage_result["qr_identity"]
                        pipeline_result["qr_studentID"] = stage_result["qr_studentID"]
                        pipeline_result["qr_exam_roll_number"] = stage_result["qr_exam_roll_number"]
                # Store timing
                if "elapsed_seconds" in stage_result:
                    pipeline_result["stage_times"][stage_name] = stage_result["elapsed_seconds"]
                print(f"[{class_name}] Stage result stored in pipeline_result")
                
                # Check if stage failed
                if not stage_result["success"]:
                    error_msg = stage_result.get("error", "Unknown error")
                    print(f"[{class_name}] ❌ STAGE FAILED: {stage_name}")
                    print(f"[{class_name}] Error: {error_msg}")
                    print(f"[{class_name}] Stopping pipeline processing")
                    
                    pipeline_result["error_stage"] = stage_name
                    pipeline_result["error_message"] = error_msg
                    pipeline_result["context"] = context  # Add context for roll number access
                    if "stage_times" in context:
                        pipeline_result["stage_times"] = context["stage_times"]
                    pipeline_result["total_time_seconds"] = time.time() - pipeline_start_time
                    
                    print(f"[{class_name}] Calling handle_pipeline_error()")
                    return stage.handle_pipeline_error(image_path, output_folder, pipeline_result)
                
                print(f"[{class_name}] ✅ Stage completed successfully")
                
                # Update context with stage results
                print(f"[{class_name}] Updating context with stage results")
                context.update(stage_result)
                print(f"[{class_name}] Context updated - Keys: {list(context.keys())}")
                
                # Update current image path if stage produced a new image
                if "rotated_image_path" in stage_result:
                    old_path = context["current_image_path"]
                    context["current_image_path"] = stage_result["rotated_image_path"]
                    print(f"[{class_name}] Current image path updated:")
                    print(f"[{class_name}]   Old: {os.path.basename(old_path)}")
                    print(f"[{class_name}]   New: {os.path.basename(context['current_image_path'])}")
                
                # Log complete context state after this stage
                stage.log_context(context, prefix=f" [After {stage_name}]")
                
                print(f"[{class_name}] Stage {stage_index}/{len(self.stages)} complete\n")
            
            # All stages successful
            print(f"[{class_name}] ========================================")
            print(f"[{class_name}] ALL STAGES COMPLETED SUCCESSFULLY")
            print(f"[{class_name}] ========================================")
            
            # Log final context state
            if self.stages:
                self.stages[0].log_context(context, prefix=" [Final Context]")
            
            pipeline_result["success"] = True
            pipeline_result["output_path"] = context["current_image_path"]
            pipeline_result["api_upload_success"] = True
            pipeline_result["total_time_seconds"] = time.time() - pipeline_start_time
            if "stage_times" in context:
                pipeline_result["stage_times"] = context["stage_times"]
            
            print(f"[{class_name}] Pipeline result marked as successful")
            
            # Move to success folder with roll number as filename
            success_folder = os.path.join(output_folder, "success")
            print(f"[{class_name}] Creating success folder: {success_folder}")
            os.makedirs(success_folder, exist_ok=True)
            print(f"[{class_name}] Success folder created/verified")
            
            # Get roll number for filename
            roll_number = context.get('roll_number', 'Unknown')
            # Sanitize roll number for filename
            safe_roll_number = "".join(c for c in roll_number if c.isalnum() or c in ('_', '-'))
            if not safe_roll_number or safe_roll_number == 'Unknown':
                safe_roll_number = name_without_ext
            
            # Use visualization image (with green marked circles) instead of original
            viz_image_path = context.get('visualization_image_path')
            if viz_image_path and os.path.exists(viz_image_path):
                print(f"[{class_name}] Using visualization image: {os.path.basename(viz_image_path)}")
                success_image = cv2.imread(viz_image_path)
            else:
                print(f"[{class_name}] Visualization not found, using current image")
                success_image = cv2.imread(context["current_image_path"])
            
            # Add big GREEN "SUCCESS" text at top with details
            if success_image is not None:
                height, width = success_image.shape[:2]
                
                # Get data for display
                marked_count = context.get('marked_count', 0)
                student_class = context.get('student_class')
                exam_code = context.get('exam_code')
                student_code = context.get('student_code')
                
                # Main SUCCESS text
                text = "SUCCESS"
                font_big = cv2.FONT_HERSHEY_DUPLEX
                font_small = cv2.FONT_HERSHEY_SIMPLEX
                font_scale_big = 3.0
                font_scale_small = 0.8
                thickness_big = 8
                thickness_small = 2
                
                # Get text size for centering
                (text_width, text_height), baseline = cv2.getTextSize(text, font_big, font_scale_big, thickness_big)
                text_x = (width - text_width) // 2
                text_y = 80  # 80 pixels from top
                
                # Draw SUCCESS text with black shadow
                cv2.putText(success_image, text, (text_x+3, text_y+3), font_big, font_scale_big, (0, 0, 0), thickness_big)
                cv2.putText(success_image, text, (text_x, text_y), font_big, font_scale_big, (0, 255, 0), thickness_big)
                
                # Add details below SUCCESS text
                details_y = text_y + text_height + 20
                line_height = 30
                details_x = 50  # Left margin
                
                # 1. Exam Roll Number
                detail_line = f"Exam Roll Number: {roll_number}"
                cv2.putText(success_image, detail_line, (details_x+2, details_y+2), 
                           font_small, font_scale_small, (0, 0, 0), thickness_small)
                cv2.putText(success_image, detail_line, (details_x, details_y), 
                           font_small, font_scale_small, (0, 255, 0), thickness_small)
                
                # 2. Class (if available)
                details_y += line_height
                if student_class is not None:
                    detail_line = f"Class: {student_class}"
                    cv2.putText(success_image, detail_line, (details_x+2, details_y+2), 
                               font_small, font_scale_small, (0, 0, 0), thickness_small)
                    cv2.putText(success_image, detail_line, (details_x, details_y), 
                               font_small, font_scale_small, (0, 255, 0), thickness_small)
                    details_y += line_height
                
                # 3. ExamCode (if available)
                if exam_code is not None:
                    detail_line = f"ExamCode: {exam_code}"
                    cv2.putText(success_image, detail_line, (details_x+2, details_y+2), 
                               font_small, font_scale_small, (0, 0, 0), thickness_small)
                    cv2.putText(success_image, detail_line, (details_x, details_y), 
                               font_small, font_scale_small, (0, 255, 0), thickness_small)
                    details_y += line_height
                
                # 4. StudentCode (if available)
                if student_code is not None:
                    detail_line = f"StudentCode: {student_code}"
                    cv2.putText(success_image, detail_line, (details_x+2, details_y+2), 
                               font_small, font_scale_small, (0, 0, 0), thickness_small)
                    cv2.putText(success_image, detail_line, (details_x, details_y), 
                               font_small, font_scale_small, (0, 255, 0), thickness_small)
                    details_y += line_height
                
                # 5. Number of answers Marked
                detail_line = f"Number of answers Marked: {marked_count}"
                cv2.putText(success_image, detail_line, (details_x+2, details_y+2), 
                           font_small, font_scale_small, (0, 0, 0), thickness_small)
                cv2.putText(success_image, detail_line, (details_x, details_y), 
                           font_small, font_scale_small, (0, 255, 0), thickness_small)
                
                # 6. Number of Answers correct (blank for now)
                details_y += line_height
                detail_line = "Number of Answers correct: _____"
                cv2.putText(success_image, detail_line, (details_x+2, details_y+2), 
                           font_small, font_scale_small, (0, 0, 0), thickness_small)
                cv2.putText(success_image, detail_line, (details_x, details_y), 
                           font_small, font_scale_small, (255, 255, 255), thickness_small)  # White for blank
                
                # 7. Marks obtained (blank for now)
                details_y += line_height
                detail_line = "Marks obtained: _____"
                cv2.putText(success_image, detail_line, (details_x+2, details_y+2), 
                           font_small, font_scale_small, (0, 0, 0), thickness_small)
                cv2.putText(success_image, detail_line, (details_x, details_y), 
                           font_small, font_scale_small, (255, 255, 255), thickness_small)  # White for blank
                
                print(f"[{class_name}] Added GREEN 'SUCCESS' text with details to image")
                print(f"[{class_name}]   Roll Number: {roll_number}")
                print(f"[{class_name}]   Marked Answers: {marked_count}")
            
            final_output_path = os.path.join(success_folder, f"{safe_roll_number}.png")
            print(f"[{class_name}] Saving success image to: {final_output_path}")
            cv2.imwrite(final_output_path, success_image)
            print(f"[{class_name}] Success image saved")
            
            pipeline_result["output_path"] = final_output_path
            
            print(f"[{class_name}] ✅ PIPELINE COMPLETED SUCCESSFULLY for {filename}")
            print(f"[{class_name}] Final output: {final_output_path}")
            print(f"[{class_name}] ========================================\n")
            
            return pipeline_result
            
        except Exception as e:
            error_msg = f"Unexpected error: {str(e)}"
            print(f"[{class_name}] ========================================")
            print(f"[{class_name}] ❌ PIPELINE EXCEPTION")
            print(f"[{class_name}] ========================================")
            print(f"[{class_name}] Exception: {error_msg}")
            print(f"[{class_name}] Exception type: {type(e).__name__}")
            print(f"[{class_name}] Image: {filename}")
            
            pipeline_result["error_stage"] = "pipeline_exception"
            pipeline_result["error_message"] = error_msg
            
            # Use the first stage for error handling (they all have the same error handling methods)
            if self.stages:
                print(f"[{class_name}] Calling handle_pipeline_error() on first stage")
                return self.stages[0].handle_pipeline_error(image_path, output_folder, pipeline_result)
            else:
                print(f"[{class_name}] No stages available for error handling")
                return pipeline_result
