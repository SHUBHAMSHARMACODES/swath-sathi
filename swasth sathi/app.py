from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from flask_bcrypt import Bcrypt
from sqlalchemy import or_
from datetime import datetime
import os
import random
import joblib
import pandas as pd
from werkzeug.utils import secure_filename
from sqlalchemy import or_
from flask import send_from_directory
import requests



# -------------------- APP CONFIG --------------------

app = Flask(__name__)

app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://hackathon:1234@localhost/hospital_db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = "uploads"

app.secret_key = "supersecretkey"

db = SQLAlchemy(app)
bcrypt = Bcrypt(app)

if not os.path.exists("uploads"):
    os.makedirs("uploads")

# -------------------- DATABASE MODELS --------------------

class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    username = db.Column(db.String(50), unique=True)
    email = db.Column(db.String(100), unique=True)
    phone = db.Column(db.String(20))
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    patient_profile = db.relationship("Patient", backref="user", uselist=False)


class Patient(db.Model):
    __tablename__ = "patients"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    age = db.Column(db.Integer)
    blood_group = db.Column(db.String(10))
    medical_history = db.Column(db.Text)
    allergies = db.Column(db.Text)
    dob = db.Column(db.Date)
    health_id = db.Column(db.String(50), unique=True)
    gender = db.Column(db.String(10))


class Doctor(db.Model):
    __tablename__ = "doctors"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    specialization = db.Column(db.String(100))
    experience = db.Column(db.Integer)
    consultation_fee = db.Column(db.Float)


class Appointment(db.Model):
    __tablename__ = "appointments"

    id = db.Column(db.Integer, primary_key=True)

    patient_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    doctor_id = db.Column(db.Integer, db.ForeignKey("users.id"))

    appointment_date = db.Column(db.Date)
    appointment_time = db.Column(db.Time)

    type = db.Column(db.String(20))  # in-person / video
    reason = db.Column(db.Text)

    status = db.Column(db.String(20), default="pending")  
    # pending / approved / rejected / rescheduled

    meeting_link = db.Column(db.String(255))
    confirmed_date = db.Column(db.Date)
    confirmed_time = db.Column(db.Time)

    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class HealthRecord(db.Model):
    __tablename__ = "health_records"

    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    file_path = db.Column(db.String(255))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

# 1. Naya Model Prescription ke liye
class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100))
    message = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
class Prescription(db.Model):
    __tablename__ = "prescriptions"
    id = db.Column(db.Integer, primary_key=True)
    # Is line mein 'nullable=True' add karo
    appointment_id = db.Column(db.Integer, db.ForeignKey("appointments.id"), nullable=True) 
    patient_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    doctor_id = db.Column(db.Integer, db.ForeignKey("users.id"))
    diagnosis = db.Column(db.Text)
    medicines = db.Column(db.Text)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)    
# -------------------- UTIL FUNCTIONS --------------------

def generate_patient_id():
    while True:
        pid = "PAT" + str(random.randint(10000, 99999))
        if not Patient.query.filter_by(health_id=pid).first():
            return pid


# -------------------- LOAD ML MODEL --------------------

model = joblib.load("disease_prediction_model.model")
data = pd.read_csv("disease.csv")

if "diseases" in data.columns:
    data.drop(columns=["diseases"], inplace=True)

columns = data.columns.to_list()

# -------------------- ROUTES --------------------

@app.route("/")
def index():
    return render_template("index.html")


# -------------------- REGISTER --------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        try:
            name = request.form.get("name")
            email = request.form.get("email")
            phone = request.form.get("phone")
            gender = request.form.get("gender")
            dob = request.form.get("dob")
            age = request.form.get("age")
            blood_group = request.form.get("blood_group")
            password = request.form.get("password")

            if User.query.filter_by(email=email).first():
                return render_template("register.html", error="Email already exists")

            hashed_password = bcrypt.generate_password_hash(password).decode("utf-8")

            new_user = User(
                name=name,
                email=email,
                phone=phone,
                password=hashed_password,
                role="patient"
            )

            db.session.add(new_user)
            db.session.commit()

            patient = Patient(
                user_id=new_user.id,
                age=int(age) if age else None,
                blood_group=blood_group,
                dob=datetime.strptime(dob, "%Y-%m-%d") if dob else None,
                gender=gender,
                health_id=generate_patient_id()
            )

            db.session.add(patient)
            db.session.commit()

            return redirect(url_for("login"))

        except Exception as e:
            db.session.rollback()
            return render_template("register.html", error=str(e))

    return render_template("register.html")


