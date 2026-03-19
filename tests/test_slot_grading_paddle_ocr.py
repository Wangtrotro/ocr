from __future__ import annotations

from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from PIL import Image as PILImage

from src.obg.infra import image_parts
from src.obg.workflows.slot_grading_v1_paddle_ocr_image import _build_parts as build_parts_image
from src.obg.workflows.slot_grading_v1_paddle_ocr_text import _build_parts as build_parts_text


class _FakeResponse:
    def __init__(self, content: bytes) -> None:
        self.content = content

    def raise_for_status(self) -> None:
        return None


def _transparent_image_bytes() -> bytes:
    image = PILImage.new("RGBA", (2, 1), (0, 0, 0, 0))
    image.putpixel((1, 0), (0, 0, 0, 255))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class SlotGradingPaddleOCRTests(TestCase):
    def setUp(self) -> None:
        image_parts.IMG_URL_CACHE.clear()

    def tearDown(self) -> None:
        image_parts.IMG_URL_CACHE.clear()

    @patch("src.obg.infra.image_parts.requests.get")
    @patch("src.obg.workflows.slot_grading_v1_paddle_ocr_text.paddle_ocr")
    def test_text_workflow_replaces_student_image_with_ocr_text(self, mock_ocr, mock_get) -> None:
        mock_ocr.return_value = "根号3"
        mock_get.return_value = _FakeResponse(_transparent_image_bytes())

        parts = build_parts_text(
            question_text="题目正文",
            analysis_text='解析图 <img src="https://example.com/analysis.webp">',
            std_answer="标准答案",
            student_answer={"content": "https://example.com/answer.webp", "answer_type": "板书"},
            slot_index=1,
            as_image={"analysis"},
            enable_ocr=False,
            ocr_no_chinese=True,
            ocr_min_length=0,
        )

        images = [part for part in parts if isinstance(part, PILImage.Image)]
        texts = [part for part in parts if isinstance(part, str)]

        self.assertEqual(len(images), 1)
        self.assertIn("【作答区域1】对应的【学生作答(OCR)】: 根号3", texts)
        self.assertNotIn("https://example.com/answer.webp", texts)

    @patch("src.obg.infra.image_parts.requests.get")
    @patch("src.obg.workflows.slot_grading_v1_paddle_ocr_image.paddle_ocr")
    def test_image_workflow_keeps_student_image_and_appends_ocr_text(self, mock_ocr, mock_get) -> None:
        mock_ocr.return_value = "1/2"
        mock_get.return_value = _FakeResponse(_transparent_image_bytes())

        parts = build_parts_image(
            question_text="题目正文",
            analysis_text='解析图 <img src="https://example.com/analysis.webp">',
            std_answer="标准答案",
            student_answer={"content": "https://example.com/answer.webp", "answer_type": "板书"},
            slot_index=1,
            as_image={"analysis"},
            enable_ocr=False,
            ocr_no_chinese=True,
            ocr_min_length=0,
        )

        images = [part for part in parts if isinstance(part, PILImage.Image)]
        texts = [part for part in parts if isinstance(part, str)]

        self.assertEqual(len(images), 2)
        self.assertIn("【作答区域1】对应的【学生作答(OCR)】: 1/2", texts)

    @patch("src.obg.infra.image_parts.requests.get")
    @patch("src.obg.workflows.slot_grading_v1_paddle_ocr_image.paddle_ocr")
    def test_image_workflow_keeps_student_image_when_ocr_fails(self, mock_ocr, mock_get) -> None:
        mock_ocr.side_effect = RuntimeError("ocr failed")
        mock_get.return_value = _FakeResponse(_transparent_image_bytes())

        parts = build_parts_image(
            question_text="题目正文",
            analysis_text="",
            std_answer="标准答案",
            student_answer={"content": "https://example.com/answer.webp", "answer_type": "板书"},
            slot_index=1,
            as_image=set(),
            enable_ocr=False,
            ocr_no_chinese=True,
            ocr_min_length=0,
        )

        images = [part for part in parts if isinstance(part, PILImage.Image)]
        texts = [part for part in parts if isinstance(part, str)]

        self.assertEqual(len(images), 1)
        self.assertFalse(any("学生作答(OCR)" in part for part in texts))
