from pydantic import BaseModel, EmailStr, model_validator
from datetime import date as dt_date
from typing import Optional


class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str
    phone: Optional[str] = None
    city:Optional[str] = None
    profile_pic : Optional[str] = None
    father_name : Optional[str] = None
    education : Optional[str] = None
    qualification : Optional[str] = None
    experience : Optional[str] = None
    bio : Optional[str] = None
    on_boarding : int
    is_verified : bool
    class Config:
        from_attributes = True


class StudentStep1(BaseModel):
    phone : str
    city : str
    father_name : str

class StudentStep2(BaseModel):
    education : str

class TeacherStep1(BaseModel):
    phone: str
    city: str
    bio: str

class TeacherStep2(BaseModel):
    qualification : str
    experience : str



class CourseTypeCreate(BaseModel):
    name: str
    description : Optional[str] = None


class CourseTypeOut(BaseModel):
    id: int
    name: str
    description : Optional[str] = None
    created_at : dt_date
    class Config:
        from_attributes = True


class CourseCreate(BaseModel):
    title: str
    description: str
    fee: float
    teacher_id: int
    days: str
    time: str
    category : str
    start_date : dt_date
    end_date: dt_date
    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date <= self.start_date:
            raise ValueError("End date must be after start date")
        return self
    
    


class CourseOut(BaseModel):
    id: int
    title: str
    description: str
    fee: float
    teacher_id: int
    days: str
    time: str
    category : str
    start_date : dt_date
    end_date: dt_date
    class Config:
        from_attributes = True


class EnrollmentCreate(BaseModel):
    student_id: int
    course_id: int


class EnrollmentOut(BaseModel):
    id: int
    student_id: int
    course_id: int
    enrolled_at: dt_date
    status: str
    class Config:
        from_attributes = True


class StudentEnroll(BaseModel):
    course_id: int


class LectureCreate(BaseModel):
    course_id: int
    title: str
    description: Optional[str] = None
    video_url: str


class LectureOut(BaseModel):
    id: int
    course_id: int
    title: str
    description: Optional[str] = None
    video_url: Optional[str] = None
    video_file: Optional[str] = None
    uploaded_at: dt_date
    class Config:
        from_attributes = True


class AttendanceCreate(BaseModel):
    student_id: int
    course_id: int
    date: Optional[dt_date] = None
    status: str


class AttendanceOut(BaseModel):
    id: int
    student_id: int
    course_id: int
    date: dt_date
    status: str
    class Config:
        from_attributes = True


class FeeCreate(BaseModel):
    student_id: int
    course_id: int
    total_amount: float
    paid_amount: float = 0.0
    due_date: dt_date


class FeeOut(BaseModel):
    id: int
    student_id: int
    course_id: int
    total_amount: float
    paid_amount: float
    due_date: dt_date
    status: str
    class Config:
        from_attributes = True


class CourseProgressOut(BaseModel):
    course_id : int 
    total_lectures : int
    completed_lectures : int
    progress_percentage : float
    completed_lecture_ids : list[int]


class AttendanceSummaryOut(BaseModel):
    course_id : int
    total_classes : int
    present_classes: int
    percentage : float
    is_eligible_for_exam : bool


class AssignmentCreate(BaseModel):
    course_id: int
    title: str
    description : str
    due_date : dt_date
    total_marks : float = 100.0


class AssignmentOut(BaseModel):
    id: int
    course_id: int
    title: str
    description: str
    due_date : dt_date
    total_marks : float
    created_at : dt_date
    class Config:
        from_attributes = True


class AssignmentGrade(BaseModel):
    obtained_marks : float
    remarks: Optional[str] = None


class SubmissionOut(BaseModel):
    id:int
    assignment_id : int
    student_id : int
    submission_file : Optional[str] = None
    submission_text : Optional[str] = None
    submitted_at : dt_date
    obtained_marks : Optional[float] = None
    remarks : Optional[str] = None
    class Config:
        from_attributes = True



class RosterStudentItem(BaseModel):
    student_id : int
    student_name : str
    student_email : str
    course_id : int
    course_title : str
    enrolled_at : dt_date
    class Config:
        from_attributes = True



class TeacherOverviewOut(BaseModel):
    teacher_id : int
    teacher_name : str
    teacher_email: str
    total_courses : int
    total_students : int
    courses : list[CourseOut]
    roster : list[RosterStudentItem]



class StudentOverviewOut(BaseModel):
    student_id : int
    student_name : str
    student_email : str
    is_verified : bool
    total_courses : int
    enrolled_courses : list[str]




class CourseBatchStudentOut(BaseModel):
    id: int
    student_id: Optional[int] = None
    student_name: str
    student_email: Optional[str] = None
    enrolled_date: Optional[str] = None
    fee_status: str

    class Config:
        from_attributes = True


class CourseBatchHistoryOut(BaseModel):
    id: int
    course_id: Optional[int] = None
    course_title: str
    category: Optional[str] = None
    teacher_id: Optional[int] = None
    teacher_name: str
    teacher_email: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    fee: float
    total_students: int
    status: str
    students: list[CourseBatchStudentOut] = []

    class Config:
        from_attributes = True