# -------------------- LOGIN --------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        login_id = request.form.get("username") # HTML mein name="username" hona chahiye
        password = request.form.get("password") # HTML mein name="password" hona chahiye

        print(f"\n--- LOGIN ATTEMPT ---")
        print(f"Typed ID: {login_id}")
        print(f"Typed Password: {password}")

        # 1. Database mein dhoondo
        user = User.query.filter((User.email == login_id) | (User.username == login_id)).first()

        if user:
            print(f"User Found in DB: {user.email}")
            print(f"User Role in DB: {user.role}")

            # 2. Password Check
            is_valid = bcrypt.check_password_hash(user.password, password)
            print(f"Is Password Correct? : {is_valid}")

            if is_valid:
                session["user_id"] = user.id
                session["role"] = user.role
                
                print(f"Redirecting to: {user.role}_dashboard")
                
                # Sahi jagah bhejo
                if user.role == "admin":
                    return redirect(url_for("admin_dashboard"))
                elif user.role == "doctor":
                    # Check karo ki kya 'doctor_dashboard' naam ka function exist karta hai?
                    return redirect(url_for("doctor_dashboard"))
                else:
                    return redirect(url_for("patient_dashboard"))
            else:
                return render_template("login.html", error="Password galat hai!")
        else:
            print("User NOT found in database.")
            return render_template("login.html", error="Email nahi mila!")

    return render_template("login.html")

@app.route("/doctor_dashboard")
def doctor_dashboard():
    # Check karein ki login hai aur role 'doctor' hi hai
    if session.get("role") != "doctor":
        return redirect(url_for("login"))
    
    # Doctor ki info nikalna (optional)
    doc_id = session.get("user_id")
    doctor_data = User.query.get(doc_id)
    
    return render_template("doctor_dashboard.html", doctor=doctor_data)

@app.route("/create-admin")
def create_admin():

    existing = User.query.filter_by(role="admin").first()
    if existing:
        return "Admin already exists"

    hashed_password = bcrypt.generate_password_hash("WEBROS@123").decode("utf-8")

    admin = User(
        name="WEBROS",
        email="WEBROS@gmail.com",
        username="WEBROS",
        phone="9999999999",
        password=hashed_password,
        role="admin"
    )

    db.session.add(admin)
    db.session.commit()

    return "Admin created successfully"

@app.route("/admin/dashboard")
def admin_dashboard():

    if session.get("role") != "admin":
        return "Unauthorized", 403

    return render_template("hospital_dashboard.html")

# 2. Doctor ke approved appointments fetch karne ke liye
@app.route("/doctor/appointments")
def get_doctor_appointments():

    if session.get("role") != "doctor":
        return jsonify([])

    doctor_id = session.get("user_id")

    appointments = Appointment.query.filter_by(
        doctor_id=doctor_id,
        status="approved"
    ).all()

    result = []

    for appt in appointments:

        # User table se basic info
        user = User.query.get(appt.patient_id)

        # Patient profile table se medical info
        patient_profile = Patient.query.filter_by(user_id=appt.patient_id).first()

        result.append({
            "id": appt.id,
            "patient_name": user.name if user else "Unknown",
            "health_id": patient_profile.health_id if patient_profile else "N/A",
            "date": str(appt.confirmed_date or appt.appointment_date),
            "time": str(appt.confirmed_time or appt.appointment_time),
            "reason": appt.reason,
            "medical_history": patient_profile.medical_history if patient_profile else "No history",
            "allergies": patient_profile.allergies if patient_profile else "None",
            "meeting_link": appt.meeting_link
        })

    return jsonify(result)

