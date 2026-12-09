from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Form
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
import os, shutil
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from database import engine, SessionLocal
import models, schemas
from datetime import datetime, timedelta, timezone, date
from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional
from config import ACCESS_TOKEN_EXPIRE_MINUTES

models.Base.metadata.create_all(bind=engine)



def archive_course_snapshot(db: Session, course: models.Course, archive_status: str = "Active"):
    teacher = db.query(models.User).filter(models.User.id == course.teacher_id).first()
    enrollments = db.query(models.Enrollment).filter(models.Enrollment.course_id == course.id).all()

    history = db.query(models.CourseBatchHistory).filter(
        models.CourseBatchHistory.course_id == course.id
    ).first()

    if not history:
        history = models.CourseBatchHistory(course_id=course.id)
        db.add(history)

    history.course_title = course.title
    history.category = getattr(course, "category", "General")
    history.teacher_id = course.teacher_id
    history.teacher_name = teacher.name if teacher else "Unassigned"
    history.teacher_email = teacher.email if teacher else "-"
    history.start_date = str(getattr(course, "start_date", "")) or None
    history.end_date = str(getattr(course, "end_date", "")) or None
    history.fee = getattr(course, "fee", 0)
    history.total_students = len(enrollments)
    history.status = archive_status
    db.commit()
    db.refresh(history)

    db.query(models.CourseBatchStudentRecord).filter(
        models.CourseBatchStudentRecord.batch_history_id == history.id
    ).delete()

    for enr in enrollments:
        stu = db.query(models.User).filter(models.User.id == enr.student_id).first()
        fee_rec = db.query(models.Fee).filter(
            models.Fee.student_id == enr.student_id,
            models.Fee.course_id == course.id
        ).first()
        db.add(models.CourseBatchStudentRecord(
            batch_history_id=history.id,
            course_id=course.id,
            student_id=enr.student_id,
            student_name=stu.name if stu else f"Student #{enr.student_id}",
            student_email=stu.email if stu else "-",
            enrolled_date=str(getattr(enr, "enrolled_at", "")) or None,
            fee_status=fee_rec.status if fee_rec else "Unpaid"
        ))
    db.commit()



with SessionLocal() as db:
    for existing_course in db.query(models.Course).all():
        archive_course_snapshot(db, existing_course, "Active")



app = FastAPI(title="EDU-PRO-LMS")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs("uploads/pfp", exist_ok=True)
os.makedirs("uploads/lectures", exist_ok=True)
os.makedirs("uploads/assignments", exist_ok=True)
os.makedirs("uploads/submissions", exist_ok=True)
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = "HS256"
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")


def hash_password(password: str):
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str):
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": int(expire.timestamp())})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(models.User).filter(models.User.email == email).first()
    if user is None:
        raise credentials_exception
    return user


def require_role(allowed_role: list):
    def role_checker(current_user: models.User = Depends(get_current_user)):
        if current_user.role not in allowed_role:
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to perform this action",
            )
        return current_user

    return role_checker


def create_super_admin():
    db = SessionLocal()
    try:
        existing_admin = db.query(models.User).filter(models.User.role == "admin").first()
        if not existing_admin:
            new_admin = models.User(
                name="Ammar",
                email=os.getenv("ADMIN_EMAIL"),
                hashed_password=hash_password(os.getenv("ADMIN_PASSWORD")),
                role="admin",
                on_boarding=4,
                is_verified=True,
            )
            db.add(new_admin)
            db.commit()
    finally:
        db.close()


create_super_admin() 



def sync_teacher_student_rosters(db:Session):
    enrollments = db.query(models.Enrollment).all()
    for enr in enrollments:
        existing = db.query(models.TeacherStudentRoster).filter(models.TeacherStudentRoster.course_id == enr.course_id, models.TeacherStudentRoster.student_id == enr.student_id).first()
        if not existing:
            course = db.query(models.Course).filter(models.Course.id == enr.course_id).first()
            if course:
                new_roster = models.TeacherStudentRoster(
                    teacher_id = course.teacher_id,
                    course_id = course.id,
                    student_id = enr.student_id,
                    course_title = course.title
                )
                db.add(new_roster)
    db.commit()
        


