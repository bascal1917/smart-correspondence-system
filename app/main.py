import os
import shutil
import uuid
from datetime import datetime, timedelta
from typing import Optional
from fastapi import FastAPI, Depends, UploadFile, File, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_
from .database import engine, Base, get_db, SessionLocal
from . import models, schemas
from .services.vision_extractor import extract_document_data

Base.metadata.create_all(bind=engine)

UPLOAD_DIR = "uploads"
STATIC_DIR = os.path.join("app", "static")
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(STATIC_DIR, exist_ok=True)

app = FastAPI(
    title="نظام إدارة الصادر والوارد الذكي",
    description="نظام ويب داخلي لقراءة وأرشفة الكتب الرسمية باستخدام نماذج الرؤية (Vision AI)",
    version="1.0.0"
)

app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

def seed_initial_data():
    db = SessionLocal()
    try:
        if not db.query(models.SystemSetting).first():
            default_setting = models.SystemSetting(
                provider="gemini",
                model_name="gemini-2.5-flash",
                api_key="",
                default_sla_days=3
            )
            db.add(default_setting)

        if db.query(models.Department).count() == 0:
            depts = [
                models.Department(name="قسم الموارد البشرية وشؤون الأفراد", manager_name="مدير الأفراد"),
                models.Department(name="قسم الشؤون القانونية", manager_name="مدير القانونية"),
                models.Department(name="قسم تكنولوجيا المعلومات", manager_name="مدير تقنية المعلومات"),
                models.Department(name="قسم الشؤون المالية والإدارية", manager_name="مدير المالية"),
            ]
            db.add_all(depts)
        db.commit()
    finally:
        db.close()

seed_initial_data()

@app.get("/")
def serve_frontend():
    index_path = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "يرجى إنشاء ملف app/static/index.html"}

@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    settings = db.query(models.SystemSetting).first()
    return {
        "provider": settings.provider,
        "model_name": settings.model_name,
        "api_key_masked": f"{settings.api_key[:6]}...{settings.api_key[-4:]}" if len(settings.api_key) > 10 else "",
        "has_api_key": bool(settings.api_key),
        "default_sla_days": settings.default_sla_days
    }

@app.post("/api/settings")
def update_settings(payload: schemas.SettingsUpdate, db: Session = Depends(get_db)):
    settings = db.query(models.SystemSetting).first()
    settings.provider = payload.provider
    settings.model_name = payload.model_name
    if payload.api_key.strip():
        settings.api_key = payload.api_key.strip()
    settings.default_sla_days = payload.default_sla_days
    db.commit()
    return {"status": "updated", "provider": settings.provider, "model_name": settings.model_name}

@app.get("/api/departments")
def list_departments(db: Session = Depends(get_db)):
    return db.query(models.Department).all()

@app.post("/api/upload-file")
async def upload_generic_file(file: UploadFile = File(...)):
    """رفع نسخة من الكتاب الصادر (PDF أو صورة)"""
    allowed_ext = (".pdf", ".jpg", ".jpeg", ".png")
    if not file.filename.lower().endswith(allowed_ext):
        raise HTTPException(status_code=400, detail="يرجى رفع ملف بصيغة PDF أو JPG أو PNG فقط.")
    ext = os.path.splitext(file.filename)[1]
    saved_name = f"out_{uuid.uuid4().hex}{ext}"
    file_path = os.path.join(UPLOAD_DIR, saved_name)
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    return {"file_path": "/" + file_path.replace("\\", "/")}