# 3. Prescription Save karne ke liye
@app.route("/doctor/send-prescription", methods=["POST"])
def send_prescription():
    if session.get("role") != "doctor":
        return jsonify({"error": "Unauthorized"}), 403
        
    data = request.get_json()
    
    # Logic: Agar appt_id 0 hai ya nahi hai, toh None set karo
    appt_id = data.get('appt_id')
    if not appt_id or appt_id == 0 or appt_id == "0":
        appt_id = None

    try:
        new_p = Prescription(
            appointment_id=appt_id,
            patient_id=int(data['patient_id']), # Ensure integer
            doctor_id=session['user_id'],
            diagnosis=data.get('diagnosis', ''),
            medicines=data.get('medicines', ''),
            notes=data.get('notes', '')
        )
        db.session.add(new_p)
        db.session.commit()
        return jsonify({"success": True, "message": "Prescription sent successfully!"})
    except Exception as e:
        db.session.rollback()
        print(f"Error: {e}") # Debugging ke liye
        return jsonify({"error": "Database error: Make sure Patient ID is correct"}), 500


# -------------------- PATIENT DASHBOARD --------------------

@app.route("/patient_dashboard")
def patient_dashboard():
    if session.get("role") != "patient":
        return redirect(url_for("login"))
    return render_template("patient_dashboard.html")


@app.route("/patient/info")
def patient_info():
    if session.get("role") != "patient":
        return jsonify({"error": "unauthorized"}), 401

    user_id = session.get("user_id")

    user = User.query.get(user_id)
    patient = Patient.query.filter_by(user_id=user_id).first()

    if not user or not patient:
        return jsonify({"error": "not found"}), 404

    return jsonify({
        "id": user.id,
        "full_name": user.name,
        "username": user.username,
        "email": user.email,
        "phone": user.phone,
        "gender": patient.gender,
        "dob": patient.dob.strftime("%Y-%m-%d") if patient.dob else "",
        "health_id": patient.health_id
    })

