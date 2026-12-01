from pydantic import BaseModel, Field
from typing import Optional

class ExtractedLetterData(BaseModel):
    letter_number: str = Field(description="رقم الكتاب الرسمي المستخرج كما هو مكتوب سواء بأرقام عربية أو إنكليزية")
    letter_date: str = Field(description="تاريخ الكتاب بصيغة YYYY-MM-DD أو كما ورد في الوثيقة")
    sender_entity: str = Field(description="الجهة المرسلة أو الصادر منها الكتاب (الترويسة العليا)")
    recipient_entity: str = Field(description="الجهة المخاطبة أو المرسل إليها الكتاب (بعد عبارة إلى / السيد)")
    summary: str = Field(description="ملخص دقيق وموجز لموضوع ومحتوى الكتاب في سطرين أو ثلاثة")
    full_text: str = Field(description="النص الكامل المقروء من جميع صفحات الكتاب بدقة لأغراض الأرشفة والبحث")

class SettingsUpdate(BaseModel):
    provider: str
    model_name: str
    api_key: str
    default_sla_days: int = 3

class IncomingLetterCreate(BaseModel):
    letter_number: str
    letter_date: str
    sender_entity: str
    recipient_entity: str
    summary: str
    full_text: Optional[str] = ""
    file_path: str
    department_id: Optional[int] = None
    assigned_employee: Optional[str] = ""
    sla_days: int = 3

class OutgoingLetterCreate(BaseModel):
    outgoing_number: str
    outgoing_date: str
    recipient_entity: str
    subject: str
    summary: Optional[str] = ""
    file_path: Optional[str] = ""
    related_incoming_id: Optional[int] = None