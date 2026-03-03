#!/usr/bin/env bash
EXP_NAME="exp_keephtml_asimg_answer_analysis_doubao_1_8_think"
DATASET="data/sub_questions/merged_with_labels_1128.csv"
QUESTION_STORAGE="data/json_data"
CONCURRENCY=10
MODEL_NAME="doubao-seed-1-8-251215"
ENABLE_DOUBAO_THINKING=1
KEEP_RAW_HTML=1
AS_IMAGE="answer,analysis"
WORKFLOW_VERSION=""
ENABLE_OCR=0
OCR_NO_CHINESE=1
OCR_MIN_LENGTH=0

MERGE_MODE="merge1128"
HUMAN_LABEL="data/human_label_result/human_label_1128_clean.csv"
MERGE_DATASET=""
MERGED_FILENAME="merged_with_labels_1128.csv"
ENABLE_MARKDOWN_REPORT=1
ENABLE_PER_SUBJECT_EXCLUDE=1
REPORT_TITLE="exp_keephtml_asimg_answer_analysis_doubao_1_8_think 评估结果"