@app.post("/api/extract-preview")
async def extract_preview(file: UploadFile = File(...), db: Session = Depends(get_db)):
    allowed_ext = (".pdf", ".jpg", ".jpeg", ".png")
    if not file.filename.lower().endswith(allowed_ext):
        raise HTTPException(status_code=400, detail="يرجى رفع ملف بصيغة PDF أو JPG أو PNG فقط.")

    ext = os.path.splitext(file.filename)[1]
    saved_name = f"{uuid.uuid4().hex}{ext}"
    file_path = os.path.join(UPLOAD_DIR, saved_name)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    settings = db.query(models.SystemSetting).first()
    try:
        extracted = extract_document_data(
            file_path=file_path,
            provider=settings.provider,
            model_name=settings.model_name,
            api_key=settings.api_key
        )
        return {
            "status": "success",
            "file_path": "/" + file_path.replace("\\", "/"),
            "extracted_data": extracted
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- مسارات الكتب الواردة ---

@app.post("/api/incoming")
def create_incoming_letter(payload: schemas.IncomingLetterCreate, db: Session = Depends(get_db)):
    due_date = datetime.utcnow() + timedelta(days=payload.sla_days)
    letter = models.IncomingLetter(
        letter_number=payload.letter_number,
        letter_date=payload.letter_date,
        sender_entity=payload.sender_entity,
        recipient_entity=payload.recipient_entity,
        summary=payload.summary,
        full_text=payload.full_text,
        file_path=payload.file_path,
        department_id=payload.department_id,
        assigned_employee=payload.assigned_employee,
        due_date=due_date,
        status="pending"
    )
    db.add(letter)
    db.commit()
    db.refresh(letter)
    return {"status": "saved", "id": letter.id, "letter_number": letter.letter_number}

@app.get("/api/incoming")
def list_incoming_letters(q: Optional[str] = Query(None), db: Session = Depends(get_db)):
    query = db.query(models.IncomingLetter).options(
        joinedload(models.IncomingLetter.department),
        joinedload(models.IncomingLetter.outgoing_replies)
    )
    if q and q.strip():
        search_term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                models.IncomingLetter.letter_number.ilike(search_term),
                models.IncomingLetter.sender_entity.ilike(search_term),
                models.IncomingLetter.recipient_entity.ilike(search_term),
                models.IncomingLetter.summary.ilike(search_term),
                models.IncomingLetter.full_text.ilike(search_term),
            )
        )
    letters = query.order_by(models.IncomingLetter.id.desc()).all()
    result = []
    for l in letters:
        replies = [r.outgoing_number for r in l.outgoing_replies]
        result.append({
            "id": l.id,
            "letter_number": l.letter_number,
            "letter_date": l.letter_date,
            "sender_entity": l.sender_entity,
            "recipient_entity": l.recipient_entity,
            "summary": l.summary,
            "file_path": l.file_path,
            "department_name": l.department.name if l.department else "غير محال",
            "assigned_employee": l.assigned_employee or "-",
            "status": l.status,
            "due_date": l.due_date.strftime("%Y-%m-%d") if l.due_date else "-",
            "replies": replies
        })
    return result

# --- مسارات الكتب الصادرة والربط ---

@app.get("/api/outgoing/next-number")
def get_next_outgoing_number(db: Session = Depends(get_db)):
    year = datetime.now().year
    count = db.query(models.OutgoingLetter).count() + 1
    return {
        "suggested_number": f"ص/{year}/{count}",
        "today_date": datetime.now().strftime("%Y-%m-%d")
    }

@app.post("/api/outgoing")
def create_outgoing_letter(payload: schemas.OutgoingLetterCreate, db: Session = Depends(get_db)):
    existing = db.query(models.OutgoingLetter).filter(
        models.OutgoingLetter.outgoing_number == payload.outgoing_number.strip()
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="رقم الصادر مستخدم مسبقاً، يرجى اختيار رقم آخر.")

    outgoing = models.OutgoingLetter(
        outgoing_number=payload.outgoing_number.strip(),
        outgoing_date=payload.outgoing_date,
        recipient_entity=payload.recipient_entity,
        subject=payload.subject,
        summary=payload.summary,
        file_path=payload.file_path,
        related_incoming_id=payload.related_incoming_id
    )
    db.add(outgoing)

    # تحديث حالة الكتاب الوارد المرتبط إلى "تم الرد" تلقائياً
    if payload.related_incoming_id:
        incoming = db.query(models.IncomingLetter).filter(
            models.IncomingLetter.id == payload.related_incoming_id
        ).first()
        if incoming:
            incoming.status = "answered"

    db.commit()
    db.refresh(outgoing)
    return {"status": "created", "id": outgoing.id, "outgoing_number": outgoing.outgoing_number}

@app.get("/api/outgoing")
def list_outgoing_letters(q: Optional[str] = Query(None), db: Session = Depends(get_db)):
    query = db.query(models.OutgoingLetter).options(joinedload(models.OutgoingLetter.related_incoming))
    if q and q.strip():
        search_term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                models.OutgoingLetter.outgoing_number.ilike(search_term),
                models.OutgoingLetter.recipient_entity.ilike(search_term),
                models.OutgoingLetter.subject.ilike(search_term),
                models.OutgoingLetter.summary.ilike(search_term),
            )
        )
    letters = query.order_by(models.OutgoingLetter.id.desc()).all()
    result = []
    for o in letters:
        result.append({
            "id": o.id,
            "outgoing_number": o.outgoing_number,
            "outgoing_date": o.outgoing_date,
            "recipient_entity": o.recipient_entity,
            "subject": o.subject,
            "summary": o.summary or "-",
            "file_path": o.file_path,
            "related_incoming_number": o.related_incoming.letter_number if o.related_incoming else None,
            "related_incoming_sender": o.related_incoming.sender_entity if o.related_incoming else None
        })
    return result