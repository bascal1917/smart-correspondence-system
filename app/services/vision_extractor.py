import io
import json
import base64
from typing import List
import pypdfium2 as pdfium
from PIL import Image
from google import genai
from google.genai import types
from openai import OpenAI
from groq import Groq
from ..schemas import ExtractedLetterData

EXTRACTION_PROMPT = """
أنت خبير أرشفة إدارية وقراءة وثائق رسمية عربية.
حلل صور صفحات الكتاب الرسمي المرفقة بدقة متناهية، واستخرج المعلومات التالية:
1. رقم الكتاب (letter_number): استخرجه بدقة كما هو مكتوب (سواء أرقام عربية/هندية مثل ١٢٣/٤ أو إنكليزية 123/4). إذا لم يوجد اكتب "غير محدد".
2. تاريخ الكتاب (letter_date): استخرج التاريخ الموجود قرب رقم الكتاب.
3. الجهة المرسلة (sender_entity): اسم الوزارة، الهيئة، الدائرة، أو الجهة التي أصدرت الكتاب (عادة في الترويسة أعلى الصفحة).
4. الجهة المخاطبة (recipient_entity): الجهة الموجه إليها الكتاب (مثلاً: إلى / السيد مدير... أو م/ ...).
5. ملخص الكتاب (summary): لخّص فحوى الطلب أو الموضوع الرئيسي للكتاب بلغة عربية إدارية واضحة ومختصرة.
6. النص الكامل (full_text): انسخ كامل النص المقروء في جميع الصفحات بدقة لتمكين البحث النصي لاحقاً.

أرجع النتيجة بصيغة JSON حصراً تطابق المفاتيح المطلوبة دون أي نص إضافي خارج JSON.
"""

def file_to_pil_images(file_path: str, max_pages: int = 8) -> List[Image.Image]:
    """تحويل ملف PDF متعدد الصفحات أو ملف صورة إلى قائمة صور PIL باستخدام pypdfium2"""
    images: List[Image.Image] = []
    lower_path = file_path.lower()

    if lower_path.endswith(".pdf"):
        pdf = pdfium.PdfDocument(file_path)
        pages_to_read = min(len(pdf), max_pages)
        for page_num in range(pages_to_read):
            page = pdf[page_num]
            bitmap = page.render(scale=2.5)
            img = bitmap.to_pil().convert("RGB")
            images.append(img)
        pdf.close()
    else:
        img = Image.open(file_path).convert("RGB")
        images.append(img)

    return images

def pil_to_base64(img: Image.Image) -> str:
    """تحويل صورة PIL إلى نص Base64"""
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=90)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")

def extract_document_data(
    file_path: str,
    provider: str,
    model_name: str,
    api_key: str
) -> dict:
    """استخراج بيانات الكتاب باستخدام مزود Vision المختار (مجاني أو مدفوع)"""
    if not api_key or not api_key.strip():
        raise ValueError("مفتاح API غير مضبوط. يرجى إدخال مفتاح API في الإعدادات أولاً.")

    images = file_to_pil_images(file_path)
    provider = provider.lower().strip()

    # 1. الخيار المجاني الافتراضي: Google Gemini Vision
    if provider == "gemini":
        client = genai.Client(api_key=api_key.strip())
        contents = [EXTRACTION_PROMPT] + images
        response = client.models.generate_content(
            model=model_name or "gemini-2.5-flash",
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=ExtractedLetterData,
                temperature=0.1,
            ),
        )
        return json.loads(response.text)

    # تجهيز محتوى الصور بصيغة OpenAI/OpenRouter/Groq المتوافقة
    user_content = [
        {
            "type": "text",
            "text": EXTRACTION_PROMPT + "\nالمفاتيح المطلوبة: letter_number, letter_date, sender_entity, recipient_entity, summary, full_text"
        }
    ]
    for img in images:
        b64 = pil_to_base64(img)
        user_content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{b64}"}
        })

    # 2. الخيار المدفوع: OpenAI GPT-4o / GPT-4o-mini
    if provider == "openai":
        client = OpenAI(api_key=api_key.strip())
        response = client.chat.completions.create(
            model=model_name or "gpt-4o-mini",
            messages=[{"role": "user", "content": user_content}],
            response_format={"type": "json_object"},
            temperature=0.1,
        )
        return json.loads(response.choices[0].message.content)

    # 3. خيار OpenRouter (يدعم الموديلات المجانية والمدفوعة بمفتاح واحد)
    
    if provider == "openrouter":
        client = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key.strip(),
        )
        response = client.chat.completions.create(
            model=model_name or "google/gemma-4-31b-it:free",
            messages=[{"role": "user", "content": user_content}],
            response_format={"type": "json_object"},
            max_tokens=2048,
            temperature=0.1,
        )
        return json.loads(response.choices[0].message.content)

    # 4. الخيار المجاني السريع: Groq Cloud Vision
    if provider == "groq":
        client = Groq(api_key=api_key.strip())
        response = client.chat.completions.create(
            model=model_name or "meta-llama/llama-4-scout-17b-16e-instruct",
            messages=[{"role": "user", "content": user_content}],
            response_format={"type": "json_object"},
            temperature=0.1,
        )
        return json.loads(response.choices[0].message.content)

    raise ValueError(f"مزود الذكاء الاصطناعي غير مدعوم: {provider}")