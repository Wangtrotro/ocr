from __future__ import annotations

import base64
from unittest import TestCase
from unittest.mock import Mock, patch

from src.obg.infra.paddle_ocr import _extract_markdown_text, ocr_image


class PaddleOCRTests(TestCase):
    def test_extract_markdown_text_joins_multiple_results(self) -> None:
        payload = {
            "result": {
                "layoutParsingResults": [
                    {"markdown": {"text": "  第一页  "}},
                    {"markdown": {"text": "第二页"}},
                ]
            }
        }

        self.assertEqual(_extract_markdown_text(payload), "第一页\n\n第二页")

    def test_extract_markdown_text_missing_result_raises(self) -> None:
        with self.assertRaises(ValueError):
            _extract_markdown_text({})

    @patch("src.obg.infra.paddle_ocr.requests.post")
    @patch("src.obg.infra.paddle_ocr.requests.get")
    def test_ocr_image_remote_url_posts_base64_and_reads_markdown(self, mock_get, mock_post) -> None:
        mock_get.return_value = Mock(content=b"image-bytes", raise_for_status=Mock())
        mock_post.return_value = Mock(
            raise_for_status=Mock(),
            json=Mock(
                return_value={
                    "result": {
                        "layoutParsingResults": [
                            {"markdown": {"text": "识别结果"}}
                        ]
                    }
                }
            ),
        )

        text = ocr_image("https://example.com/answer.png")

        self.assertEqual(text, "识别结果")
        mock_post.assert_called_once()
        payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(payload["fileType"], 1)
        self.assertEqual(base64.b64decode(payload["file"]), b"image-bytes")
