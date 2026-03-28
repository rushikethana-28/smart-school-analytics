from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date
import os

app = Flask(__name__)
app.secret_key = 'school_analytics_secret_key_2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///school.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ─────────────────────────────────────────
# DATABASE MODELS
# ─────────────────────────────────────────

class User(db.Model):
    id       = db.Column(db.Integer, primary_key=True)
    name     = db.Column(db.String(100), nullable=False)
    email    = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False)
    role     = db.Column(db.String(20), nullable=False)  # admin, teacher, student
    created  = db.Column(db.DateTime, default=datetime.utcnow)

class Student(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    roll_no    = db.Column(db.String(20), unique=True, nullable=False)
    class_name = db.Column(db.String(20), nullable=False)
    section    = db.Column(db.String(5), nullable=False)
    phone      = db.Column(db.String(15))
    address    = db.Column(db.String(200))
    user       = db.relationship('User', backref='student')

class Teacher(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    user_id    = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    subject    = db.Column(db.String(50), nullable=False)
    phone      = db.Column(db.String(15))
    user       = db.relationship('User', backref='teacher')

class Attendance(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    date       = db.Column(db.Date, nullable=False)
    status     = db.Column(db.String(10), nullable=False)  # present, absent
    student    = db.relationship('Student', backref='attendances')

class Mark(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    subject    = db.Column(db.String(50), nullable=False)
    exam_type  = db.Column(db.String(30), nullable=False)  # midterm, final, unit_test
    marks      = db.Column(db.Float, nullable=False)
    max_marks  = db.Column(db.Float, nullable=False)
    date       = db.Column(db.Date, default=date.today)
    student    = db.relationship('Student', backref='marks')

class Announcement(db.Model):
    id      = db.Column(db.Integer, primary_key=True)
    title   = db.Column(db.String(100), nullable=False)
    content = db.Column(db.Text, nullable=False)
    date    = db.Column(db.DateTime, default=datetime.utcnow)
    role    = db.Column(db.String(20), default='all')  # all, student, teacher

# ─────────────────────────────────────────
# HELPER FUNCTIONS
# ─────────────────────────────────────────

def login_required(role=None):
    def decorator(f):
        from functools import wraps
        @wraps(f)
        def wrapped(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            if role and session.get('role') != role:
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return wrapped
    return decorator

def get_attendance_percentage(student_id):
    total   = Attendance.query.filter_by(student_id=student_id).count()
    present = Attendance.query.filter_by(student_id=student_id, status='present').count()
    return round((present / total * 100), 1) if total > 0 else 0

def get_average_marks(student_id):
    marks = Mark.query.filter_by(student_id=student_id).all()
    if not marks:
        return 0
    total = sum((m.marks / m.max_marks * 100) for m in marks)
    return round(total / len(marks), 1)

def predict_dropout_risk(student_id):
    attendance_pct = get_attendance_percentage(student_id)
    avg_marks      = get_average_marks(student_id)
    risk_score     = 0
    if attendance_pct < 60:
        risk_score += 50
    elif attendance_pct < 75:
        risk_score += 30
    elif attendance_pct < 85:
        risk_score += 10
    if avg_marks < 35:
        risk_score += 50
    elif avg_marks < 50:
        risk_score += 30
    elif avg_marks < 60:
        risk_score += 10
    if risk_score >= 60:
        return 'High Risk', 'danger'
    elif risk_score >= 30:
        return 'Medium Risk', 'warning'
    else:
        return 'Low Risk', 'success'

# ─────────────────────────────────────────
# ROUTES — AUTH
# ─────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email    = request.form['email']
        password = request.form['password']
        user     = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            session['user_id'] = user.id
            session['name']    = user.name
            session['role']    = user.role
            return redirect(url_for('dashboard'))
        return render_template('login.html', error='Invalid email or password')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    role = session.get('role')
    if role == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif role == 'teacher':
        return redirect(url_for('teacher_dashboard'))
    elif role == 'student':
        return redirect(url_for('student_dashboard'))
    return redirect(url_for('login'))

# ─────────────────────────────────────────
# ROUTES — ADMIN
# ─────────────────────────────────────────

@app.route('/admin/dashboard')
def admin_dashboard():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    total_students    = Student.query.count()
    total_teachers    = Teacher.query.count()
    total_subjects    = db.session.query(Mark.subject).distinct().count()
    announcements     = Announcement.query.order_by(Announcement.date.desc()).limit(5).all()
    students          = Student.query.all()
    at_risk           = sum(1 for s in students if predict_dropout_risk(s.id)[1] == 'danger')
    return render_template('admin/dashboard.html',
        total_students=total_students,
        total_teachers=total_teachers,
        total_subjects=total_subjects,
        at_risk=at_risk,
        announcements=announcements
    )

@app.route('/admin/students')
def admin_students():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    students = Student.query.all()
    student_data = []
    for s in students:
        risk, risk_class = predict_dropout_risk(s.id)
        student_data.append({
            'student': s,
            'attendance': get_attendance_percentage(s.id),
            'avg_marks': get_average_marks(s.id),
            'risk': risk,
            'risk_class': risk_class
        })
    return render_template('admin/students.html', student_data=student_data)

@app.route('/admin/add_student', methods=['GET', 'POST'])
def add_student():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    if request.method == 'POST':
        name       = request.form['name']
        email      = request.form['email']
        password   = generate_password_hash(request.form['password'])
        roll_no    = request.form['roll_no']
        class_name = request.form['class_name']
        section    = request.form['section']
        phone      = request.form.get('phone', '')
        user       = User(name=name, email=email, password=password, role='student')
        db.session.add(user)
        db.session.flush()
        student = Student(user_id=user.id, roll_no=roll_no,
                          class_name=class_name, section=section, phone=phone)
        db.session.add(student)
        db.session.commit()
        return redirect(url_for('admin_students'))
    return render_template('admin/add_student.html')

@app.route('/admin/add_teacher', methods=['GET', 'POST'])
def add_teacher():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    if request.method == 'POST':
        name     = request.form['name']
        email    = request.form['email']
        password = generate_password_hash(request.form['password'])
        subject  = request.form['subject']
        phone    = request.form.get('phone', '')
        user     = User(name=name, email=email, password=password, role='teacher')
        db.session.add(user)
        db.session.flush()
        teacher  = Teacher(user_id=user.id, subject=subject, phone=phone)
        db.session.add(teacher)
        db.session.commit()
        return redirect(url_for('admin_dashboard'))
    return render_template('admin/add_teacher.html')

@app.route('/admin/reports')
def admin_reports():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    students     = Student.query.all()
    report_data  = []
    for s in students:
        risk, risk_class = predict_dropout_risk(s.id)
        report_data.append({
            'name':       s.user.name,
            'roll_no':    s.roll_no,
            'class_name': s.class_name,
            'section':    s.section,
            'attendance': get_attendance_percentage(s.id),
            'avg_marks':  get_average_marks(s.id),
            'risk':       risk,
            'risk_class': risk_class
        })
    return render_template('admin/reports.html', report_data=report_data)

@app.route('/admin/announcement', methods=['GET', 'POST'])
def add_announcement():
    if session.get('role') != 'admin':
        return redirect(url_for('login'))
    if request.method == 'POST':
        a = Announcement(
            title=request.form['title'],
            content=request.form['content'],
            role=request.form.get('role', 'all')
        )
        db.session.add(a)
        db.session.commit()
        return redirect(url_for('admin_dashboard'))
    return render_template('admin/announcement.html')

# ─────────────────────────────────────────
# ROUTES — TEACHER
# ─────────────────────────────────────────

@app.route('/teacher/dashboard')
def teacher_dashboard():
    if session.get('role') != 'teacher':
        return redirect(url_for('login'))
    teacher       = Teacher.query.filter_by(user_id=session['user_id']).first()
    students      = Student.query.all()
    announcements = Announcement.query.order_by(Announcement.date.desc()).limit(5).all()
    return render_template('teacher/dashboard.html',
        teacher=teacher, students=students, announcements=announcements)

@app.route('/teacher/attendance', methods=['GET', 'POST'])
def mark_attendance():
    if session.get('role') != 'teacher':
        return redirect(url_for('login'))
    students = Student.query.all()
    if request.method == 'POST':
        date_str    = request.form['date']
        attend_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        for student in students:
            status = request.form.get(f'status_{student.id}', 'absent')
            existing = Attendance.query.filter_by(
                student_id=student.id, date=attend_date).first()
            if existing:
                existing.status = status
            else:
                a = Attendance(student_id=student.id,
                               date=attend_date, status=status)
                db.session.add(a)
        db.session.commit()
        return redirect(url_for('teacher_dashboard'))
    return render_template('teacher/attendance.html',
        students=students, today=date.today())

@app.route('/teacher/marks', methods=['GET', 'POST'])
def enter_marks():
    if session.get('role') != 'teacher':
        return redirect(url_for('login'))
    teacher  = Teacher.query.filter_by(user_id=session['user_id']).first()
    students = Student.query.all()
    if request.method == 'POST':
        student_id = request.form['student_id']
        subject    = request.form['subject']
        exam_type  = request.form['exam_type']
        marks      = float(request.form['marks'])
        max_marks  = float(request.form['max_marks'])
        m = Mark(student_id=student_id, subject=subject,
                 exam_type=exam_type, marks=marks, max_marks=max_marks)
        db.session.add(m)
        db.session.commit()
        return redirect(url_for('teacher_dashboard'))
    return render_template('teacher/marks.html',
        students=students, teacher=teacher)

# ─────────────────────────────────────────
# ROUTES — STUDENT
# ─────────────────────────────────────────

@app.route('/student/dashboard')
def student_dashboard():
    if session.get('role') != 'student':
        return redirect(url_for('login'))
    student       = Student.query.filter_by(user_id=session['user_id']).first()
    attendance    = get_attendance_percentage(student.id)
    avg_marks     = get_average_marks(student.id)
    risk, risk_class = predict_dropout_risk(student.id)
    marks         = Mark.query.filter_by(student_id=student.id).all()
    announcements = Announcement.query.order_by(Announcement.date.desc()).limit(5).all()
    subjects      = list(set(m.subject for m in marks))
    subject_avgs  = []
    for sub in subjects:
        sub_marks = [m for m in marks if m.subject == sub]
        avg = sum(m.marks/m.max_marks*100 for m in sub_marks) / len(sub_marks)
        subject_avgs.append({'subject': sub, 'avg': round(avg, 1)})
    return render_template('student/dashboard.html',
        student=student,
        attendance=attendance,
        avg_marks=avg_marks,
        risk=risk,
        risk_class=risk_class,
        marks=marks,
        subject_avgs=subject_avgs,
        announcements=announcements
    )

# ─────────────────────────────────────────
# API — CHART DATA
# ─────────────────────────────────────────

@app.route('/api/attendance_data')
def attendance_data():
    students = Student.query.all()
    labels, data = [], []
    for s in students:
        labels.append(s.user.name)
        data.append(get_attendance_percentage(s.id))
    return jsonify({'labels': labels, 'data': data})

@app.route('/api/performance_data')
def performance_data():
    students = Student.query.all()
    labels, data = [], []
    for s in students:
        labels.append(s.user.name)
        data.append(get_average_marks(s.id))
    return jsonify({'labels': labels, 'data': data})

@app.route('/api/risk_data')
def risk_data():
    students  = Student.query.all()
    high = medium = low = 0
    for s in students:
        _, risk_class = predict_dropout_risk(s.id)
        if risk_class == 'danger':
            high += 1
        elif risk_class == 'warning':
            medium += 1
        else:
            low += 1
    return jsonify({'high': high, 'medium': medium, 'low': low})

# ─────────────────────────────────────────
# INIT DATABASE WITH SAMPLE DATA
# ─────────────────────────────────────────

def init_db():
    db.create_all()
    if User.query.count() == 0:
        # Admin
        admin = User(name='Admin', email='admin@school.com',
                     password=generate_password_hash('admin123'), role='admin')
        db.session.add(admin)

        # Teacher
        t_user = User(name='Mr. Ramesh Kumar', email='teacher@school.com',
                      password=generate_password_hash('teacher123'), role='teacher')
        db.session.add(t_user)
        db.session.flush()
        teacher = Teacher(user_id=t_user.id, subject='Mathematics', phone='9876543210')
        db.session.add(teacher)

        # Students
        students_data = [
            ('Arjun Sharma',   'arjun@school.com',   'S001', '10', 'A', '9111111111'),
            ('Priya Reddy',    'priya@school.com',    'S002', '10', 'A', '9222222222'),
            ('Rahul Singh',    'rahul@school.com',    'S003', '10', 'B', '9333333333'),
            ('Sneha Patel',    'sneha@school.com',    'S004', '10', 'B', '9444444444'),
            ('Kiran Rao',      'kiran@school.com',    'S005', '10', 'A', '9555555555'),
        ]
        student_objects = []
        for name, email, roll, cls, sec, phone in students_data:
            u = User(name=name, email=email,
                     password=generate_password_hash('student123'), role='student')
            db.session.add(u)
            db.session.flush()
            s = Student(user_id=u.id, roll_no=roll,
                        class_name=cls, section=sec, phone=phone)
            db.session.add(s)
            db.session.flush()
            student_objects.append(s)

        db.session.commit()

        # Sample attendance
        import random
        from datetime import timedelta
        today = date.today()
        for s in student_objects:
            for i in range(30):
                d = today - timedelta(days=i)
                status = 'present' if random.random() > 0.2 else 'absent'
                a = Attendance(student_id=s.id, date=d, status=status)
                db.session.add(a)

        # Sample marks
        subjects  = ['Mathematics', 'Science', 'English', 'Telugu', 'Social']
        exam_types = ['Unit Test', 'Midterm', 'Final']
        for s in student_objects:
            for sub in subjects:
                for exam in exam_types:
                    m = Mark(student_id=s.id, subject=sub,
                             exam_type=exam,
                             marks=random.uniform(30, 95),
                             max_marks=100)
                    db.session.add(m)

        # Sample announcement
        ann = Announcement(
            title='Welcome to Smart School Analytics!',
            content='This platform helps track student performance and attendance.',
            role='all'
        )
        db.session.add(ann)
        db.session.commit()
        print("✅ Database initialized with sample data!")

if __name__ == '__main__':
    with app.app_context():
        init_db()
    app.run(debug=True, host='0.0.0.0')