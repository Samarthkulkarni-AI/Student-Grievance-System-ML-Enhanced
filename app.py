from flask import Flask, request, render_template, redirect, url_for, session
from flask_sqlalchemy import SQLAlchemy 
from flask import send_from_directory # New import needed
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text, JSON, desc, func
from sqlalchemy.orm import relationship, joinedload 
from werkzeug.utils import secure_filename 
from celery import Celery 
import datetime
from flask import jsonify
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from gemini_service import get_chatbot_response
from flask_bcrypt import Bcrypt 
import os 
import uuid 
import pytz 
import re 

# Import configuration details
from config import DATABASE_URL, REDIS_BROKER_URL, FLASK_SECRET_KEY, UPLOAD_FOLDER
from ds_logic import COMPLAINT_TRIE, DUPLICATE_DETECTOR 

# --- FILE UTILITY FUNCTIONS ---
def allowed_file(filename):
    """Checks if the file extension is allowed (from config)."""
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ['jpg', 'jpeg', 'png', 'pdf'] 

def handle_upload(file):
    """Saves the file to the local 'uploads' folder and returns the unique filename."""
    if file and allowed_file(file.filename):
        original_filename = secure_filename(file.filename)
        ext = original_filename.rsplit('.', 1)[1].lower()
        unique_filename = str(uuid.uuid4()) + '.' + ext
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], unique_filename)
        
        file.save(file_path)
        return unique_filename 
    return None

# --- Application Setup ---
app = Flask(__name__)
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    """Route to serve files directly from the uploads folder."""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)
# ----------------------------------------------------
app.config['SQLALCHEMY_DATABASE_URI'] = DATABASE_URL 
app.config['UPLOAD_FOLDER'] = 'uploads' # Set upload folder
app.config['ALLOWED_EXTENSIONS'] = {'jpg', 'jpeg', 'png', 'pdf'} # Set allowed types

if not FLASK_SECRET_KEY:
    raise ValueError("FLASK_SECRET_KEY environment variable not set. Check your .env file.")
app.config['SECRET_KEY'] = FLASK_SECRET_KEY

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login' 

# --- CELERY CONFIGURATION (The Queue Logic Setup) ---
celery_app = Celery(app.import_name, broker=REDIS_BROKER_URL, backend=REDIS_BROKER_URL)

celery_app.conf.update(
    app.config,
    imports=('tasks',),
)

class ContextTask(celery_app.Task):
    """Ensures every task runs within the Flask application context."""
    def __call__(self, *args, **kwargs):
        with app.app_context():
            return self.run(*args, **kwargs)

celery_app.Task = ContextTask
# ---------------------------------------------------

# --- USER LOADER (Hash Map lookup for session) ---
@login_manager.user_loader
def load_user(user_id):
    return db.session.get(Student, int(user_id))

# --- MODEL DEFINITIONS (Classes are assumed to be correct) ---
class Category(db.Model):
    __tablename__ = 'categories'
    category_id = Column(Integer, primary_key=True)
    name = Column(String(50), nullable=False)
    parent_category_id = Column(Integer, ForeignKey('categories.category_id'), nullable=True) 