@app.post("/register", response_model=schemas.UserOut)
def register_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    existing_users = db.query(models.User).filter(models.User.email == user.email).first()
    if existing_users:
        raise HTTPException(status_code=400, detail="This email is already registered!")

    new_user = models.User(
        name=user.name,
        email=user.email,
        hashed_password=hash_password(user.password),
        role="student",
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user




def archive_course_snapshot(db: Session, course: models.Course, archive_status: str = "Active"):
    teacher = db.query(models.User).filter(models.User.id == course.teacher_id).first()
    enrollments = db.query(models.Enrollment).filter(models.Enrollment.course_id == course.id).all()

    history = db.query(models.CourseBatchHistory).filter(
        models.CourseBatchHistory.course_id == course.id
    ).first()

    if not history:
        history = models.CourseBatchHistory(course_id=course.id)
        db.add(history)

    history.course_title = course.title
    history.category = getattr(course, "category", "General")
    history.teacher_id = course.teacher_id
    history.teacher_name = teacher.name if teacher else "Unassigned"
    history.teacher_email = teacher.email if teacher else "-"
    history.start_date = str(getattr(course, "start_date", "")) or None
    history.end_date = str(getattr(course, "end_date", "")) or None
    history.fee = getattr(course, "fee", 0)
    history.total_students = len(enrollments)
    history.status = archive_status
    db.commit()
    db.refresh(history)

    
    db.query(models.CourseBatchStudentRecord).filter(
        models.CourseBatchStudentRecord.batch_history_id == history.id
    ).delete()

    for enr in enrollments:
        stu = db.query(models.User).filter(models.User.id == enr.student_id).first()
        fee_rec = db.query(models.Fee).filter(
            models.Fee.student_id == enr.student_id,
            models.Fee.course_id == course.id
        ).first()
        db.add(models.CourseBatchStudentRecord(
            batch_history_id=history.id,
            course_id=course.id,
            student_id=enr.student_id,
            student_name=stu.name if stu else f"Student #{enr.student_id}",
            student_email=stu.email if stu else "-",
            enrolled_date=str(getattr(enr, "enrolled_at", "")) or None,
            fee_status=fee_rec.status if fee_rec else "Unpaid"
        ))
    db.commit()





@app.post("/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid Email or Password")

    access_token = create_access_token(data={"sub": user.email, "role": user.role})
    return {"access_token": access_token, "token_type": "bearer", "role": user.role}


@app.post("/admin/teachers", response_model=schemas.UserOut)
def create_teachers(
    teacher: schemas.UserCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["admin"])),
):
    user = db.query(models.User).filter(models.User.email == teacher.email).first()
    if user:
        raise HTTPException(status_code=400, detail="Teacher with this email already registered")

    new_teacher = models.User(
        role="teacher",
        name=teacher.name,
        email=teacher.email,
        hashed_password=hash_password(teacher.password),
    )
    db.add(new_teacher)
    db.commit()
    db.refresh(new_teacher)
    return new_teacher


@app.get("/admin/users", response_model=list[schemas.UserOut])
def get_all_users(
    db: Session = Depends(get_db),
    current_users: models.User = Depends(require_role(["admin"])),
):
    return db.query(models.User).all()



@app.post("/course_types", response_model=schemas.CourseTypeOut)
def create_course_types(course_type: schemas.CourseTypeCreate, db:Session = Depends(get_db), current_user : models.User = Depends(require_role(["admin"]))):
    clean_name = course_type.name.strip()
    if not clean_name:
        raise HTTPException(
            status_code=400,
            detail= "Type cannot be empty"
        )
    existing = db.query(models.CourseType).filter(models.CourseType.name.ilike(clean_name)).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail = "Course Type already exist"
        )

    new_type = models.CourseType(
        name = clean_name,
        description = course_type.description
    )
    db.add(new_type)
    db.commit()
    db.refresh(new_type)
    return new_type



@app.get("/course_types", response_model=list[schemas.CourseTypeOut])
def get_course_types(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return db.query(models.CourseType).order_by(models.CourseType.name.asc()).all()


@app.delete("/course_types/{type_id}")
def delete_course_type(type_id:int, db :Session = Depends(get_db), current_user : models.User = Depends(require_role(["admin"]))):
    course_type = db.query(models.CourseType).filter(models.CourseType.id == type_id).first()
    if not course_type:
        raise HTTPException(
            status_code=404,
            detail= "The type of Course you search not found !!!"
        )

    in_use = db.query(models.Course).filter(models.Course.category.ilike(course_type.name)).first()
    if in_use:
        raise HTTPException(
            status_code= 400,
            detail= "Courses exist under this type so you cannot delete this type"
        )

    db.delete(course_type)
    db.commit()
    return {"message" : "Course Type Deleted Successfully"}




@app.post("/courses", response_model=schemas.CourseOut)
def create_course(
    course: schemas.CourseCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["admin"])),
):
    user = db.query(models.User).filter(
        models.User.id == course.teacher_id, models.User.role == "teacher"
    ).first()
    if not user:
        raise HTTPException(status_code=400, detail="Teacher not found")

    valid_type = db.query(models.CourseType).filter(models.CourseType.name.ilike(course.category.strip())).first()
    if not valid_type:
        raise HTTPException(
            status_code=400,
            detail= "Invalid Course Type Selected"
        )

    new_course = models.Course(
        title=course.title,
        description=course.description,
        fee=course.fee,
        days=course.days,
        time=course.time,
        teacher_id=course.teacher_id,
        category = course.category,
        start_date = course.start_date,
        end_date = course.end_date
    )
    db.add(new_course)
    db.commit()
    db.refresh(new_course)
    return new_course


