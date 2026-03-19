#!/usr/bin/env bash
EXP_NAME="exp_keephtml_whiteboard_v1_paddle_ocr_image"
DATASET="data/merged_data/science_data_0226/eval_sample.csv"
QUESTION_STORAGE="data/json_data"
CONCURRENCY=50
MODEL_NAME="doubao-seed-1-6-251015"
ENABLE_DOUBAO_THINKING=0
KEEP_RAW_HTML=1
AS_IMAGE="answer,analysis"
WORKFLOW_VERSION="v1_paddle_ocr_image"
ENABLE_OCR=0
OCR_NO_CHINESE=1
OCR_MIN_LENGTH=0

MERGE_MODE="step6"
HUMAN_LABEL="data/human_label_data/science_data_0226/clean.csv"
MERGE_DATASET="data/merged_data/science_data_0226/eval_sample.csv"
MERGED_FILENAME="merged_with_labels.csv"
ENABLE_MARKDOWN_REPORT=0
ENABLE_PER_SUBJECT_EXCLUDE=1
REPORT_TITLE="exp_keephtml_whiteboard_v1_paddle_ocr_image 评估结果"
