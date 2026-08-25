import os
import io
import hmac
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from functools import wraps

from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_cors import CORS
from pydantic import BaseModel, Field, ValidationError
from bson import ObjectId
import pypdf
import docx
from dotenv import load_dotenv

from google import genai
from google.genai import types

from database.mongo_config import get_db_connection

# ==============================================================================
# CONFIGURATION & INITIALIZATION
# ==============================================================================

load_dotenv("hide.env")

app = Flask(__name__)
# Secret key for persistent session management
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "copilot-secure-session-key-2026")
CORS(app, supports_credentials=True)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024

db = get_db_connection()

ADMIN_MODIFICATION_KEY = os.environ.get("ADMIN_MODIFICATION_KEY", "admin123")
DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

client = genai.Client()

# ==============================================================================
# PYDANTIC SCHEMAS
# ==============================================================================

class CandidateProfile(BaseModel):
    name: str = Field(description="The full name of the candidate. Fix any spacing or OCR bugs.")
    email: str = Field(description="The primary email address of the candidate. Return 'Not found' if missing.")
    skills: List[str] = Field(default=[], description="List of technical and soft skills identified anywhere on the resume.")
    experience: str = Field(description="A concise summary of overall work experience history and duration.")
    ats_score: int = Field(ge=0, le=100, description="An overall ATS score from 0 to 100 based on core technical depth.")
    ats_breakdown: str = Field(description="A brief 1-2 sentence justification explaining assigned ATS score metrics.")

class JobPosting(BaseModel):
    job_id: str = Field(..., min_length=1, description="Unique identifier for the job posting.")
    job_title: str = Field(..., min_length=1, description="Professional title of the role.")
    company_name: str = Field(..., min_length=1, description="Company hosting the opening.")
    experience: Optional[str] = Field(default="Not specified", description="Experience required.")
    location: Optional[str] = Field(default="Remote", description="Job location.")
    salary: Optional[str] = Field(default="Not specified", description="Offered salary range.")
    last_date: Optional[str] = Field(default=None, description="Expiration date of job listing.")
    skills: List[str] = Field(default=[], description="List of required core skills/competencies for the role.")

class InterviewQuestion(BaseModel):
    id: int
    question: str = Field(description="The interview question text.")
    category: str = Field(description="Question type, e.g., Technical, Behavioral, Situational.")
    difficulty: str = Field(description="Difficulty level: Beginner, Intermediate, or Advanced.")
    expected_duration: str = Field(description="Expected time response, e.g., '3-5 min response'.")

class QuestionSet(BaseModel):
    questions: List[InterviewQuestion]

class InterviewFeedback(BaseModel):
    relevance_score: int = Field(ge=0, le=100, description="Score from 0 to 100 on technical accuracy.")
    communication_score: int = Field(ge=0, le=100, description="Score from 0 to 100 on clarity.")
    strengths: List[str] = Field(description="Key strengths identified in response.")
    improvements: List[str] = Field(description="Areas for improvement.")
    followup_question: str = Field(description="Targeted follow-up question.")

class VoiceEvaluation(BaseModel):
    relevance_score: int = Field(ge=0, le=100, description="Relevance and technical accuracy (0-100).")
    communication_score: int = Field(ge=0, le=100, description="Spoken clarity and articulation (0-100).")
    strengths: List[str] = Field(description="Key strengths observed.")
    improvements: List[str] = Field(description="Areas for improvement.")
    recommendation: str = Field(description="Advance / Review / Reject")

class InterviewFinalReport(BaseModel):
    overall_score: int = Field(ge=0, le=100, description="Overall interview assessment score.")
    technical_depth: str = Field(description="Analysis of candidate domain depth.")
    communication_analysis: str = Field(description="Evaluation of candidate articulation.")
    key_strengths: List[str] = Field(description="List of top candidate strengths.")
    areas_for_improvement: List[str] = Field(description="List of actionable weaknesses.")
    hiring_recommendation: str = Field(description="Final verdict: Hire, Hold, or Reject.")

# ==============================================================================
# HELPER UTILITIES & AUTHENTICATION WRAPPERS
# ==============================================================================

