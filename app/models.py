from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import relationship
from .database import Base

class SystemSetting(Base):
    """إعدادات النظام لاختيار مزود الذكاء الاصطناعي (مجاني/مدفوع) والموديل"""
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    provider = Column(String(50), default="gemini")  # gemini, groq, openai
    model_name = Column(String(100), default="gemini-2.5-flash")
    api_key = Column(String(255), default="")
    default_sla_days = Column(Integer, default=3)  # المهلة الافتراضية للرد بالأيام

class Department(Base):
    """الأقسام الإدارية في المؤسسة"""
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), unique=True, nullable=False)
    manager_name = Column(String(150), nullable=True)
    manager_email = Column(String(150), nullable=True)

    incoming_letters = relationship("IncomingLetter", back_populates="department")

class IncomingLetter(Base):
    """الكتب الواردة"""
    __tablename__ = "incoming_letters"

    id = Column(Integer, primary_key=True, index=True)
    letter_number = Column(String(100), index=True, nullable=False)  # رقم الكتاب
    letter_date = Column(String(50), nullable=False)               # تاريخ الكتاب
    sender_entity = Column(String(255), nullable=False)            # الجهة المرسلة
    recipient_entity = Column(String(255), nullable=False)         # الجهة المخاطبة
    summary = Column(Text, nullable=False)                         # ملخص الكتاب
    full_text = Column(Text, nullable=True)                        # النص الكامل المستخرج للبحث
    file_path = Column(String(500), nullable=False)                # مسار الملف المرفوع
    
    # الإحالة والمتابعة
    department_id = Column(Integer, ForeignKey("departments.id"), nullable=True)
    assigned_employee = Column(String(150), nullable=True)
    status = Column(String(50), default="pending")  # pending (قيد الإجراء), answered (تم الرد), overdue (متأخر)
    due_date = Column(DateTime, nullable=True)      # الموعد النهائي للإجابة
    created_at = Column(DateTime, default=datetime.utcnow)

    department = relationship("Department", back_populates="incoming_letters")
    outgoing_replies = relationship("OutgoingLetter", back_populates="related_incoming")
    alerts = relationship("Alert", back_populates="incoming_letter")

class OutgoingLetter(Base):
    """الكتب الصادرة"""
    __tablename__ = "outgoing_letters"

    id = Column(Integer, primary_key=True, index=True)
    outgoing_number = Column(String(100), unique=True, index=True, nullable=False)  # رقم الصادر
    outgoing_date = Column(String(50), nullable=False)                              # تاريخ الإصدار
    recipient_entity = Column(String(255), nullable=False)                          # الجهة المرسل إليها
    subject = Column(String(255), nullable=False)                                   # موضوع الكتاب
    summary = Column(Text, nullable=True)                                           # ملخص/نص الكتاب
    file_path = Column(String(500), nullable=True)                                  # مسار نسخة الكتاب الصادر
    
    # الربط بكتاب وارد (اختياري في حال كان رداً)
    related_incoming_id = Column(Integer, ForeignKey("incoming_letters.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    related_incoming = relationship("IncomingLetter", back_populates="outgoing_replies")

class Alert(Base):
    """التنبيهات الذكية المرسلة لمدير الأفراد عند تأخر الموظف"""
    __tablename__ = "alerts"

    id = Column(Integer, primary_key=True, index=True)
    incoming_letter_id = Column(Integer, ForeignKey("incoming_letters.id"), nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    incoming_letter = relationship("IncomingLetter", back_populates="alerts")