@app.route("/patient/update-profile", methods=["POST"])
def update_profile():
    if session.get("role") != "patient":
        return jsonify({"error": "unauthorized"}), 401

    data = request.get_json()
    user_id = session.get("user_id")

    try:
        user = User.query.get(user_id)
        patient = Patient.query.filter_by(user_id=user_id).first()

        user.name = data.get("full_name")
        user.phone = data.get("phone")

        patient.gender = data.get("gender")
        patient.health_id = data.get("health_id")

        if data.get("dob"):
            patient.dob = datetime.strptime(data.get("dob"), "%Y-%m-%d")

        db.session.commit()

        return jsonify({"success": True})

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500
    
    
# -------------------- FILE UPLOAD --------------------
@app.route("/patient/video-consultancy", methods=["POST"])
def video_consultancy():
    if session.get("role") != "patient":
        return jsonify({"error": "Unauthorized"}), 403

    data = request.json
    doctor_id = data.get("doctor_id")
    consultation_date = data.get("consultation_date")
    consultation_time = data.get("consultation_time")
    reason = data.get("reason")

    if not all([doctor_id, consultation_date, consultation_time]):
        return jsonify({"error": "Missing required fields"}), 400

    try:
        # Create appointment
        appointment = Appointment(
            patient_id=session["user_id"],
            doctor_id=doctor_id,
            type="video",
            appointment_date=datetime.strptime(consultation_date, "%Y-%m-%d").date(),
            appointment_time=datetime.strptime(consultation_time, "%H:%M").time(),
            reason=reason,
            status="pending"  # doctor/admin approval ke liye pending
        )
        db.session.add(appointment)
        db.session.commit()

        return jsonify({"success": True, "message": "Video consultation requested successfully"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500
    
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)  
    
@app.route("/upload_record", methods=["POST"])
def upload_record():
    if session.get("role") != "patient":
        return jsonify({"error": "Unauthorized"}), 403

    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    if file:
        filename = secure_filename(file.filename)
        # Unique name dene ke liye timestamp add kar sakte ho
        unique_filename = f"{session['user_id']}_{int(datetime.utcnow().timestamp())}_{filename}"
        filepath = os.path.join(app.config["UPLOAD_FOLDER"], unique_filename)
        file.save(filepath)

        # Database mein entry
        record = HealthRecord(
            patient_id=session["user_id"],
            file_path=unique_filename # Hum sirf filename save karenge
        )
        db.session.add(record)
        db.session.commit()

        return jsonify({"success": True, "message": "File uploaded successfully"})

# 2. Records Fetch Route (Naya)
@app.route("/patient/get-records")
def get_records():
    if session.get("role") != "patient":
        return jsonify([])
        
    records = HealthRecord.query.filter_by(patient_id=session["user_id"]).order_by(HealthRecord.uploaded_at.desc()).all()
    
    result = []
    for r in records:
        result.append({
            "id": r.id,
            "filename": r.file_path,
            "date": r.uploaded_at.strftime("%b %d, %Y")
        })
    return jsonify(result)
# -------------------- BOOK APPOINTMENT --------------------


@app.route("/patient/appointments")
def patient_appointments():

    if session.get("role") != "patient":
        return jsonify({"error": "unauthorized"}), 401

    user_id = session.get("user_id")

    appointments = Appointment.query.filter_by(patient_id=user_id).all()

    result = []

    for ap in appointments:
        doctor = User.query.get(ap.doctor_id)

        result.append({
            "doctor": doctor.name,
            "type": ap.type,
            "date": str(ap.confirmed_date or ap.appointment_date),
            "time": str(ap.confirmed_time or ap.appointment_time),
            "status": ap.status,
            "meeting_link": ap.meeting_link
        })

    return jsonify(result)
@app.route("/admin/add-doctor", methods=["POST"])
def aadd_doctor():
    if session.get("role") != "admin":
        return jsonify({"error": "unauthorized"}), 401

    data = request.get_json()
    try:
        # Check if email exists
        if User.query.filter_by(email=data["email"]).first():
            return jsonify({"error": "Email already exists"}), 400

        # Admin dwara set kiya gaya password use karein
        hashed_password = bcrypt.generate_password_hash(data["password"]).decode("utf-8")
        
        # Doctor ka user account banana
        new_user = User(
            name=data["name"],
            email=data["email"],
            username=data["email"], # Username email hi rakh dete hain simple rehne ke liye
            password=hashed_password,
            role="doctor"
        )
        db.session.add(new_user)
        db.session.commit()

        # Doctor ka profile banana
        doctor = Doctor(
            user_id=new_user.id,
            specialization=data["specialization"],
            experience=int(data["experience"]),
            consultation_fee=float(data["fee"])
        )
        db.session.add(doctor)
        db.session.commit()

        return jsonify({"success": True})

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500

# 1. Doctors List Fetch (Jo Table mein data dikhayega)
@app.route("/doctors/list")
def ddoctors_list():
    doctors = Doctor.query.all()
    result = []
    for doc in doctors:
        user = User.query.get(doc.user_id)
        if user:
            result.append({
                "id": doc.id,
                "name": user.name,
                "user_id": user.id,
                "email": user.email,
                "phone": user.phone,
                "specialization": doc.specialization,
                "experience": doc.experience,
                "fee": doc.consultation_fee
            })
    return jsonify(result)

# 2. Delete Doctor Route
@app.route("/admin/delete-doctor/<int:id>", methods=["DELETE"])
def delete_doctor(id):
    if session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 401
    
    doc = db.session.get(Doctor, id)
    if doc:
        try:
            user_id = doc.user_id
            
            # 1. Appointments delete kar do (Kyunki ab meeting nahi ho sakti)
            Appointment.query.filter_by(doctor_id=user_id).delete()
            
            # 2. Prescription DELETE NAHI karo, bas doctor ka naam hata do (NULL kar do)
            # Isse patient apni purani report dekh payega
            Prescription.query.filter_by(doctor_id=user_id).update({Prescription.doctor_id: None})
            
            # 3. Doctor ka profile delete karo
            db.session.delete(doc)
            
            # 4. Main User delete karo
            user = db.session.get(User, user_id)
            if user:
                db.session.delete(user)
            
            db.session.commit()
            return jsonify({"success": True, "message": "Doctor deleted, history preserved!"})
            
        except Exception as e:
            db.session.rollback()
            print(f"Delete Error: {e}")
            return jsonify({"error": "Database error"}), 500
            
    return jsonify({"error": "Doctor not found"}), 404

# 3. Patient Search Route
@app.route("/admin/patient/search")
def admin_patient_search():
    if session.get("role") != "admin":
        return jsonify({"error": "Unauthorized"}), 401
        
    health_id = request.args.get("health_id")
    patient = Patient.query.filter_by(health_id=health_id).first()
    
    if patient:
        user = User.query.get(patient.user_id)
        return jsonify({
            "name": user.name,
            "health_id": patient.health_id,
            "email": user.email,
            "phone": user.phone,
            "gender": patient.gender
        })
    return jsonify({"error": "Patient not found"}), 404

@app.route("/admin/appointments/pending")
def pending_appointments():
    if session.get("role") != "admin":
        return jsonify([])

    appointments = Appointment.query.filter_by(type="video", status="pending").all()
    result = []
    for appt in appointments:
        patient = User.query.get(appt.patient_id)
        doctor = User.query.get(appt.doctor_id)
        result.append({
            "id": appt.id,
            "patient_name": patient.name,
            "doctor_name": doctor.name,
            "date": appt.appointment_date.strftime("%Y-%m-%d"),
            "time": appt.appointment_time.strftime("%H:%M"),
            "reason": appt.reason
        })
    return jsonify(result)

#patient

# ... (Baki purana code same rahega, niche diye gaye functions ko update/add kar do)

# 1. BOOK APPOINTMENT (In-Person & Video)
@app.route('/patient/book-appointment', methods=['POST'])
def book_appointment():
    if session.get("role") != "patient":
        return jsonify({"error": "unauthorized"}), 401
    
    data = request.get_json()
    try:
        new_appt = Appointment(
            patient_id=session["user_id"],
            doctor_id=data.get("doctor_id"),
            appointment_date=datetime.strptime(data.get("appointment_date"), "%Y-%m-%d").date(),
            appointment_time=datetime.strptime(data.get("appointment_time"), "%H:%M").time(),
            type="in-person", # Fixed type for this route
            reason=data.get("reason"),
            status="pending"
        )
        db.session.add(new_appt)
        db.session.commit()
        return jsonify({"success": True, "message": "Appointment booked successfully!"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500

# 2. GET ALL APPOINTMENTS (For Table)
@app.route("/patient/appointments/list")
def get_patient_appointments_list():
    if session.get("role") != "patient":
        return jsonify([])
    
    user_id = session.get("user_id")
    appts = Appointment.query.filter_by(patient_id=user_id).order_by(Appointment.appointment_date.desc()).all()
    
    result = []
    for a in appts:
        doc_user = User.query.get(a.doctor_id)
        result.append({
            "id": a.id,
            "doctor_name": doc_user.name if doc_user else "Unknown Doctor",
            "type": a.type,
            "date": str(a.confirmed_date or a.appointment_date),
            "time": str(a.confirmed_time or a.appointment_time),
            "status": a.status,
            "link": a.meeting_link or "#"
        })
    return jsonify(result)

# 3. GET PRESCRIPTIONS
@app.route("/patient/prescriptions/list")
def get_patient_prescriptions():
    if session.get("role") != "patient":
        return jsonify([])
    
    user_id = session.get("user_id")
    prescs = Prescription.query.filter_by(patient_id=user_id).order_by(Prescription.created_at.desc()).all()
    
    result = []
    for p in prescs:
        doc = User.query.get(p.doctor_id)
        result.append({
            "doctor_name": doc.name if doc else "Doctor",
            "diagnosis": p.diagnosis,
            "medicines": p.medicines,
            "date": p.created_at.strftime("%b %d, %Y")
        })
    return jsonify(result)

# 4. DASHBOARD STATS (Next Appt, Record Count etc)
@app.route("/patient/dashboard-stats")
def dashboard_stats():
    if session.get("role") != "patient":
        return jsonify({})
    
    user_id = session.get("user_id")
    # Next Appointment
    next_appt = Appointment.query.filter(
        Appointment.patient_id == user_id, 
        Appointment.appointment_date >= datetime.utcnow().date(),
        Appointment.status == "approved"
    ).first()

    # Record Count
    record_count = HealthRecord.query.filter_by(patient_id=user_id).count()

    return jsonify({
        "next_appt": f"{next_appt.appointment_date} at {next_appt.appointment_time}" if next_appt else "No upcoming",
        "next_appt_type": next_appt.type if next_appt else "N/A",
        "record_count": record_count
    })

@app.route("/patient/video-consultancy", methods=["POST"])
def patient_video_consultancy():

    if session.get("role") != "patient":
        return jsonify({"error": "unauthorized"}), 401

    data = request.get_json()

    try:
        appointment = Appointment(
            patient_id=session["user_id"],
            doctor_id=data["doctor_id"],
            appointment_date=datetime.strptime(data["consultation_date"], "%Y-%m-%d").date(),
            appointment_time=datetime.strptime(data["consultation_time"], "%H:%M").time(),
            type="video",
            reason=data.get("reason"),
            status="pending"
        )

        db.session.add(appointment)
        db.session.commit()

        return jsonify({"success": True, "message": "Request sent. Waiting for confirmation."})

    except Exception as e:
        db.session.rollback()
        return jsonify({"error": str(e)}), 500
 
# -------------------- ADMIN APPOINTMENT ROUTES --------------------

# Approve appointment and generate meeting link
@app.route("/admin/approve-appointment/<int:id>", methods=["POST"])
def approve_appointment(id):
    if session.get("role") != "admin":
        return jsonify({"error": "unauthorized"}), 401

    appointment = Appointment.query.get(id)
    if not appointment:
        return jsonify({"error": "Appointment not found"}), 404

    appointment.status = "approved"
    appointment.confirmed_date = appointment.appointment_date
    appointment.confirmed_time = appointment.appointment_time
    appointment.meeting_link = "https://meet.jit.si/" + str(random.randint(10000, 99999))

    db.session.commit()
    return jsonify({"success": True})


# Reschedule appointment
@app.route("/admin/reschedule/<int:id>", methods=["POST"])
def reschedule_appointment(id):

    if session.get("role") != "admin":
        return jsonify({"error": "unauthorized"}), 401

    data = request.get_json()
    appointment = Appointment.query.get(id)

    if not appointment:
        return jsonify({"error": "Appointment not found"}), 404

    appointment.status = "approved"
    appointment.doctor_id = data["doctor_id"]

    appointment.confirmed_date = datetime.strptime(
        data["new_date"],
        "%Y-%m-%d"
    ).date()

    appointment.confirmed_time = datetime.strptime(
        data["new_time"],
        "%H:%M"
    ).time()

    appointment.meeting_link = (
        "https://meet.jit.si/SwasthSanthi-" +
        str(random.randint(10000, 99999))
    )

    db.session.commit()

    return jsonify({"success": True})

# View pending video appointments
# 1. Pending Consultancy Requests Fetch karo
@app.route("/admin/appointments/pending")
def pending_appts():
    if session.get("role") != "admin": return jsonify([])
    # Sirf pending aur video consultancies uthao
    appts = Appointment.query.filter_by(status="pending", type="video").all()
    res = []
    for a in appts:
        p = User.query.get(a.patient_id) # Patient ka user model
        res.append({
            "id": a.id,
            "patient_name": p.name if p else "Unknown",
            "date": str(a.appointment_date),
            "time": str(a.appointment_time),
            "reason": a.reason
        })
    return jsonify(res)

# 2. Admin assign karega Doctor aur Slot

    
# -------------------- DISEASE PREDICTION --------------------
@app.route("/doctor/patient/search")
def doctor_search_patient():

    if session.get("role") != "doctor":
        return jsonify({"error": "Unauthorized"}), 401

    health_id = request.args.get("health_id")

    patient = Patient.query.filter_by(health_id=health_id).first()

    if not patient:
        return jsonify({"error": "Patient not found"}), 404

    user = User.query.get(patient.user_id)

    return jsonify({
        "user_id": user.id,
        "name": user.name,
        "health_id": patient.health_id,
        "medical_history": patient.medical_history,
        "allergies": patient.allergies
    })
@app.route("/doctor/prescription", methods=["POST"])
def create_prescription():

    if session.get("role") != "doctor":
        return jsonify({"error": "Unauthorized"}), 403

    data = request.json

    user_patient_id = data.get("patient_id")  # ye User.id hai

    # Step 1: Check user exists
    user = User.query.filter_by(id=user_patient_id, role="patient").first()

    if not user:
        return jsonify({"error": "Patient not found"}), 404

    # Step 2: Get patient profile (extra medical info)
    patient_profile = Patient.query.filter_by(user_id=user_patient_id).first()

    # Step 3: Create prescription linked to User.id
    new_prescription = Prescription(
        doctor_id=session.get("user_id"),
        patient_id=user_patient_id,   # IMPORTANT: store User.id
        medicines=data.get("medicines"),
        notes=data.get("notes")
    )

    db.session.add(new_prescription)
    db.session.commit()

    return jsonify({
        "success": True,
        "patient_name": user.name,
        "health_id": patient_profile.health_id if patient_profile else "N/A"
    })


@app.route("/predict", methods=["POST"])
def predict():
    user_data = request.get_json()
    selected_symptoms = user_data.get("symptoms", [])

    input_vector = [1 if col in selected_symptoms else 0 for col in columns]
    prediction = model.predict([input_vector])[0]

    return jsonify({"prediction": prediction})

#map location finding of hospital
import requests

@app.route("/nearby-hospitals")
def nearby_hospitals():

    lat = request.args.get("lat")
    lng = request.args.get("lng")

    if not lat or not lng:
        return jsonify({"error": "Location missing"}), 400

    query = f"""
    [out:json];
    (
      node["amenity"="hospital"](around:5000,{lat},{lng});
      way["amenity"="hospital"](around:5000,{lat},{lng});
      relation["amenity"="hospital"](around:5000,{lat},{lng});
    );
    out center;
    """

    try:
        response = requests.post(
            "https://overpass.kumi.systems/api/interpreter",
            data=query,
            headers={
                "Content-Type": "text/plain",
                "User-Agent": "Mozilla/5.0"
            },
            timeout=30
        )

        print(response.status_code)
        print(response.text[:300])

        data = response.json()

        hospitals = []

        for element in data.get("elements", []):

            hospitals.append({
                "name": element.get("tags", {}).get("name", "Unknown Hospital"),
                "latitude": element.get("lat") or element.get("center", {}).get("lat"),
                "longitude": element.get("lon") or element.get("center", {}).get("lon"),
                "address": element.get("tags", {}).get("addr:full", "Address not available"),
                "phone": element.get("tags", {}).get("phone", "N/A"),
                "distance": round(random.uniform(0.5, 5.0), 1),
                "status": "Open"
            })

        return jsonify({"hospitals": hospitals})

    except Exception as e:
        print("ERROR:", e)
        return jsonify({"error": str(e)}), 500
    
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/send-message", methods=["POST"])
def send_message():

    data = request.get_json()

    new_message = Message(
        name=data.get("name"),
        email=data.get("email"),
        message=data.get("message")
    )

    db.session.add(new_message)
    db.session.commit()

    return jsonify({"success": True})


@app.route("/admin/messages", methods=["GET"])
def admin_messages():

    if session.get("role") != "admin":
        return jsonify([])

    messages = Message.query.order_by(Message.created_at.desc()).all()

    result = []

    for msg in messages:

        result.append({
            "name": msg.name,
            "email": msg.email,
            "message": msg.message,
            "date": msg.created_at.strftime("%d %b %Y %I:%M %p")
        })

    return jsonify(result)

# -------------------- RUN APP --------------------

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)