def serialize_mongo_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively converts ObjectIds and datetimes to JSON-safe structures."""
    if not doc:
        return {}
    output = {}
    for key, val in doc.items():
        if isinstance(val, ObjectId):
            output[key] = str(val)
        elif isinstance(val, datetime):
            output[key] = val.isoformat()
        elif isinstance(val, dict):
            output[key] = serialize_mongo_doc(val)
        elif isinstance(val, list):
            output[key] = [serialize_mongo_doc(item) if isinstance(item, dict) else item for item in val]
        else:
            output[key] = val
    return output

def is_staff_authorized(req, admin_only=False) -> bool:
    """Verifies recruiter or admin authorization via session, headers, or body."""
    user_role = session.get("user", {}).get("role")
    if user_role == "admin":
        return True
    if not admin_only and user_role == "recruiter":
        return True
    
    header_key = req.headers.get("X-Admin-Key")
    body_key = None
    if req.is_json:
        body_key = req.get_json(silent=True, default={}).get("secret_key")
    
    provided_key = header_key or body_key
    if not provided_key:
        return False
    return hmac.compare_digest(provided_key, ADMIN_MODIFICATION_KEY)

def require_recruiter_or_admin(f):
    """Decorator to enforce Recruiter or Admin route access."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not is_staff_authorized(request, admin_only=False):
            return jsonify({"error": "Unauthorized: Recruiter or Admin privileges required."}), 403
        return f(*args, **kwargs)
    return decorated_function