class Student(db.Model, UserMixin): 
    __tablename__ = 'students'
    student_id = Column(Integer, primary_key=True) 
    name = Column(String(100), nullable=False)
    email = Column(String(120), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    is_admin = Column(db.Boolean, default=False) 
    
    def get_id(self):
        return str(self.student_id)

    complaints = relationship('Complaint', back_populates='student', foreign_keys='Complaint.student_id')

class Complaint(db.Model):
    __tablename__ = 'complaints'
    complaint_id = Column(Integer, primary_key=True)
    student_id = Column(Integer, ForeignKey('students.student_id'), nullable=False, index=True) 
    title = Column(String(100), nullable=False)
    description = Column(Text, nullable=False)
    submission_date = Column(DateTime, default=datetime.datetime.utcnow)
    category_id = Column(Integer, ForeignKey('categories.category_id'))
    priority_score = Column(Integer, index=True) 
    status = Column(String(20), default='Pending') 
    fingerprint_hash = Column(String(64), index=True) 
    original_complaint_id = Column(Integer, ForeignKey('complaints.complaint_id'), nullable=True)
    attachment_path = Column(String(255))
    linked_complaint_ids = Column(JSON) 
    student = relationship('Student', back_populates='complaints', foreign_keys=[student_id])
    original_complaint = relationship('Complaint', remote_side=[complaint_id], foreign_keys=[original_complaint_id]) 

class Comment(db.Model):
    __tablename__ = 'comments'
    comment_id = Column(Integer, primary_key=True)
    complaint_id = Column(Integer, ForeignKey('complaints.complaint_id'), nullable=False)
    user_id = Column(Integer, nullable=False) 
    content = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    parent_comment_id = Column(Integer, ForeignKey('comments.comment_id'), nullable=True) 

# =======================================================================
# --- UTILITY CONTEXT PROCESSORS (Date/Time Fix) ---
# =======================================================================

def format_ist(utc_datetime):
    """Utility function to convert UTC time (from DB) to IST."""
    if not utc_datetime: return 'N/A'
    utc_time = utc_datetime.replace(tzinfo=pytz.utc)
    local_time = utc_time.astimezone(pytz.timezone('Asia/Kolkata'))
    return local_time.strftime('%Y-%m-%d %I:%M:%S %p')

def get_pending_count():
    """Counts all complaints that are Pending or In Progress."""
    return db.session.scalar(
        db.select(func.count(Complaint.complaint_id))
        .filter(Complaint.status.in_(['Pending', 'In Progress']))
    )

@app.context_processor
def utility_processor():
    """Makes format_ist and get_pending_count available directly in all templates."""
    with app.app_context():
        pending_count_value = get_pending_count()
        
    return dict(
        format_ist=format_ist, 
        get_pending_count=lambda: pending_count_value 
    )

# =======================================================================
# --- AUTHENTICATION ROUTES (Simplified for brevity) ---
# ... (Register, Login, Logout remain the same) ...
# =======================================================================

COLLEGE_EMAIL_DOMAIN = "@vit.edu"

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email').lower()
        password = request.form.get('password')
        name = request.form.get('name')
        
        if not email.endswith(COLLEGE_EMAIL_DOMAIN):
            return render_template('register.html', error=f"Registration failed. Email must use the {COLLEGE_EMAIL_DOMAIN} domain.")
        
        local_part = email.removesuffix(COLLEGE_EMAIL_DOMAIN)
        import re
        is_student_format = bool(re.search(r'\d', local_part)) or len(local_part.split('.')) > 2
        is_admin_user = not is_student_format
        
        with app.app_context():
            if db.session.scalar(db.select(Student).filter_by(email=email)):
                return render_template('register.html', error="Email already registered.")
            
            hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
            
            new_student = Student(email=email, name=name, password_hash=hashed_password, is_admin=is_admin_user)
            db.session.add(new_student)
            db.session.commit()
            
            login_user(new_student)
            return redirect(url_for('dashboard'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
        
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        with app.app_context():
            student = db.session.scalar(db.select(Student).filter_by(email=email))

            if student and bcrypt.check_password_hash(student.password_hash, password):
                login_user(student)
                return redirect(url_for('dashboard'))
            else:
                return render_template('login.html', error="Login failed. Check email or password.")
                
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# =======================================================================
# --- DASHBOARD & SUBMISSION ROUTES ---
# =======================================================================

@app.route('/')
def index():
    if not current_user.is_authenticated:
        return redirect(url_for('login'))
    return redirect(url_for('dashboard'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.is_admin:
        return redirect(url_for('admin_dashboard'))
    else:
        return redirect(url_for('student_dashboard'))

@app.route('/student')
@login_required
def student_dashboard():
    if current_user.is_admin:
        return redirect(url_for('admin_dashboard'))
        
    message = request.args.get('message', '')

    with app.app_context():
        student_complaints = db.session.scalars(
            db.select(Complaint)
            .filter_by(student_id=current_user.student_id)
            .order_by(desc(Complaint.submission_date))
        ).all()
        
    return render_template('student_dashboard.html', complaints=student_complaints, student=current_user, message=message)

# --- NEW: CHATBOT API LOGIC (Handles user input) ---
# app.py (Locate the chat_api route around line 170)

@app.route('/api/chat', methods=['POST'])
@login_required
def chat_api():
    user_input = request.json.get('message', '')
    
    # 1. Access the user's isolated session history
    if 'chat_history' not in session:
        session['chat_history'] = []

    # 2. Store User Message
    session['chat_history'].append({"role": "user", "text": user_input})
    
    # 3. Get Bot Response from NEW SERVICE
    bot_response_text = get_chatbot_response(user_input, session['chat_history'])

    # 4. Store Bot Response
    session['chat_history'].append({"role": "bot", "text": bot_response_text})
    
    return jsonify({"response": bot_response_text, "history": session['chat_history']})

# --- QUERY FUNCTION (NEW) ---

# app.py (Modified filter_complaints_query function - FINAL SORTING LOGIC)

def filter_complaints_query(query, status_filter):
    """Applies necessary status filters to the SQLAlchemy query."""
    
    # Check for Linked Duplicate explicitly
    if status_filter == 'Linked Duplicate':
        query = query.filter(Complaint.status == 'Linked Duplicate')
        
    # CRITICAL FIX: Actionable complaints should exclude Resolved and Linked Duplicates
    elif status_filter == 'unresolved':
        # This shows complaints that need action (Pending or In Progress)
        query = query.filter(Complaint.status.in_(['Pending', 'In Progress']))
        
    # Check for a single, named status (e.g., Resolved)
    elif status_filter in ['Resolved', 'Pending', 'In Progress']:
        query = query.filter(Complaint.status == status_filter)
    
    # If filter is 'all' or None, the original query (unfiltered) is returned.
    return query

# def filter_complaints_query(query, status_filter):
#     """Applies necessary status filters to the SQLAlchemy query."""
    
#     # 1. Linked Duplicates (Graph Check)
#     if status_filter == 'Linked Duplicate':
#         query = query.filter(Complaint.status == 'Linked Duplicate')
        
#     # 2. Actionable (Pending/In Progress): Exclude duplicates and resolved
#     elif status_filter == 'unresolved':
#         # This correctly shows complaints that need action (Pending or In Progress)
#         query = query.filter(Complaint.status.in_(['Pending', 'In Progress']))
        
#     # 3. Specific Named Status (e.g., Resolved, Pending, In Progress)
#     elif status_filter in ['Resolved', 'Pending', 'In Progress']:
#         query = query.filter(Complaint.status == status_filter)
    
#     # 4. 'all' or None (Default behavior) - Return the original query without filtering
#     return query

@app.route('/admin')
@login_required
def admin_dashboard():
    """
    Admin view: Shows only the RECENT 5 (Urgent Triage Dashboard), with optional filtering.
    """
    if not current_user.is_admin:
        return redirect(url_for('student_dashboard'))

    # CRITICAL FIX: Ensure the active_filter is captured
    status_filter = request.args.get('status', 'all') 
    message = request.args.get('message', '')
    
    with app.app_context():
        query = db.select(Complaint).options(joinedload(Complaint.student))
        
        # Apply filtering logic (if filter is not 'all')
        if status_filter != 'all':
            query = filter_complaints_query(query, status_filter)
        
        # Apply prioritization and limit
        all_complaints = db.session.scalars(
            query
            .order_by(Complaint.status.asc()) # Pushes 'Resolved' to the bottom alphabetically
            .order_by(desc(Complaint.priority_score)) 
            .order_by(desc(Complaint.submission_date)) 
            .limit(3) # <--- LIMITED VIEW
        ).all()
        
    return render_template('admin_dashboard.html', complaints=all_complaints, message=message, show_all=False, active_filter=status_filter)


@app.route('/admin/all')
@login_required
def admin_all_complaints():
    """
    Shows ALL historical complaints when the admin clicks the button, with optional filtering.
    """
    if not current_user.is_admin:
        return redirect(url_for('student_dashboard'))

    status_filter = request.args.get('status', 'all')
    message = request.args.get('message', 'Showing all historical complaints.')
    
    with app.app_context():
        query = db.select(Complaint).options(joinedload(Complaint.student))
        
        # Apply filtering logic (if filter is not 'all')
        if status_filter != 'all':
            query = filter_complaints_query(query, status_filter)
            
        # Apply ordering (no limit)
        all_complaints = db.session.scalars(
            query
            .order_by(Complaint.status.asc()) # Pushes 'Resolved' to the bottom alphabetically
            .order_by(desc(Complaint.priority_score)) 
            .order_by(desc(Complaint.submission_date))
        ).all()
        
    return render_template('admin_all_complaints.html', complaints=all_complaints, message=message, show_all=True, active_filter=status_filter)

# --- ADMIN STATUS UPDATE ROUTE (HASH MAP IMPLEMENTATION) ---
@app.route('/update_status/<int:complaint_id>', methods=['POST'])
@login_required
def update_status(complaint_id):
    if not current_user.is_admin:
        return redirect(url_for('student_dashboard'))
    
    new_status = request.form.get('status')
    
    with app.app_context():
        # Hash Map Lookup by primary key (complaint_id) for O(1) retrieval
        complaint = db.session.get(Complaint, complaint_id)
        
        if complaint:
            complaint.status = new_status
            db.session.commit()
            
    if 'admin/all' in request.referrer:
         return redirect(url_for('admin_all_complaints', message=f"Status for Complaint {complaint_id} updated to {new_status}."))
    else:
         return redirect(url_for('admin_dashboard', message=f"Status for Complaint {complaint_id} updated to {new_status}."))


@app.route('/submit_complaint', methods=['GET', 'POST'])
@login_required
def submit_complaint():
    if request.method == 'GET':
        return render_template('submission_form.html')
    
    elif request.method == 'POST':
        from tasks import process_new_complaint 
        
        # Data from form
        title = request.form.get('title')
        description = request.form.get('description')
        
        # --- File Handling (Saves file and returns unique filename) ---
        file = request.files.get('attachment')
        attachment_filename = handle_upload(file) # Saves file locally
        # -------------------------------------------------------------

        with app.app_context():
            new_complaint = Complaint(
                student_id=current_user.student_id,
                title=title,
                description=description,
                attachment_path=attachment_filename # Store the unique filename
            )
            db.session.add(new_complaint)
            db.session.commit()
            complaint_id = new_complaint.complaint_id

        # FIFO Queue Operation (async task dispatch)
        process_new_complaint.delay(complaint_id, description, title)

        return redirect(url_for('student_dashboard', message=f"Complaint {complaint_id} submitted successfully and queued for AI processing."))

# =======================================================================
# --- DATABASE INITIALIZATION & STARTUP ---
# =======================================================================

def init_db():
    print("Recreating database tables...")
    with app.app_context():
        db.drop_all()
        db.create_all()

        db.session.add_all([
            Category(category_id=1, name='Academics', parent_category_id=None),
            Category(category_id=2, name='Hostel', parent_category_id=None),
            Category(category_id=3, name='Finance', parent_category_id=None),
            Category(category_id=4, name='Exams', parent_category_id=1),
            Category(category_id=5, name='Mess', parent_category_id=2)
        ])
        
        db.session.commit()
    print("Tables and initial data created successfully! READY FOR SECURE REGISTRATION.")


if __name__ == '__main__':
    # with app.app_context():
    #     init_db() 
    
    # Load In-Memory Data Structures (Trie and Hash Set)
    with app.app_context():
        print("Loading in-memory data structures (Trie & Hash set)...")
        COMPLAINT_TRIE.load_trie_from_db(app, db, Complaint)
        DUPLICATE_DETECTOR.load_fingerprints(app, db, Complaint)
        print("DS loading complete. Starting server...")

    app.run(debug=True) 