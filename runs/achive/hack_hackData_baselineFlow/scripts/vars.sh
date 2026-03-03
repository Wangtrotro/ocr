#!/usr/bin/env bash
EXP_NAME="hack_hackData_baselineFlow"
DATASET="data/sub_questions_hack/sample_for_eval_hack.csv"
QUESTION_STORAGE="data/json_data"
CONCURRENCY=50
MODEL_NAME="doubao-seed-1-6-251015"
ENABLE_DOUBAO_THINKING=0
KEEP_RAW_HTML=1
AS_IMAGE="answer,analysis"
WORKFLOW_VERSION="v1"
ENABLE_OCR=0
OCR_NO_CHINESE=1
OCR_MIN_LENGTH=0

MERGE_MODE="merge1128"
HUMAN_LABEL="data/sub_questions_hack/human_label_all_wrong.csv"
MERGE_DATASET=""
MERGED_FILENAME="merged_with_labels_1128.csv"
ENABLE_MARKDOWN_REPORT=1
ENABLE_PER_SUBJECT_EXCLUDE=1
REPORT_TITLE="hack_hackData_baselineFlow 评估结果"