def require_admin(f):
    """Decorator to enforce Admin-only route access."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not is_staff_authorized(request, admin_only=True):
            return jsonify({"error": "Unauthorized: Admin privileges required."}), 403
        return f(*args, **kwargs)
    return decorated_function

def extract_text_from_pdf(file_stream: io.BytesIO) -> str:
    reader = pypdf.PdfReader(file_stream)
    return "\n".join([page.extract_text() or "" for page in reader.pages]).strip()

def extract_text_from_docx(file_stream: io.BytesIO) -> str:
    doc = docx.Document(file_stream)
    return "\n".join([p.text for p in doc.paragraphs if p.text.strip()]).strip()

def run_genai_structured(prompt: str, schema_cls: Any, temperature: float = 0.2):
    """Executes a structured schema-enforced prompt via Gemini API."""
    response = client.models.generate_content(
        model=DEFAULT_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema_cls,
            temperature=temperature
        )
    )
    return schema_cls.model_validate_json(response.text).model_dump()

# ==============================================================================
# ENTRY POINT & WORKSPACE PAGE ROUTING
# ==============================================================================

@app.route('/')
def index():
    """Initial landing entry point: opens login page or forwards logged-in users."""
    if session.get("user"):
        return redirect(url_for('dashboard'))
    return render_template('login.html')

@app.route('/login')
def login_page():
    """Dedicated login route."""
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    """Main application workplace: protects view behind active session."""
    if not session.get("user"):
        return redirect(url_for('index'))
    return render_template('index.html')

# ==============================================================================
# AUTHENTICATION API ENDPOINTS (CANDIDATE / RECRUITER / ADMIN)
# ==============================================================================

@app.route('/api/auth/signup', methods=['POST'])
def signup():
    try:
        data = request.get_json() or {}
        role = data.get("role")
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")

        if not email or not password:
            return jsonify({"error": "Valid email and password are required."}), 400

        if role == "candidate":
            name = data.get("name", "").strip() or "Candidate"
            if db['candidates'].find_one({"email": email}):
                return jsonify({"error": "A candidate account with this email already exists."}), 409

            new_cand = {
                "name": name,
                "email": email,
                "password": password,
                "status": "Applied",
                "ats_score": 0,
                "hiring_score": 0,
                "created_at": datetime.now(timezone.utc)
            }
            res = db['candidates'].insert_one(new_cand)
            session['user'] = {
                'role': 'candidate',
                'email': email,
                'name': name,
                'id': str(res.inserted_id)
            }
            return jsonify({"status": "success", "role": "candidate", "user": session['user']}), 201

        elif role == "recruiter":
            name = data.get("name", "").strip() or "Recruiter"
            company = data.get("company", "").strip() or "Company"
            if db['recruiters'].find_one({"email": email}):
                return jsonify({"error": "A recruiter account with this email already exists."}), 409

            new_recruiter = {
                "name": name,
                "email": email,
                "company": company,
                "password": password,
                "created_at": datetime.now(timezone.utc)
            }
            res = db['recruiters'].insert_one(new_recruiter)
            session['user'] = {
                'role': 'recruiter',
                'email': email,
                'name': name,
                'company': company,
                'id': str(res.inserted_id)
            }
            return jsonify({"status": "success", "role": "recruiter", "user": session['user']}), 201

        return jsonify({"error": "Unsupported signup role specified."}), 400

    except Exception as e:
        return jsonify({"error": f"Registration failed: {str(e)}"}), 500


@app.route('/api/auth/login', methods=['POST'])
def login():
    try:
        data = request.get_json() or {}
        role = data.get("role")

        # 1. Admin Verification
        if role == "admin":
            key = data.get("secret_key", "")
            admin_user = data.get("admin_user", "Administrator")
            if not key or not hmac.compare_digest(key, ADMIN_MODIFICATION_KEY):
                return jsonify({"error": "Invalid administrative key credentials."}), 401
            
            session['user'] = {
                'role': 'admin',
                'name': admin_user
            }
            return jsonify({"status": "success", "role": "admin", "user": session['user']}), 200

        # 2. Recruiter Verification
        elif role == "recruiter":
            email = data.get("email", "").strip().lower()
            password = data.get("password", "")

            if not email or not password:
                return jsonify({"error": "Recruiter email and password are required."}), 400

            rec = db['recruiters'].find_one({"email": email})
            if not rec or rec.get("password") != password:
                return jsonify({"error": "Invalid recruiter credentials."}), 401

            session['user'] = {
                'role': 'recruiter',
                'email': email,
                'name': rec.get("name", "Recruiter"),
                'company': rec.get("company", "Company"),
                'id': str(rec["_id"])
            }
            return jsonify({"status": "success", "role": "recruiter", "user": session['user']}), 200

        # 3. Candidate Verification
        elif role == "candidate":
            email = data.get("email", "").strip().lower()
            password = data.get("password", "")

            if not email:
                return jsonify({"error": "Candidate email is required."}), 400

            cand = db['candidates'].find_one({"email": email})
            
            # Check password if candidate set one during signup
            if cand and cand.get("password") and cand.get("password") != password:
                return jsonify({"error": "Invalid candidate password."}), 401

            cand_name = cand.get("name", "Candidate") if cand else data.get("name", "Candidate")
            cand_id = str(cand["_id"]) if cand else None

            session['user'] = {
                'role': 'candidate',
                'email': email,
                'name': cand_name,
                'id': cand_id
            }
            return jsonify({
                "status": "success",
                "role": "candidate",
                "user": session['user']
            }), 200

        return jsonify({"error": "Unsupported login role specified."}), 400

    except Exception as e:
        return jsonify({"error": f"Authentication fault: {str(e)}"}), 500


@app.route('/api/auth/current-user', methods=['GET'])
def get_current_user():
    user = session.get('user')
    if not user:
        return jsonify({"authenticated": False}), 200
    return jsonify({"authenticated": True, "user": user}), 200


@app.route('/api/auth/logout', methods=['POST', 'GET'])
def logout():
    session.clear()
    if request.method == 'GET':
        return redirect(url_for('index'))
    return jsonify({"status": "success", "redirect": "/"}), 200

# ==============================================================================
# RESUME PARSER & INGESTION
# ==============================================================================

def ai_parse_resume(text: str) -> dict:
    if not text.strip():
        return {
            "name": "Unknown Candidate",
            "email": "Not found",
            "skills": [],
            "experience": "No text content found to parse.",
            "ats_score": 0,
            "ats_breakdown": "Empty document provided."
        }

    prompt = f"""
    You are an expert ATS parser and recruitment auditor. 
    Analyze the raw extracted resume text below. Extract core details accurately, normalize skills, 
    and calculate an objective ATS quality score (0 to 100).
    
    Resume Text:
    ---
    {text}
    ---
    """
    try:
        return run_genai_structured(prompt, CandidateProfile, temperature=0.1)
    except Exception as e:
        return {
            "name": "Parsing Failed",
            "email": "Not found",
            "skills": [],
            "experience": f"Error interacting with AI Parser: {str(e)}",
            "ats_score": 0,
            "ats_breakdown": f"Ingestion operational failure: {str(e)}"
        }

@app.route('/upload', methods=['POST'])
def upload_resume():
    if 'resume' not in request.files:
        return jsonify({"error": "No file uploaded under 'resume' key."}), 400
        
    file = request.files['resume']
    if not file.filename:
        return jsonify({"error": "No selected file"}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    try:
        file_bytes = io.BytesIO(file.read())
        if ext == '.pdf':
            raw_text = extract_text_from_pdf(file_bytes)
        elif ext in ('.docx', '.doc'):
            raw_text = extract_text_from_docx(file_bytes)
        else:
            return jsonify({"error": "Unsupported file format. Please upload PDF or DOCX."}), 400
    except Exception as e:
        return jsonify({"error": f"Failed to read file: {str(e)}"}), 500

    profile_data = ai_parse_resume(raw_text)
    profile_data["status"] = "Applied"
    profile_data["hiring_score"] = profile_data.get("ats_score", 0)
    profile_data["created_at"] = datetime.now(timezone.utc)

    # Attach current candidate session email/id if present
    curr_user = session.get("user", {})
    if curr_user.get("role") == "candidate" and curr_user.get("email"):
        if profile_data.get("email") == "Not found":
            profile_data["email"] = curr_user["email"]

    try:
        inserted_result = db['candidates'].insert_one(profile_data)
        profile_data['_id'] = str(inserted_result.inserted_id)
        profile_data['created_at'] = profile_data['created_at'].isoformat()
        
        # Save ID to session for instant mock interviews
        if curr_user.get("role") == "candidate":
            session['user']['id'] = profile_data['_id']

        return jsonify(profile_data), 201
    except Exception as e:
        return jsonify({"error": f"Database insertion failed: {str(e)}"}), 500


@app.route('/candidates', methods=['GET'])
def get_candidates():
    """Recruiters/Admins retrieve all candidates; candidates retrieve their own profile."""
    try:
        curr_user = session.get("user", {})
        query = {}
        if curr_user.get("role") == "candidate" and curr_user.get("email"):
            query = {"email": curr_user["email"]}

        candidates = list(db['candidates'].find(query).sort('_id', -1))
        return jsonify([serialize_mongo_doc(c) for c in candidates]), 200
    except Exception as e:
        return jsonify({"error": f"Failed to load candidates: {str(e)}"}), 500


@app.route('/api/candidates/<candidate_id>', methods=['DELETE'])
@require_admin
def delete_candidate(candidate_id):
    """Admin-only endpoint to remove a candidate profile from the directory."""
    try:
        if not ObjectId.is_valid(candidate_id):
            return jsonify({"error": "Invalid Candidate ID format."}), 400

        result = db['candidates'].delete_one({"_id": ObjectId(candidate_id)})
        if result.deleted_count == 0:
            return jsonify({"error": "Candidate not found."}), 404

        return jsonify({"message": "Candidate record deleted successfully."}), 200
    except Exception as e:
        return jsonify({"error": f"Failed to remove candidate: {str(e)}"}), 500


@app.route('/api/analytics', methods=['GET'])
@require_recruiter_or_admin
def get_analytics():
    try:
        candidates_coll = db['candidates']
        total_candidates = candidates_coll.count_documents({})
        
        if total_candidates == 0:
            return jsonify({
                "total_resumes": 0,
                "average_ats": 0,
                "score_distribution": {"top_choice": 0, "good_fit": 0, "review_needed": 0}
            }), 200

        pipeline = [
            {
                "$group": {
                    "_id": None,
                    "avg_score": {"$avg": "$ats_score"},
                    "top_choice": {"$sum": {"$cond": [{"$gte": ["$ats_score", 80]}, 1, 0]}},
                    "good_fit": {"$sum": {"$cond": [{"$and": [{"$gte": ["$ats_score", 50]}, {"$lt": ["$ats_score", 80]}]}, 1, 0]}},
                    "review_needed": {"$sum": {"$cond": [{"$or": [{"$lt": ["$ats_score", 50]}, {"$eq": ["$ats_score", None]}]}, 1, 0]}}
                }
            }
        ]
        
        results = list(candidates_coll.aggregate(pipeline))
        metrics = results[0] if results else {}
        avg_score = round(metrics.get("avg_score", 0), 1)
        
        return jsonify({
            "total_resumes": total_candidates,
            "average_ats": avg_score,
            "score_distribution": {
                "top_choice": metrics.get("top_choice", 0),
                "good_fit": metrics.get("good_fit", 0),
                "review_needed": metrics.get("review_needed", 0)
            }
        }), 200
    except Exception as e:
        return jsonify({"error": f"Failed to compute ATS metrics: {str(e)}"}), 500

# ==============================================================================
# JOB MANAGEMENT ROUTES
# ==============================================================================

@app.route('/api/jobs', methods=['POST'])
@require_recruiter_or_admin
def add_job():
    try:
        data = request.get_json() or {}
        data.pop("secret_key", None)

        if 'skills' in data and isinstance(data['skills'], list):
            data['skills'] = [s.strip().lower() for s in data['skills'] if s and s.strip()]

        job_data = JobPosting(**data)
        jobs_coll = db['jobs']

        if jobs_coll.find_one({"job_id": job_data.job_id}):
            return jsonify({"error": f"A job with ID '{job_data.job_id}' already exists."}), 409

        job_document = job_data.model_dump()
        job_document["created_at"] = datetime.now(timezone.utc)
        jobs_coll.insert_one(job_document)

        return jsonify({"message": "Job posting created successfully!", "job_id": job_data.job_id}), 201
    except ValidationError as val_error:
        return jsonify({"error": "Schema validation failed.", "details": val_error.errors()}), 422
    except Exception as e:
        return jsonify({"error": f"Internal Server Error: {str(e)}"}), 500


@app.route('/api/jobs', methods=['GET'])
def get_jobs():
    try:
        jobs = list(db['jobs'].find().sort('created_at', -1))
        return jsonify([serialize_mongo_doc(j) for j in jobs]), 200
    except Exception as e:
        return jsonify({"error": f"Failed to fetch jobs: {str(e)}"}), 500


@app.route('/api/jobs/<job_id>', methods=['PUT'])
@require_recruiter_or_admin
def update_job(job_id):
    try:
        data = request.get_json() or {}
        data.pop("secret_key", None)
        data['job_id'] = job_id

        if 'skills' in data and isinstance(data['skills'], list):
            data['skills'] = [s.strip().lower() for s in data['skills'] if s and s.strip()]

        job_data = JobPosting(**data)
        jobs_coll = db['jobs']

        if not jobs_coll.find_one({"job_id": job_id}):
            return jsonify({"error": "Job profile not found."}), 404

        updated_doc = job_data.model_dump()
        updated_doc["updated_at"] = datetime.now(timezone.utc)

        jobs_coll.update_one({"job_id": job_id}, {"$set": updated_doc})
        return jsonify({"message": f"Job {job_id} successfully updated."}), 200
    except ValidationError as val_error:
        return jsonify({"error": "Schema validation failed during update.", "details": val_error.errors()}), 422
    except Exception as e:
        return jsonify({"error": f"Internal Server Error: {str(e)}"}), 500


@app.route('/api/jobs/<job_id>', methods=['DELETE'])
@require_admin
def delete_job(job_id):
    try:
        result = db['jobs'].delete_one({"job_id": job_id})
        if result.deleted_count == 0:
            return jsonify({"error": "Job not found."}), 404
        return jsonify({"message": f"Job {job_id} deleted successfully."}), 200
    except Exception as e:
        return jsonify({"error": f"Failed to delete job profile: {str(e)}"}), 500


@app.route('/api/compare/<candidate_obj_id>/<job_custom_id>', methods=['GET'])
def compare_candidate_to_jd(candidate_obj_id, job_custom_id):
    try:
        if not ObjectId.is_valid(candidate_obj_id):
            return jsonify({"error": "Invalid Candidate ID format."}), 400

        candidate = db['candidates'].find_one({"_id": ObjectId(candidate_obj_id)})
        job = db['jobs'].find_one({"job_id": job_custom_id})

        if not candidate or not job:
            return jsonify({"error": "Candidate or Job entry missing."}), 404

        cand_skills = set([s.strip().lower() for s in candidate.get('skills', []) if s and s.strip()])
        jd_skills = set([s.strip().lower() for s in job.get('skills', []) if s and s.strip()])

        matching_skills = list(cand_skills.intersection(jd_skills))
        missing_skills = list(jd_skills.difference(cand_skills))
        additional_skills = list(cand_skills.difference(jd_skills))

        total_req = len(jd_skills)
        match_pct = round((len(matching_skills) / total_req * 100), 1) if total_req > 0 else 100.0
        gap_pct = round(100.0 - match_pct, 1)

        base_ats = candidate.get('ats_score', 0)
        hiring_score = round((match_pct * 0.7) + (base_ats * 0.3), 1)

        recommendations = [f"Gain proficiency in '{s.title()}' to meet core role requirements." for s in missing_skills]
        if not recommendations:
            recommendations.append("Candidate matches all core skills for this job requirement!")

        return jsonify({
            "candidate_name": candidate.get('name', 'Unknown Candidate'),
            "job_title": job.get('job_title', 'Untitled Position'),
            "company_name": job.get('company_name', 'Unknown Company'),
            "hiring_score": hiring_score,
            "skill_match_percentage": match_pct,
            "skill_gap_percentage": gap_pct,
            "alignment_percentage": f"{match_pct}%",
            "matching_skills": [s.title() for s in matching_skills],
            "missing_skills": [s.title() for s in missing_skills],
            "additional_skills": [s.title() for s in additional_skills],
            "recommendations": recommendations
        }), 200
    except Exception as e:
        return jsonify({"error": f"Execution error processing comparison: {str(e)}"}), 500


@app.route('/api/jobs/<job_custom_id>/candidates/rank', methods=['GET'])
@require_recruiter_or_admin
def rank_all_candidates_for_job(job_custom_id):
    try:
        job = db['jobs'].find_one({"job_id": job_custom_id})
        if not job:
            return jsonify({"error": f"Job profile '{job_custom_id}' not found."}), 404

        jd_skills = set([s.strip().lower() for s in job.get('skills', []) if s and s.strip()])
        total_req = len(jd_skills)

        all_candidates = list(db['candidates'].find())
        ranked_list = []

        for candidate in all_candidates:
            cand_skills = set([s.strip().lower() for s in candidate.get('skills', []) if s and s.strip()])
            matching_skills = list(cand_skills.intersection(jd_skills))
            missing_skills = list(jd_skills.difference(cand_skills))
            additional_skills = list(cand_skills.difference(jd_skills))

            match_pct = round((len(matching_skills) / total_req * 100), 1) if total_req > 0 else 100.0
            base_ats = candidate.get('ats_score', 0)
            hiring_score = round((match_pct * 0.7) + (base_ats * 0.3), 1)

            ranked_list.append({
                "candidate_id": str(candidate.get('_id')),
                "candidate_name": candidate.get('name', 'Unknown Candidate'),
                "email": candidate.get('email', 'Not found'),
                "hiring_score": hiring_score,
                "skill_match_percentage": match_pct,
                "base_ats_score": base_ats,
                "matching_skills": [s.title() for s in matching_skills],
                "missing_skills": [s.title() for s in missing_skills],
                "additional_skills": [s.title() for s in additional_skills]
            })

        ranked_list.sort(key=lambda x: x['hiring_score'], reverse=True)

        return jsonify({
            "job_id": job_custom_id,
            "job_title": job.get('job_title', 'Untitled Position'),
            "company_name": job.get('company_name', 'Unknown Company'),
            "total_candidates": len(ranked_list),
            "candidates": ranked_list
        }), 200

    except Exception as e:
        return jsonify({"error": f"Execution error processing bulk ranking: {str(e)}"}), 500

# ==============================================================================
# AI INTERVIEW & PIPELINE MANAGEMENT
# ==============================================================================

@app.route('/api/candidates/<candidate_id>/interview-score', methods=['POST'])
@require_recruiter_or_admin
def record_interview_score(candidate_id):
    """
    Evaluates candidate performance, computes weighted composite hiring scores,
    and saves interviewer remarks.
    """
    try:
        if not ObjectId.is_valid(candidate_id):
            return jsonify({"error": "Invalid Candidate ID format."}), 400

        data = request.get_json() or {}
        technical_score = int(data.get("technical_score", 0))
        communication_score = int(data.get("communication_score", 0))
        interview_score = int(data.get("interview_score", round((technical_score + communication_score) / 2)))
        notes = data.get("notes", "").strip()

        cand = db['candidates'].find_one({"_id": ObjectId(candidate_id)})
        if not cand:
            return jsonify({"error": "Candidate not found."}), 404

        # Weighted calculation: 40% ATS, 35% Technical, 25% Communication
        base_ats = cand.get("ats_score", 0)
        composite_score = round((base_ats * 0.4) + (technical_score * 0.35) + (communication_score * 0.25), 1)

        update_payload = {
            "technical_score": technical_score,
            "communication_score": communication_score,
            "interview_score": interview_score,
            "hiring_score": composite_score,
            "recruiter_notes": notes,
            "interview_completed_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc)
        }

        db['candidates'].update_one({"_id": ObjectId(candidate_id)}, {"$set": update_payload})
        return jsonify({
            "message": "Performance score saved successfully!",
            "composite_score": composite_score
        }), 200

    except Exception as e:
        return jsonify({"error": f"Failed to record score: {str(e)}"}), 500


@app.route('/api/generate-questions', methods=['POST'])
def generate_questions():
    try:
        data = request.get_json() or {}
        job_id = data.get('job_id')
        job_title_input = data.get('job_title', 'Software Engineer')
        question_type = data.get('question_type', 'Technical Skills')
        candidate_id = data.get('candidate_id')

        job_info = f"Job Position: '{job_title_input}'"
        if job_id:
            job = db['jobs'].find_one({"job_id": job_id})
            if job:
                j_title = job.get('job_title', job_title_input)
                j_company = job.get('company_name', 'Company')
                j_skills = ", ".join(job.get('skills', [])) if job.get('skills') else "None listed"
                job_info = f"Job Title: '{j_title}' at '{j_company}'\nRequired Job Skills: {j_skills}"

        candidate_info = ""
        if candidate_id and candidate_id != "normal" and ObjectId.is_valid(candidate_id):
            cand = db['candidates'].find_one({"_id": ObjectId(candidate_id)})
            if cand:
                c_name = cand.get('name', 'Candidate')
                c_skills = ", ".join(cand.get('skills', [])) if cand.get('skills') else "None listed"
                c_exp = cand.get('experience', 'Not specified')
                candidate_info = f"\nCandidate Profile ({c_name}):\n- Resume Skills: {c_skills}\n- Experience Summary: {c_exp}\n"

        prompt = f"""
        Act as an expert technical interviewer. Generate 3 distinct questions.
        
        {job_info}
        {candidate_info}
        Target Category: {question_type}
        
        Instructions:
        - If Candidate Profile details are present, tailor questions to assess gaps between their skills and job requirements.
        - If Candidate Profile is NOT provided (Normal Mode), generate questions strictly derived from the job requirements.
        """
        result = run_genai_structured(prompt, QuestionSet, temperature=0.3)
        return jsonify(result), 200

    except Exception as e:
        err_msg = str(e)
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
            return jsonify({"error": "Gemini API quota exceeded. Please wait 15 seconds before retrying."}), 429
        return jsonify({"error": f"Failed to generate questions: {err_msg}"}), 500


@app.route('/api/interview/start-simulation', methods=['POST'])
def start_interview_simulation():
    try:
        data = request.get_json() or {}
        job_id = data.get("job_id")
        candidate_id = data.get("candidate_id")

        if not job_id:
            return jsonify({"error": "Target job_id is required."}), 400

        job = db['jobs'].find_one({"job_id": job_id})
        if not job:
            return jsonify({"error": f"Target job posting '{job_id}' not found."}), 404

        job_title = job.get('job_title', 'Role')
        company_name = job.get('company_name', 'Company')
        job_skills = ", ".join(job.get('skills', [])) if job.get('skills') else "General Competencies"

        cand = None
        if candidate_id and candidate_id != "normal" and ObjectId.is_valid(candidate_id):
            cand = db['candidates'].find_one({"_id": ObjectId(candidate_id)})

        if cand:
            cand_name = cand.get('name', 'Applicant')
            prompt = f"""
            You are an AI Technical Interviewer conducting a mock interview for {cand_name} for the position of '{job_title}' at '{company_name}'.
            Candidate Profile Skills: {', '.join(cand.get('skills', []))}
            Candidate Summary: {cand.get('experience', 'N/A')}
            Job Required Skills: {job_skills}

            Welcome the candidate warmly and ask the FIRST technical verification question.
            """
        else:
            cand_name = "Applicant"
            prompt = f"""
            You are an AI Technical Interviewer conducting a mock interview for the position of '{job_title}' at '{company_name}'.
            Job Required Skills: {job_skills}

            Welcome the applicant and ask the FIRST technical question based on the role requirements.
            """

        response = client.models.generate_content(model=DEFAULT_MODEL, contents=prompt)
        return jsonify({
            "candidate_name": cand_name,
            "job_title": job_title,
            "company_name": company_name,
            "opening_message": response.text.strip()
        }), 200

    except Exception as e:
        err_msg = str(e)
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
            return jsonify({"error": "Gemini API quota exceeded. Please wait 15 seconds before retrying."}), 429
        return jsonify({"error": f"Failed to start simulation: {err_msg}"}), 500


@app.route('/api/candidates/<candidate_id>/status', methods=['PATCH'])
@require_recruiter_or_admin
def update_candidate_status(candidate_id):
    try:
        if not ObjectId.is_valid(candidate_id):
            return jsonify({"error": "Invalid Candidate ID format."}), 400

        data = request.get_json() or {}
        new_status = data.get("status", "Applied")
        notes = data.get("notes", "")

        valid_statuses = {"Applied", "Screening", "Interview", "Selected", "Rejected"}
        if new_status not in valid_statuses:
            return jsonify({"error": f"Invalid status. Choose from: {sorted(list(valid_statuses))}"}), 400

        update_fields = {"status": new_status, "updated_at": datetime.now(timezone.utc)}
        if notes:
            update_fields["recruiter_notes"] = notes

        result = db['candidates'].update_one({"_id": ObjectId(candidate_id)}, {"$set": update_fields})
        if result.matched_count == 0:
            return jsonify({"error": "Candidate not found."}), 404

        return jsonify({"message": f"Candidate status updated to '{new_status}'."}), 200
    except Exception as e:
        return jsonify({"error": f"Failed to update candidate status: {str(e)}"}), 500


@app.route('/api/candidates/<candidate_id>/schedule', methods=['POST'])
@require_recruiter_or_admin
def schedule_interview(candidate_id):
    try:
        if not ObjectId.is_valid(candidate_id):
            return jsonify({"error": "Invalid Candidate ID format."}), 400

        data = request.get_json() or {}
        date_str = data.get("date")
        time_str = data.get("time")

        if not date_str or not time_str:
            return jsonify({"error": "Both 'date' and 'time' parameters are required."}), 400

        result = db['candidates'].update_one(
            {"_id": ObjectId(candidate_id)},
            {"$set": {
                "interview_schedule": f"{date_str} {time_str}",
                "status": "Interview",
                "updated_at": datetime.now(timezone.utc)
            }}
        )
        if result.matched_count == 0:
            return jsonify({"error": "Candidate not found."}), 404

        return jsonify({"message": "Interview successfully scheduled."}), 200
    except Exception as e:
        return jsonify({"error": f"Failed to schedule interview: {str(e)}"}), 500


@app.route('/api/interview/chat', methods=['POST'])
def interview_chat():
    try:
        data = request.get_json() or {}
        user_message = data.get("message", "").strip()
        chat_history = data.get("history", [])

        if not user_message:
            return jsonify({"error": "Empty message provided."}), 400

        system_instruction = (
            "You are an AI Interviewer conducting a realistic mock technical interview. "
            "Keep responses concise, evaluate candidate answers constructively, and ask relevant follow-up questions."
        )
        full_prompt = f"{system_instruction}\n\nChat History: {chat_history}\nCandidate Response: {user_message}\nAI Interviewer:"

        response = client.models.generate_content(model=DEFAULT_MODEL, contents=full_prompt)
        return jsonify({"reply": response.text.strip()}), 200

    except Exception as e:
        err_msg = str(e)
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
            return jsonify({"error": "Gemini API quota exceeded. Please wait 15 seconds before retrying."}), 429
        return jsonify({"error": f"Interview simulator error: {err_msg}"}), 500


@app.route('/api/interview/evaluate', methods=['POST'])
def evaluate_interview_response():
    try:
        data = request.get_json() or {}
        question = data.get("question", "")
        candidate_response = data.get("response", "")

        if not candidate_response.strip():
            return jsonify({"error": "Candidate response cannot be empty."}), 400

        prompt = f"""
        Act as an AI Interview Auditor. Evaluate this candidate response:
        Question: {question}
        Response: {candidate_response}
        """
        result = run_genai_structured(prompt, InterviewFeedback, temperature=0.2)
        return jsonify(result), 200

    except Exception as e:
        err_msg = str(e)
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
            return jsonify({"error": "Gemini API quota exceeded. Please wait 15 seconds before retrying."}), 429
        return jsonify({"error": f"Failed to evaluate answer: {err_msg}"}), 500


@app.route('/api/interview/report', methods=['POST'])
def generate_interview_report():
    try:
        data = request.get_json() or {}
        history = data.get("history", "")
        candidate_id = data.get("candidate_id")

        if not history:
            return jsonify({"error": "Simulation transcript history is required."}), 400

        prompt = f"""
        Act as a Senior AI Recruiter. Compile a structured final performance report for this transcript:
        Transcript:
        {history}
        """
        result = run_genai_structured(prompt, InterviewFinalReport, temperature=0.2)

        # If candidate ID is provided, automatically update candidate scores & assessment
        if candidate_id and ObjectId.is_valid(candidate_id):
            overall_score = result.get("overall_score", 0)
            db['candidates'].update_one(
                {"_id": ObjectId(candidate_id)},
                {"$set": {
                    "interview_report": result,
                    "interview_score": overall_score,
                    "hiring_score": overall_score,
                    "updated_at": datetime.now(timezone.utc)
                }}
            )

        return jsonify(result), 200

    except Exception as e:
        err_msg = str(e)
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
            return jsonify({"error": "Gemini API quota exceeded. Please wait 15 seconds before retrying."}), 429
        return jsonify({"error": f"Failed to generate report: {err_msg}"}), 500


@app.route('/api/voice/evaluate', methods=['POST'])
def evaluate_voice_submission():
    try:
        data = request.get_json() or {}
        question = data.get("question", "")
        transcript = data.get("transcript", "").strip()

        if not transcript:
            return jsonify({"error": "No spoken transcript provided."}), 400

        prompt = f"""
        Act as an AI Recruiter auditing a spoken screening interview response:
        Question: {question}
        Spoken Transcript: {transcript}
        """
        result = run_genai_structured(prompt, VoiceEvaluation, temperature=0.2)
        return jsonify({"evaluation": result, "status": "success"}), 200

    except Exception as e:
        err_msg = str(e)
        if "429" in err_msg or "RESOURCE_EXHAUSTED" in err_msg:
            return jsonify({"error": "Gemini API quota exceeded. Please wait 15 seconds before retrying."}), 429
        return jsonify({"error": f"Voice evaluation failed: {err_msg}"}), 500

# ==============================================================================
# SERVER RUNNER
# ==============================================================================

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=False)