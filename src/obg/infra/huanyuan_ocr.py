from openai import OpenAI
import base64
import os
import mimetypes
import imghdr

client = OpenAI(
    api_key="EMPTY",
    base_url="http://localhost:8000/v1",
    timeout=3600
)

# 读取并编码本地图片文件
def encode_image(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

# 猜测MIME类型
def guess_mime_type(file_path):
    # 先尝试用imghdr猜测图片类型
    img_type = imghdr.what(file_path)
    if img_type:
        if img_type == 'jpeg':
            return 'image/jpeg'
        return f'image/{img_type}'
    
    # 再尝试通过文件扩展名猜测
    mime_type, _ = mimetypes.guess_type(file_path)
    if mime_type:
        return mime_type
    
    # 默认返回png类型
    return 'image/png'

def ocr(file_path, correct_answer = None):
    if file_path.startswith("http"):
        url = file_path
    else:
        base64_image = encode_image(file_path)
    
        # 猜测MIME类型
        mime_type = guess_mime_type(file_path)
        url = f"data:{mime_type};base64,{base64_image}"
    messages = [
        {"role": "system", "content": ""},
        {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": url
                    }
                },
                {
                    "type": "text",
                    "text": (
                        "图中是学生在白板上写下的作答答案，请一字不落的ocr图片中的文字 / 公式，不要输出其他任何的内容"
                    )
                }
            ]
        }
    ]

    if correct_answer:
        messages[1]['content'][1]['text'] += f"\n白板书写有歧义，请参考正确答案综合判断，参考答案是: {correct_answer}。"
    response = client.chat.completions.create(
        model="tencent/HunyuanOCR/",
        messages=messages,
        temperature=0.0,
        extra_body={
            "top_k": 1,
            "repetition_penalty": 1.0
        },
    )
    print(messages)
    ocr_result = response.choices[0].message.content
    return ocr_result
    
if __name__ == "__main__":
    for i in range(1):
        # print("【学生作答的OCR结果参考】:", ocr("标准.webp"))
        print("【学生作答的OCR结果参考】:", ocr("https://static.xiaoluxue.com/study-api/tmp/whiteboard_preview_0d734e9c-703f-4430-a413-16436e5b0b38.webp"))
        print("【学生作答的OCR结果参考】:", ocr("https://static.xiaoluxue.com/study-api/tmp/whiteboard_preview_0d734e9c-703f-4430-a413-16436e5b0b38.webp"))
        print("【学生作答的OCR结果参考】:", ocr("https://static.xiaoluxue.com/study-api/tmp/whiteboard_preview_0d734e9c-703f-4430-a413-16436e5b0b38.webp"))
        print("【学生作答的OCR结果参考】:", ocr("https://static.xiaoluxue.com/study-api/tmp/whiteboard_preview_0d734e9c-703f-4430-a413-16436e5b0b38.webp"))
        