@app.get("/courses", response_model=list[schemas.CourseOut])
def get_all_courses(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
    category : str | None = None,
    search : str | None = None
):
    query = db.query(models.Course)
    if category and category.lower() != "all":
        query = query.filter(models.Course.category.ilike(category))

    if search and search.strip():
        query = query.filter(models.Course.title.ilike(f"%{search.strip()}%"))
    return query.all()


@app.post("/enrollments", response_model=schemas.EnrollmentOut)
def create_enrollments(
    enroll: schemas.StudentEnroll,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    course = db.query(models.Course).filter(models.Course.id == enroll.course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    existing = db.query(models.Enrollment).filter(
        models.Enrollment.student_id == current_user.id,
        models.Enrollment.course_id == enroll.course_id,
    ).first()
    if existing:
        raise HTTPException(status_code=400, detail="Already enrolled in this course")

    new_enrollment = models.Enrollment(
        student_id=current_user.id,
        course_id=enroll.course_id,
    )
    db.add(new_enrollment)

    existing_fee = db.query(models.Fee).filter(
        models.Fee.student_id == current_user.id,
        models.Fee.course_id == enroll.course_id,
    ).first()

    if not existing_fee:
        auto_challan = models.Fee(
            student_id=current_user.id,
            course_id=enroll.course_id,
            total_amount=course.fee,
            paid_amount=0.0,
            due_date=date.today() + timedelta(days=10),
            status="Unpaid",
        )
        db.add(auto_challan)

    db.commit()
    sync_teacher_student_rosters(db)
    db.refresh(new_enrollment)
    return new_enrollment


@app.get("/my_enrollments", response_model=list[schemas.EnrollmentOut])
def get_enrollments(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    return db.query(models.Enrollment).filter(models.Enrollment.student_id == current_user.id).all()



MAX_VIDEO_SIZE_BYTES = 500 * 1024 * 1024


@app.post("/lectures", response_model=schemas.LectureOut)
def create_lectures(
    course_id: int = Form(...),
    title: str = Form(...),
    description: str | None = Form(None),
    video_url: str | None = Form(None),
    video_file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher"])),
):
    existing = db.query(models.Course).filter(
        models.Course.id == course_id,
        models.Course.teacher_id == current_user.id,
    ).first()
    if not existing:
        raise HTTPException(status_code=403, detail="Course Not found")

    if not video_url and (not video_file or not video_file.filename):
        raise HTTPException(
            status_code=400,
            detail="Please provide either a video URL or upload a video file",
        )

    saved_video_path = None
    if video_file and video_file.filename:
        if not video_file.content_type or not video_file.content_type.startswith("video/"):
            raise HTTPException(
                status_code=400,
                detail="Only Video Files are allowed",
            )
        safe_filename = video_file.filename.replace(" ", "_")
        file_path = f"uploads/lectures/course_{course_id}_{safe_filename}"

        total_bytes = 0
        try:
            with open(file_path, "wb") as buffer:
                while True:
                    chunk = video_file.file.read(1024 * 1024)  # 1 MB chunks
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > MAX_VIDEO_SIZE_BYTES:
                        buffer.close()
                        if os.path.exists(file_path):
                            os.remove(file_path)
                        raise HTTPException(
                            status_code=413,
                            detail="Video file exceeds the maximum allowed limit of 500 MB.",
                        )
                    buffer.write(chunk)
        except HTTPException:
            raise
        except Exception:
            if os.path.exists(file_path):
                os.remove(file_path)
            raise HTTPException(status_code=500, detail="Failed to upload video file")

        saved_video_path = f"/{file_path}"

    new_lectures = models.Lecture(
        course_id=course_id,
        title=title,
        video_url=video_url,
        video_file=saved_video_path,
        description=description,
    )
    db.add(new_lectures)
    db.commit()
    db.refresh(new_lectures)
    return new_lectures




@app.get("/courses/{course_id}/lectures", response_model=list[schemas.LectureOut])
def get_course_id(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student", "teacher", "admin"])),
):
    existing_course = db.query(models.Course).filter(models.Course.id == course_id).first()
    if not existing_course:
        raise HTTPException(status_code=404, detail="Course not found")

    if current_user.role == "teacher" and existing_course.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your course")

    if current_user.role == "student":
        enrolled = db.query(models.Enrollment).filter(
            models.Enrollment.student_id == current_user.id,
            models.Enrollment.course_id == course_id,
        ).first()
        if not enrolled:
            raise HTTPException(status_code=403, detail="Not enrolled in this course")

    return db.query(models.Lecture).filter(models.Lecture.course_id == course_id).all()


@app.post("/attendance", response_model=schemas.AttendanceOut)
def mark_attendance(
    att: schemas.AttendanceCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher"])),
):
    check_course = db.query(models.Course).filter(
        models.Course.id == att.course_id,
        models.Course.teacher_id == current_user.id,
    ).first()
    if not check_course:
        raise HTTPException(status_code=403, detail="Course not found or not assigned to you")

    check_enrollment = db.query(models.Enrollment).filter(
        models.Enrollment.student_id == att.student_id,
        models.Enrollment.course_id == att.course_id,
    ).first()
    if not check_enrollment:
        raise HTTPException(status_code=400, detail="Student is not enrolled in this course")

    att_date = att.date or date.today()

    existing_att = db.query(models.Attendance).filter(
        models.Attendance.student_id == att.student_id,
        models.Attendance.course_id == att.course_id,
        models.Attendance.date == att_date,
    ).first()

    if existing_att:
        existing_att.status = att.status
        db.commit()
        db.refresh(existing_att)
        return existing_att

    new_attendance = models.Attendance(
        student_id=att.student_id,
        course_id=att.course_id,
        date=att_date,
        status=att.status,
    )
    db.add(new_attendance)
    db.commit()
    db.refresh(new_attendance)
    return new_attendance


@app.get("/my_attendance", response_model=list[schemas.AttendanceOut])
def get_my_attendance(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    return db.query(models.Attendance).filter(models.Attendance.student_id == current_user.id).all()


@app.get("/courses/{course_id}/attendance", response_model=list[schemas.AttendanceOut])
def get_course_attendance(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher", "admin"])),
):
    check_course = db.query(models.Course).filter(models.Course.id == course_id).first()
    if not check_course:
        raise HTTPException(status_code=404, detail="Course not found")

    if current_user.role == "teacher" and check_course.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your Course")

    return db.query(models.Attendance).filter(models.Attendance.course_id == course_id).all()


@app.patch("/fees/{fee_id}/verify", response_model=schemas.FeeOut)
def update_fee(
    fee_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["admin"])),
):
    fee_record = db.query(models.Fee).filter(models.Fee.id == fee_id).first()
    if not fee_record:
        raise HTTPException(status_code=404, detail="Challan Record Not Found")
    if fee_record.status == "Paid":
        raise HTTPException(status_code=400, detail="Challan is already verified as Paid")

    fee_record.status = "Paid"
    fee_record.paid_amount = fee_record.total_amount
    fee_record.due_date = date.today() + timedelta(days=30)
    db.commit()
    db.refresh(fee_record)
    return fee_record


@app.get("/my_fees", response_model=list[schemas.FeeOut])
def get_fee_status(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    fees = db.query(models.Fee).filter(models.Fee.student_id == current_user.id).all()
    for fee in fees:
        if date.today() > fee.due_date and fee.status == "Paid":
            fee.status = "Unpaid"
            fee.paid_amount = 0.0
    db.commit()
    return fees


@app.get("/fees", response_model=list[schemas.FeeOut])
def get_all_fees(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["admin"])),
):
    return db.query(models.Fee).all()


@app.get("/teacher/courses", response_model=list[schemas.CourseOut])
def get_teacher_courses(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher"])),
):
    return db.query(models.Course).filter(models.Course.teacher_id == current_user.id).all()


@app.get("/courses/{course_id}/students", response_model=list[schemas.UserOut])
def get_enrolled_students(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher", "admin"])),
):
    course = db.query(models.Course).filter(models.Course.id == course_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")

    if current_user.role == "teacher" and course.teacher_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not your course")

    enrollments = db.query(models.Enrollment).filter(models.Enrollment.course_id == course_id).all()
    student_ids = [e.student_id for e in enrollments]
    return db.query(models.User).filter(models.User.id.in_(student_ids)).all()


@app.get("/me", response_model=schemas.UserOut)
def get_me(current_user: models.User = Depends(get_current_user)):
    return current_user


@app.put("/onboarding/student/step1", response_model=schemas.UserOut)
def onboarding_step1(
    data: schemas.StudentStep1,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    current_user.phone = data.phone
    current_user.city = data.city
    current_user.father_name = data.father_name
    if current_user.on_boarding < 2:
        current_user.on_boarding = 2

    db.commit()
    db.refresh(current_user)
    return current_user


@app.put("/onboarding/student/step2", response_model=schemas.UserOut)
def onboarding_step2(
    data: schemas.StudentStep2,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    if current_user.on_boarding < 2:
        raise HTTPException(
            status_code=400,
            detail="Please complete Step 1 first",
        )

    current_user.education = data.education
    if current_user.on_boarding < 3:
        current_user.on_boarding = 3

    db.commit()
    db.refresh(current_user)
    return current_user


@app.put("/onboarding/teacher/step1", response_model=schemas.UserOut)
def teacher_onboarding_step1(
    data: schemas.TeacherStep1,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher"])),
):
    current_user.phone = data.phone
    current_user.city = data.city
    current_user.bio = data.bio

    if current_user.on_boarding < 2:
        current_user.on_boarding = 2

    db.commit()
    db.refresh(current_user)
    return current_user


@app.put("/onboarding/teacher/step2", response_model=schemas.UserOut)
def teacher_onboarding_step2(
    data: schemas.TeacherStep2,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher"])),
):
    if current_user.on_boarding < 2:
        raise HTTPException(
            status_code=400,
            detail="Please complete Step1 first",
        )

    current_user.qualification = data.qualification
    current_user.experience = data.experience
    if current_user.on_boarding < 3:
        current_user.on_boarding = 3

    db.commit()
    db.refresh(current_user)
    return current_user


@app.post("/onboarding/pfp", response_model=schemas.UserOut)
def upload_profile_picture(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student", "teacher"])),
):
    if current_user.on_boarding < 3:
        raise HTTPException(
            status_code=400,
            detail="Please complete Step1 and Step2 first",
        )

    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="Only Images are allowed",
        )

    safe_filename = file.filename.replace(" ", "_")
    file_path = f"uploads/pfp/user_{current_user.id}_{safe_filename}"

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    current_user.profile_pic = f"/{file_path}"
    current_user.on_boarding = 4
    current_user.is_verified = True

    db.commit()
    db.refresh(current_user)
    return current_user


@app.post("/lectures/{lecture_id}/complete")
def track_lecture_progress(
    lecture_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    check_lecture = db.query(models.Lecture).filter(models.Lecture.id == lecture_id).first()
    if not check_lecture:
        raise HTTPException(
            status_code=404,
            detail="Lecture not found",
        )
    check_enrollments = db.query(models.Enrollment).filter(
        models.Enrollment.student_id == current_user.id,
        models.Enrollment.course_id == check_lecture.course_id,
    ).first()

    if not check_enrollments:
        raise HTTPException(
            status_code=403,
            detail="Not enrolled in this course",
        )

    existing_progress = db.query(models.LectureProgress).filter(
        models.LectureProgress.student_id == current_user.id,
        models.LectureProgress.lecture_id == lecture_id,
    ).first()
    if existing_progress:
        return {"message": "Lecture already marked as Completed"}

    new_progress = models.LectureProgress(
        student_id=current_user.id,
        lecture_id=lecture_id,
    )
    db.add(new_progress)
    db.commit()
    return {"message": "Lecture marked as Completed"}


@app.get("/courses/{course_id}/progress")
def check_overall_progress(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    check_course = db.query(models.Course).filter(models.Course.id == course_id).first()
    if not check_course:
        raise HTTPException(
            status_code=404,
            detail="Course not found",
        )

    check_enrollment = db.query(models.Enrollment).filter(
        models.Enrollment.student_id == current_user.id,
        models.Enrollment.course_id == course_id,
    ).first()
    if not check_enrollment:
        raise HTTPException(
            status_code=403,
            detail="Not enrolled in this course",
        )

    lectures = db.query(models.Lecture).filter(models.Lecture.course_id == course_id).all()
    total_lectures = len(lectures)
    lectures_ids = [lec.id for lec in lectures]

    completed_lectures = db.query(models.LectureProgress).filter(
        models.LectureProgress.student_id == current_user.id,
        models.LectureProgress.lecture_id.in_(lectures_ids),
    ).count()

    percentage = round((completed_lectures / total_lectures) * 100, 1) if total_lectures > 0 else 0.0

    return {
        "course_id": course_id,
        "total_lectures": total_lectures,
        "completed_lectures": completed_lectures,
        "progress_percentage": percentage,
    }


@app.get("/courses/{course_id}/attendance_summary")
def attendance_summary(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    check_course = db.query(models.Course).filter(models.Course.id == course_id).first()
    if not check_course:
        raise HTTPException(
            status_code=404,
            detail="Course not found",
        )
    check_enrollment = db.query(models.Enrollment).filter(
        models.Enrollment.student_id == current_user.id,
        models.Enrollment.course_id == course_id,
    ).first()
    if not check_enrollment:
        raise HTTPException(
            status_code=403,
            detail="Not enrolled in this course",
        )

    records = db.query(models.Attendance).filter(
        models.Attendance.student_id == current_user.id,
        models.Attendance.course_id == course_id,
    ).all()
    total_classes = len(records)
    present_classes = len([r for r in records if r.status == "Present"])
    absent_classes = len([r for r in records if r.status == "Absent"])
    attendance_percentage = round((present_classes / total_classes) * 100, 1) if total_classes > 0 else 0.0
    is_eligible_for_exam = attendance_percentage >= 75.0

    return {
        "course_id": course_id,
        "total_classes": total_classes,
        "present_classes": present_classes,
        "absent_classes": absent_classes,
        "attendance_percentage": attendance_percentage,
        "is_eligible_for_exam": is_eligible_for_exam,
    }


@app.post("/assignments", response_model=schemas.AssignmentOut)
def create_assignments(
    assignment: schemas.AssignmentCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher"])),
):
    check_course = db.query(models.Course).filter(
        models.Course.id == assignment.course_id,
        models.Course.teacher_id == current_user.id,
    ).first()
    if not check_course:
        raise HTTPException(
            status_code=403,
            detail="Course not found or not assigned to you",
        )
    create_new_assignment = models.Assignment(
        course_id=assignment.course_id,
        title=assignment.title,
        description=assignment.description,
        due_date=assignment.due_date,
        total_marks=assignment.total_marks,
    )
    db.add(create_new_assignment)
    db.commit()
    db.refresh(create_new_assignment)
    return create_new_assignment


@app.get("/courses/{course_id}/assignments", response_model=list[schemas.AssignmentOut])
def get_assignments(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student", "teacher", "admin"])),
):
    check_course = db.query(models.Course).filter(models.Course.id == course_id).first()
    if not check_course:
        raise HTTPException(
            status_code=404,
            detail="Course not found",
        )

    if current_user.role == "teacher" and check_course.teacher_id != current_user.id:
        raise HTTPException(
            status_code=403,
            detail="Not your course",
        )

    if current_user.role == "student":
        check_enrollment = db.query(models.Enrollment).filter(
            models.Enrollment.student_id == current_user.id,
            models.Enrollment.course_id == course_id,
        ).first()
        if not check_enrollment:
            raise HTTPException(
                status_code=403,
                detail="Not enrolled in this course",
            )

    return db.query(models.Assignment).filter(models.Assignment.course_id == course_id).all()


@app.post("/assignments/{assignment_id}/submit", response_model=schemas.SubmissionOut)
def submit_assignment(
    assignment_id: int,
    submission_text: Optional[str] = Form(None),
    submission_file: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    check_assignment = db.query(models.Assignment).filter(models.Assignment.id == assignment_id).first()
    if not check_assignment:
        raise HTTPException(
            status_code=404,
            detail="Assignment not found",
        )

    check_enrollment = db.query(models.Enrollment).filter(
        models.Enrollment.student_id == current_user.id,
        models.Enrollment.course_id == check_assignment.course_id,
    ).first()
    if not check_enrollment:
        raise HTTPException(
            status_code=403,
            detail="Not enrolled in this course",
        )

    if not submission_text and (not submission_file or not submission_file.filename):
        raise HTTPException(
            status_code=400,
            detail="Provide either submission text or a file",
        )

    existing_submission = db.query(models.AssignmentSubmission).filter(
        models.AssignmentSubmission.assignment_id == assignment_id,
        models.AssignmentSubmission.student_id == current_user.id,
    ).first()
    if existing_submission:
        raise HTTPException(
            status_code=400,
            detail="Assignment already submitted",
        )

    file_path = None
    if submission_file and submission_file.filename:
        safe_filename = submission_file.filename.replace(" ", "_")
        raw_path = f"uploads/submissions/{current_user.id}_{assignment_id}_{safe_filename}"
        with open(raw_path, "wb") as buffer:
            shutil.copyfileobj(submission_file.file, buffer)
        file_path = f"/{raw_path}"

    new_submission = models.AssignmentSubmission(
        assignment_id=assignment_id,
        student_id=current_user.id,
        submission_file=file_path,
        submission_text=submission_text,
    )

    db.add(new_submission)
    db.commit()
    db.refresh(new_submission)
    return new_submission


@app.get("/assignments/{assignment_id}/submissions", response_model=list[schemas.SubmissionOut])
def get_assignment_submissions(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher", "admin"])),
):
    assignment = db.query(models.Assignment).filter(models.Assignment.id == assignment_id).first()
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")

    if current_user.role == "teacher":
        course = db.query(models.Course).filter(
            models.Course.id == assignment.course_id,
            models.Course.teacher_id == current_user.id,
        ).first()
        if not course:
            raise HTTPException(status_code=403, detail="Not your course")

    return db.query(models.AssignmentSubmission).filter(
        models.AssignmentSubmission.assignment_id == assignment_id
    ).all()


@app.patch("/submissions/{submission_id}/grade", response_model=schemas.SubmissionOut)
def grade_submission(
    submission_id: int,
    grade_data: schemas.AssignmentGrade,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher"])),
):
    submission = db.query(models.AssignmentSubmission).filter(
        models.AssignmentSubmission.id == submission_id
    ).first()
    if not submission:
        raise HTTPException(
            status_code=404,
            detail="Submission not found",
        )

    assignment = db.query(models.Assignment).filter(
        models.Assignment.id == submission.assignment_id
    ).first()

    course = db.query(models.Course).filter(
        models.Course.id == assignment.course_id,
        models.Course.teacher_id == current_user.id,
    ).first()
    if not course:
        raise HTTPException(
            status_code=403,
            detail="Not authorized to grade this submission",
        )

    if grade_data.obtained_marks < 0 or grade_data.obtained_marks > assignment.total_marks:
        raise HTTPException(
            status_code=400,
            detail=f"Marks must be between 0 and {assignment.total_marks}",
        )

    submission.obtained_marks = grade_data.obtained_marks
    submission.remarks = grade_data.remarks

    db.commit()
    db.refresh(submission)
    return submission


@app.get("/my_submissions", response_model=list[schemas.SubmissionOut])
def get_my_submissions(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    return db.query(models.AssignmentSubmission).filter(
        models.AssignmentSubmission.student_id == current_user.id
    ).all()



@app.put("/profile/student", response_model=schemas.UserOut)
def update_student_profile(
    name: str = Form(...),
    father_name: str = Form(...),
    phone: str = Form(...),
    city: str = Form(...),
    education: str = Form(...),
    pfp: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["student"])),
):
    current_user.name = name
    current_user.father_name = father_name
    current_user.phone = phone
    current_user.city = city
    current_user.education = education

    if pfp and pfp.filename:
        if not pfp.content_type or not pfp.content_type.startswith("image/"):
            raise HTTPException(status_code=400, detail="Only image files are allowed")
        safe_filename = pfp.filename.replace(" ", "_")
        file_path = f"uploads/pfp/user_{current_user.id}_{safe_filename}"
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(pfp.file, buffer)
        current_user.profile_pic = f"/{file_path}"

    db.commit()
    db.refresh(current_user)
    return current_user


@app.put("/profile/teacher", response_model=schemas.UserOut)
def update_teacher_profile(
    name: str = Form(...),
    phone: str = Form(...),
    city: str = Form(...),
    bio: str = Form(...),
    qualification: str = Form(...),
    experience: str = Form(...),
    pfp: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["teacher"])),
):
    current_user.name = name
    current_user.phone = phone
    current_user.city = city
    current_user.bio = bio
    current_user.qualification = qualification
    current_user.experience = experience

    if pfp and pfp.filename:
        if not pfp.content_type or not pfp.content_type.startswith("image/"):
            raise HTTPException(status_code=400, detail="Only image files are allowed")
        safe_filename = pfp.filename.replace(" ", "_")
        file_path = f"uploads/pfp/user_{current_user.id}_{safe_filename}"
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(pfp.file, buffer)
        current_user.profile_pic = f"/{file_path}"

    db.commit()
    db.refresh(current_user)
    return current_user



@app.delete("/courses/{course_id}")
def delete_course(
    course_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["admin"]))
):
    course = db.query(models.Course).filter(models.Course.id == course_id).first()
    if not course:
        raise HTTPException(
            status_code=404,
            detail="Course not found"
        )

    
    archive_course_snapshot(db, course, "Archived")

    
    lecture_ids = [
        lec.id for lec in db.query(models.Lecture.id).filter(models.Lecture.course_id == course_id).all()
    ]
    if lecture_ids:
        db.query(models.LectureProgress).filter(
            models.LectureProgress.lecture_id.in_(lecture_ids)
        ).delete(synchronize_session=False)

    
    assignments_ids = [
        a.id for a in db.query(models.Assignment.id).filter(models.Assignment.course_id == course_id).all()
    ]
    if assignments_ids:
        db.query(models.AssignmentSubmission).filter(
            models.AssignmentSubmission.assignment_id.in_(assignments_ids)
        ).delete(synchronize_session=False)

    
    db.query(models.TeacherStudentRoster).filter(models.TeacherStudentRoster.course_id == course_id).delete(synchronize_session=False)
    db.query(models.Attendance).filter(models.Attendance.course_id == course_id).delete(synchronize_session=False)
    db.query(models.Assignment).filter(models.Assignment.course_id == course_id).delete(synchronize_session=False)
    db.query(models.Lecture).filter(models.Lecture.course_id == course_id).delete(synchronize_session=False)
    db.query(models.Fee).filter(models.Fee.course_id == course_id).delete(synchronize_session=False)
    db.query(models.Enrollment).filter(models.Enrollment.course_id == course_id).delete(synchronize_session=False)


    db.delete(course)
    db.commit()
    return {"message": "Course archived and deleted successfully"}




@app.get("/teacher/students/overview", response_model=list[schemas.RosterStudentItem])
def get_teacher_students_overview(db:Session = Depends(get_db), current_user : models.User = Depends(require_role(["teacher"]))):
    sync_teacher_student_rosters(db)
    rows = db.query(models.TeacherStudentRoster).filter(models.TeacherStudentRoster.teacher_id == current_user.id).all()
    result = []
    for r in rows :
        student = db.query(models.User).filter(models.User.id == r.student_id).first()
        if student:
            result.append(schemas.RosterStudentItem(
                student_id = student.id,
                student_name = student.name,
                student_email = student.email,
                course_id = r.course_id,
                course_title = r.course_title,
                enrolled_at= r.enrolled_at
            ))
    return result



@app.get("/admin/students/overview", response_model=list[schemas.StudentOverviewOut])
def get_admin_students_overview(db: Session = Depends(get_db), current_user: models.User = Depends(require_role(["admin"]))):
    sync_teacher_student_rosters(db)

    students = db.query(models.User).filter(models.User.role == "student").all()

    result = []
    for s in students:
        rows = db.query(models.TeacherStudentRoster).filter(models.TeacherStudentRoster.student_id == s.id).all()
        courses_list = [r.course_title for r in rows]
        result.append(schemas.StudentOverviewOut(
            student_id=s.id,
            student_name=s.name,
            student_email=s.email, 
            is_verified=s.is_verified, 
            total_courses=len(courses_list), 
            enrolled_courses=courses_list))

    return result




@app.get("/admin/teachers/overview", response_model=list[schemas.TeacherOverviewOut])
def get_admin_teachers_overview(db: Session = Depends(get_db), current_user: models.User = Depends(require_role(["admin"]))):
    sync_teacher_student_rosters(db)

    teachers = db.query(models.User).filter(models.User.role == "teacher").all()
    students_map = {
        s.id: s for s in db.query(models.User).filter(models.User.role == "student").all()
    }

    result = []
    for t in teachers:
        courses = db.query(models.Course).filter(models.Course.teacher_id == t.id).all()
        course_map = {c.id: c.title for c in courses}
        course_titles = [c.title for c in courses]

        roster_rows = db.query(models.TeacherStudentRoster).filter(models.TeacherStudentRoster.teacher_id == t.id).all()
        unique_students = len({r.student_id for r in roster_rows})

        formatted_roster = []
        for r in roster_rows:
            stu = students_map.get(r.student_id)
            formatted_roster.append({
                "student_id": r.student_id,
                "student_name": stu.name if stu else f"Student #{r.student_id}",
                "student_email": stu.email if stu else "-",
                "course_id": r.course_id,
                "course_title": course_map.get(r.course_id, f"Course #{r.course_id}"),
                "enrollment_status": getattr(r, "enrollment_status", "Active"),
                "enrolled_at": getattr(r, "enrolled_at", None),
            })

        result.append(schemas.TeacherOverviewOut(
            teacher_id=t.id,
            teacher_name=t.name,
            teacher_email=t.email,
            is_verified=t.is_verified,
            total_courses=len(courses),
            total_students=unique_students,
            assigned_courses=course_titles,
            courses=courses,
            roster=formatted_roster
        ))

    return result



@app.get("/admin/courses/history", response_model=list[schemas.CourseBatchHistoryOut])
def get_course_batch_history(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(require_role(["admin"]))
):
    histories = db.query(models.CourseBatchHistory).order_by(models.CourseBatchHistory.id.desc()).all()
    results = []
    for h in histories:
        student_records = db.query(models.CourseBatchStudentRecord).filter(
            models.CourseBatchStudentRecord.batch_history_id == h.id
        ).all()
        results.append({
            "id": h.id,
            "course_id": h.course_id,
            "course_title": h.course_title,
            "category": h.category,
            "teacher_id": h.teacher_id,
            "teacher_name": h.teacher_name,
            "teacher_email": h.teacher_email,
            "start_date": h.start_date,
            "end_date": h.end_date,
            "fee": h.fee or 0.0,
            "total_students": h.total_students or 0,
            "status": h.status or "Active",
            "students": student_records
        })
    return results