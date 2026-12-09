from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, Float, Date, DateTime
from datetime import date, datetime, timezone
from database import Base
from sqlalchemy.orm import relationship

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String,nullable=False)
    role = Column(String, nullable=False)
    phone = Column(String, nullable=True)
    city = Column(String, nullable=True)
    profile_pic = Column(String, nullable= True)
    father_name = Column(String, nullable=True)
    education = Column(String, nullable=True)
    qualification = Column(String, nullable=True)
    experience = Column(String, nullable=True)
    bio = Column(String, nullable=True)
    on_boarding = Column(Integer, default=1, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)


class Course(Base):
    __tablename__ = "courses"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    description = Column(String, nullable=False)
    fee = Column(Float, nullable=False)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    days = Column(String, nullable=False)
    time = Column(String,nullable=False)
    category = Column(String, nullable=False, default="General")
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)



class Enrollment(Base):
    __tablename__ = "enrollments"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer,ForeignKey("users.id"), nullable= False )
    course_id = Column (Integer, ForeignKey("courses.id"), nullable=False)
    enrolled_at = Column(Date, default=date.today)
    status = Column(String, default="active")

class Lecture(Base):
    __tablename__ = "lectures"
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(String , nullable= True)
    video_url = Column(String, nullable=True)
    uploaded_at = Column(Date, default=date.today )
    video_file = Column(String, nullable=True)


class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    date = Column(Date, default=date.today, nullable=False)
    status = Column(String, nullable=False)


class Fee(Base):
    __tablename__ = "fees"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    total_amount = Column(Float, nullable=False)
    paid_amount = Column(Float,default=0.0,nullable=False)
    due_date = Column(Date, nullable= False)
    status = Column(String, default="Unpaid")


class LectureProgress(Base):
    __tablename__ = "lecture_progress"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    lecture_id = Column(Integer,ForeignKey("lectures.id"), nullable= False)
    completed_at = Column(Date, default=date.today)


class Assignment(Base):
    __tablename__ = "assignments"
    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    title = Column(String, nullable=False)
    description = Column(String, nullable=False)
    due_date = Column(Date, nullable=False)
    total_marks = Column(Float, default=100.0, nullable=False)
    created_at = Column(Date, default=date.today)


class AssignmentSubmission(Base):
    __tablename__ = "assignment_submissions"
    id = Column(Integer,primary_key=True, index=True)
    assignment_id = Column(Integer, ForeignKey("assignments.id"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    submission_file = Column(String, nullable=True)
    submission_text = Column(String, nullable=True)
    submitted_at = Column(Date, default=date.today)
    obtained_marks = Column(Float, nullable=True)
    remarks = Column(String, nullable=True)




class CourseType(Base):
    __tablename__ = "course_types"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)
    description = Column(String, nullable=True)
    created_at = Column(Date, default=date.today)



class TeacherStudentRoster(Base):
    __tablename__ = "teacher_student_roasters"
    id = Column(Integer, primary_key=True, index=True)
    teacher_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable= False)
    student_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    course_title = Column(String, nullable=False)
    enrolled_at = Column(Date, default=date.today)




class CourseBatchHistory(Base):
    __tablename__ = "course_batch_history"

    id = Column(Integer, primary_key=True, index=True)
    course_id = Column(Integer, nullable=True, index=True)  
    course_title = Column(String, nullable=False, index=True)
    category = Column(String, nullable=True)
    teacher_id = Column(Integer, nullable=True)
    teacher_name = Column(String, nullable=False)
    teacher_email = Column(String, nullable=True)
    start_date = Column(String, nullable=True)   
    end_date = Column(String, nullable=True)     
    fee = Column(Float, default=0.0)
    total_students = Column(Integer, default=0)
    status = Column(String, default="Active")    
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class CourseBatchStudentRecord(Base):
    __tablename__ = "course_batch_student_records"

    id = Column(Integer, primary_key=True, index=True)
    batch_history_id = Column(Integer, ForeignKey("course_batch_history.id", ondelete="CASCADE"))
    course_id = Column(Integer, nullable=True)
    student_id = Column(Integer, nullable=True)
    student_name = Column(String, nullable=False)
    student_email = Column(String, nullable=True)
    enrolled_date = Column(String, nullable=True)
    fee_status = Column(String, default="Unpaid")