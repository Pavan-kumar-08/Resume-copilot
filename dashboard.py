import os
import io
import json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from datetime import datetime, timezone
from bson import ObjectId
from dotenv import load_dotenv
from google import genai
from google.genai import types

# Voice-to-Text Support Component
try:
    from streamlit_mic_recorder import speech_to_text, mic_recorder
    AUDIO_RECORDER_ENABLED = True
except ImportError:
    AUDIO_RECORDER_ENABLED = False

from database.mongo_config import get_db_connection

# Load configurations
load_dotenv("hide.env")
db = get_db_connection()
candidates_col = db["candidates"]
jobs_col = db["jobs"]

client = genai.Client()

st.set_page_config(
    page_title="AI Recruitment Copilot | Milestone 4",
    layout="wide",
    page_icon="💼",
    initial_sidebar_state="expanded"
)

# Custom UI styling
st.markdown("""
<style>
    .metric-card {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 12px;
        text-align: center;
    }
    .badge-status {
        padding: 4px 10px;
        border-radius: 12px;
        font-size: 12px;
        font-weight: 600;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# CACHED DATA LOADERS & OPTIMIZATION (MODULE 4)
# -----------------------------------------------------------------------------
@st.cache_data(ttl=10)
def load_all_candidates():
    records = list(candidates_col.find().sort("_id", -1))
    for r in records:
        r["_id"] = str(r["_id"])
        r.setdefault("status", "Applied")
        r.setdefault("ats_score", 0)
        r.setdefault("hiring_score", r.get("ats_score", 0))
        r.setdefault("applied_role", r.get("target_role", "General Applicant"))
    return records

@st.cache_data(ttl=15)
def load_all_jobs():
    jobs = list(jobs_col.find().sort("created_at", -1))
    for j in jobs:
        j["_id"] = str(j["_id"])
    return jobs

# -----------------------------------------------------------------------------
# SIDEBAR NAVIGATION
# -----------------------------------------------------------------------------
st.sidebar.title("🎯 Recruitment Copilot")
st.sidebar.caption("Milestone 4 - Management & Voice Analytics Console")

active_tab = st.sidebar.radio(
    "Navigation Menu",
    [
        "📊 Dashboard Overview",
        "👥 Candidate Directory & Pipeline",
        "📈 Recruitment Analytics",
        "🎙️ Voice-Based Screening",
        "📋 Job Openings Management"
    ]
)

# -----------------------------------------------------------------------------
# VIEW 1: DASHBOARD OVERVIEW (MODULE 1)
# -----------------------------------------------------------------------------
if active_tab == "📊 Dashboard Overview":
    st.title("📊 Centralized Recruitment Overview")
    
    candidates = load_all_candidates()
    jobs = load_all_jobs()
    df = pd.DataFrame(candidates) if candidates else pd.DataFrame()

    total_cand = len(candidates)
    total_jobs = len(jobs)
    
    if not df.empty:
        shortlisted = len(df[df["status"].isin(["Screening", "Interview", "Selected"])])
        interviews = len(df[df["status"] == "Interview"])
        selected = len(df[df["status"] == "Selected"])
        rejected = len(df[df["status"] == "Rejected"])
        avg_score = round(df["hiring_score"].mean(), 1)
    else:
        shortlisted = interviews = selected = rejected = avg_score = 0

    # KPI Summary Cards
    k1, k2, k3, k4, k5, k6, k7 = st.columns(7)
    k1.metric("Total Candidates", total_cand)
    k2.metric("Active Jobs", total_jobs)
    k3.metric("Shortlisted", shortlisted)
    k4.metric("Interviews", interviews)
    k5.metric("Selected", selected)
    k6.metric("Rejected", rejected)
    k7.metric("Avg Hiring Score", f"{avg_score}%")

    st.divider()

    if not df.empty:
        col_left, col_right = st.columns(2)
        with col_left:
            st.subheader("📌 Candidate Pipeline Funnel")
            status_order = ["Applied", "Screening", "Interview", "Selected", "Rejected"]
            status_counts = df["status"].value_counts().reindex(status_order, fill_value=0).reset_index()
            status_counts.columns = ["Stage", "Count"]
            funnel_chart = px.funnel(status_counts, x="Count", y="Stage", color="Stage", color_discrete_sequence=px.colors.qualitative.Safe)
            st.plotly_chart(funnel_chart, use_container_width=True)

        with col_right:
            st.subheader("🎯 Hiring Score Distribution")
            score_hist = px.histogram(df, x="hiring_score", nbins=10, color_discrete_sequence=["#2563eb"], labels={"hiring_score": "Hiring Score (%)"})
            st.plotly_chart(score_hist, use_container_width=True)
    else:
        st.info("No candidate records available to compute metrics.")

# -----------------------------------------------------------------------------
# VIEW 2: CANDIDATE DIRECTORY & PIPELINE (MODULE 1)
# -----------------------------------------------------------------------------
elif active_tab == "👥 Candidate Directory & Pipeline":
    st.title("👥 Candidate Management & Detailed Pipeline")
    candidates = load_all_candidates()

    if not candidates:
        st.warning("No candidate records found in MongoDB cluster.")
    else:
        df = pd.DataFrame(candidates)

        # Filters and Search Controls
        f1, f2, f3 = st.columns([2, 1, 1])
        search_kw = f1.text_input("🔍 Search Candidate (Name, Email, or Skill)")
        status_filter = f2.selectbox("Filter by Stage", ["All"] + sorted(list(df["status"].unique())))
        sort_mode = f3.selectbox("Sort by Score", ["Highest Score", "Lowest Score"])

        # Filtering Logic
        if search_kw:
            def matches_search(row):
                kw = search_kw.lower()
                in_name = kw in str(row.get("name", "")).lower()
                in_email = kw in str(row.get("email", "")).lower()
                in_skills = any(kw in str(s).lower() for s in row.get("skills", [])) if isinstance(row.get("skills"), list) else False
                return in_name or in_email or in_skills
            df = df[df.apply(matches_search, axis=1)]

        if status_filter != "All":
            df = df[df["status"] == status_filter]
        
        df = df.sort_values(by="hiring_score", ascending=(sort_mode == "Lowest Score"))

        st.caption(f"Displaying {len(df)} matching candidate profiles")

        for _, cand in df.iterrows():
            score_val = cand.get('hiring_score', cand.get('ats_score', 0))
            badge_color = "#10b981" if score_val >= 80 else ("#f59e0b" if score_val >= 50 else "#ef4444")
            
            with st.expander(f"👤 {cand.get('name', 'Unknown')} — Score: {score_val}% | Stage: {cand.get('status', 'Applied')}"):
                tab_profile, tab_report, tab_status = st.tabs(["📄 Candidate Profile", "📝 Interview & Screening Report", "⚙️ Update Status & Schedule"])

                with tab_profile:
                    c1, c2 = st.columns([2, 1])
                    with c1:
                        st.markdown(f"**Full Name:** {cand.get('name', 'N/A')}")
                        st.markdown(f"**Email Address:** {cand.get('email', 'N/A')}")
                        st.markdown(f"**Experience Summary:** {cand.get('experience', 'N/A')}")
                        skills = ", ".join(cand.get("skills", [])) if isinstance(cand.get("skills"), list) else "None"
                        st.markdown(f"**Identified Skills:** {skills}")
                    with c2:
                        st.metric("Hiring Alignment", f"{score_val}%")
                        st.caption(f"**ATS Breakdown:** {cand.get('ats_breakdown', 'No breakdown recorded.')}")

                with tab_report:
                    st.subheader("Performance & Screening History")
                    if cand.get("voice_screening_evaluation"):
                        st.markdown(f"**Voice Screening Transcript:**\n> {cand.get('voice_screening_transcript', 'N/A')}")
                        st.markdown(f"**AI Screening Report:**\n{cand.get('voice_screening_evaluation')}")
                    elif cand.get("interview_report"):
                        st.markdown(cand.get("interview_report"))
                    else:
                        st.info("No voice screening or mock interview reports generated for this profile yet.")

                with tab_status:
                    stages = ["Applied", "Screening", "Interview", "Selected", "Rejected"]
                    cur_idx = stages.index(cand.get("status", "Applied")) if cand.get("status") in stages else 0
                    
                    sc1, sc2 = st.columns(2)
                    new_stage = sc1.selectbox("Pipeline Status Stage", stages, index=cur_idx, key=f"stage_select_{cand['_id']}")
                    notes_val = sc2.text_input("Recruiter Notes", value=cand.get("recruiter_notes", ""), key=f"notes_{cand['_id']}")
                    
                    sched_date = sc1.date_input("Interview Date", key=f"date_{cand['_id']}")
                    sched_time = sc2.time_input("Interview Time", key=f"time_{cand['_id']}")

                    if st.button("Save Candidate Updates", key=f"save_btn_{cand['_id']}"):
                        update_payload = {
                            "status": new_stage,
                            "recruiter_notes": notes_val,
                            "interview_schedule": f"{sched_date} {sched_time.strftime('%H:%M')}",
                            "updated_at": datetime.now(timezone.utc)
                        }
                        candidates_col.update_one({"_id": ObjectId(cand["_id"])}, {"$set": update_payload})
                        st.success(f"Candidate {cand.get('name')} successfully updated.")
                        st.cache_data.clear()
                        st.rerun()

# -----------------------------------------------------------------------------
# VIEW 3: RECRUITMENT ANALYTICS (MODULE 1)
# -----------------------------------------------------------------------------
elif active_tab == "📈 Recruitment Analytics":
    st.title("📈 Recruitment & Pipeline Analytics")
    candidates = load_all_candidates()
    jobs = load_all_jobs()

    if not candidates:
        st.info("No data available to render charts.")
    else:
        df = pd.DataFrame(candidates)

        # Row 1: Candidate Status & Selected vs Rejected
        r1_c1, r1_c2 = st.columns(2)
        with r1_c1:
            st.subheader("1. Candidate Distribution by Status")
            status_pie = px.pie(df, names="status", hole=0.4, color_discrete_sequence=px.colors.qualitative.Prism)
            st.plotly_chart(status_pie, use_container_width=True)

        with r1_c2:
            st.subheader("2. Selected vs. Rejected Candidates")
            dec_df = df[df["status"].isin(["Selected", "Rejected"])]
            if not dec_df.empty:
                dec_chart = px.pie(
                    dec_df,
                    names="status",
                    color="status",
                    color_discrete_map={"Selected": "#10b981", "Rejected": "#ef4444"}
                )
                st.plotly_chart(dec_chart, use_container_width=True)
            else:
                st.info("No candidates have been marked as 'Selected' or 'Rejected' yet.")

        # Row 2: Skill Match Distribution & Candidates by Job Role
        r2_c1, r2_c2 = st.columns(2)
        with r2_c1:
            st.subheader("3. Skill Competency Match Distribution")
            all_skills = []
            for s_list in df["skills"]:
                if isinstance(s_list, list):
                    all_skills.extend([s.title() for s in s_list if s.strip()])
            if all_skills:
                skill_counts = pd.Series(all_skills).value_counts().head(10).reset_index()
                skill_counts.columns = ["Skill", "Frequency"]
                skill_chart = px.bar(skill_counts, x="Frequency", y="Skill", orientation='h', color="Frequency", color_continuous_scale="Blues")
                st.plotly_chart(skill_chart, use_container_width=True)
            else:
                st.info("No skills data extracted.")

        with r2_c2:
            st.subheader("4. Candidates by Job Role")
            if jobs:
                job_roles = [j.get("job_title", "Untitled") for j in jobs]
                # Map candidates to job roles or use applied role
                role_counts = df["applied_role"].value_counts().reset_index()
                role_counts.columns = ["Job Role", "Count"]
                role_chart = px.bar(role_counts, x="Job Role", y="Count", color="Job Role")
                st.plotly_chart(role_chart, use_container_width=True)
            else:
                st.info("Add job openings to track role distributions.")

        # Row 3: Interview Performance & Score Gauge
        r3_c1, r3_c2 = st.columns(2)
        with r3_c1:
            st.subheader("5. Interview Performance Tiers")
            df["Performance Tier"] = pd.cut(
                df["hiring_score"],
                bins=[-1, 49, 79, 100],
                labels=["Low (<50%)", "Moderate (50-79%)", "Top Performer (80-100%)"]
            )
            tier_counts = df["Performance Tier"].value_counts().reset_index()
            tier_counts.columns = ["Tier", "Candidates"]
            tier_bar = px.bar(tier_counts, x="Tier", y="Candidates", color="Tier", color_discrete_map={
                "Low (<50%)": "#ef4444",
                "Moderate (50-79%)": "#f59e0b",
                "Top Performer (80-100%)": "#10b981"
            })
            st.plotly_chart(tier_bar, use_container_width=True)

        with r3_c2:
            st.subheader("6. Hiring Score Distribution Curve")
            box_fig = px.box(df, y="hiring_score", points="all", labels={"hiring_score": "Hiring Score (%)"}, color_discrete_sequence=["#6366f1"])
            st.plotly_chart(box_fig, use_container_width=True)

# -----------------------------------------------------------------------------
# VIEW 4: VOICE-BASED SCREENING (MODULE 2)
# -----------------------------------------------------------------------------
elif active_tab == "🎙️ Voice-Based Screening":
    st.title("🎙️ Voice-Based Candidate AI Screening")
    jobs = load_all_jobs()
    candidates = load_all_candidates()

    if not jobs:
        st.warning("Please configure active Job Vacancies first.")
    else:
        c_job, c_cand = st.columns(2)
        job_map = {f"{j['job_title']} @ {j['company_name']} ({j['job_id']})": j for j in jobs}
        selected_job_key = c_job.selectbox("Select Target Job Opening", list(job_map.keys()))
        selected_job = job_map[selected_job_key]

        cand_map = {f"{c['name']} ({c['email']})": c for c in candidates} if candidates else {}
        selected_cand_key = c_cand.selectbox("Attach Candidate Profile (Optional)", ["None"] + list(cand_map.keys()))
        selected_cand = cand_map.get(selected_cand_key)

        if "screening_question" not in st.session_state:
            st.session_state.screening_question = ""

        if st.button("Generate AI Voice Screening Question"):
            with st.spinner("Generating question aligned with job profile..."):
                skills_str = ", ".join(selected_job.get("skills", []))
                cand_context = f"Candidate Experience: {selected_cand.get('experience', '')}" if selected_cand else ""
                prompt = f"""
                You are a senior recruiter screening candidates for '{selected_job['job_title']}'.
                Required Skills: {skills_str}.
                {cand_context}
                Generate 1 concise, direct interview screening question for the candidate to answer verbally.
                """
                res = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
                st.session_state.screening_question = res.text.strip()

        if st.session_state.screening_question:
            st.info(f"**Target Question:**\n{st.session_state.screening_question}")

            st.subheader("Record or Transcribe Spoken Response")
            
            spoken_text = ""
            if AUDIO_RECORDER_ENABLED:
                st.write("🎙️ **Click to record spoken answer:**")
                rec_text = speech_to_text(language="en", use_container_width=True, just_once=True, key="live_voice_stt")
                if rec_text:
                    spoken_text = rec_text
            else:
                st.caption("Microphone recorder library not active; enter speech transcript below.")

            final_transcript = st.text_area(
                "Candidate Spoken Response Transcript:",
                value=spoken_text,
                placeholder="Spoken words will appear here, or you can type candidate answers directly...",
                height=130
            )

            if st.button("Submit & Evaluate Voice Screening"):
                if not final_transcript.strip():
                    st.warning("Please provide or record a spoken answer first.")
                else:
                    with st.spinner("Analyzing candidate speech and technical competency..."):
                        eval_prompt = f"""
                        Act as an AI Recruitment Screener. Evaluate this candidate's verbal response:
                        
                        Screening Question: {st.session_state.screening_question}
                        Spoken Response: {final_transcript}
                        
                        Provide a structured evaluation:
                        1. Accuracy & Relevance Score (0-100)
                        2. Key Strengths Demonstrated
                        3. Weaknesses / Missing Aspects
                        4. Recommendation: Advance to Interview / Further Review / Reject
                        """
                        eval_res = client.models.generate_content(model="gemini-2.5-flash", contents=eval_prompt)
                        st.subheader("📝 Screening Assessment")
                        st.markdown(eval_res.text)

                        # Save report to candidate profile if attached
                        if selected_cand:
                            candidates_col.update_one(
                                {"_id": ObjectId(selected_cand["_id"])},
                                {"$set": {
                                    "voice_screening_transcript": final_transcript,
                                    "voice_screening_evaluation": eval_res.text,
                                    "status": "Screening",
                                    "updated_at": datetime.now(timezone.utc)
                                }}
                            )
                            st.success(f"Screening report saved to {selected_cand.get('name')}'s profile.")
                            st.cache_data.clear()

# -----------------------------------------------------------------------------
# VIEW 5: JOB OPENINGS MANAGEMENT
# -----------------------------------------------------------------------------
elif active_tab == "📋 Job Openings Management":
    st.title("📋 Manage Job Vacancies")
    jobs = load_all_jobs()

    with st.form("job_create_form", clear_on_submit=True):
        st.subheader("Post New Vacancy")
        c1, c2 = st.columns(2)
        job_id = c1.text_input("Job ID*", placeholder="JOB-2026-01")
        job_title = c2.text_input("Job Title*", placeholder="Backend Developer")
        company = c1.text_input("Company Name*", placeholder="RC Tech Corp")
        location = c2.text_input("Location", placeholder="Remote / Bengaluru")
        skills = st.text_input("Required Skills* (comma-separated)", placeholder="Python, Flask, MongoDB, Docker")
        
        submitted = st.form_submit_button("Publish Position")
        if submitted:
            if not job_id or not job_title or not company:
                st.error("Please fill in all required fields.")
            else:
                cleaned_skills = [s.strip().lower() for s in skills.split(",") if s.strip()]
                jobs_col.insert_one({
                    "job_id": job_id.strip(),
                    "job_title": job_title.strip(),
                    "company_name": company.strip(),
                    "location": location.strip() or "Remote",
                    "skills": cleaned_skills,
                    "created_at": datetime.now(timezone.utc)
                })
                st.success(f"Job '{job_id}' published successfully.")
                st.cache_data.clear()
                st.rerun()

    st.subheader("Current Active Listings")
    if jobs:
        jobs_df = pd.DataFrame(jobs)[["job_id", "job_title", "company_name", "location", "skills"]]
        st.dataframe(jobs_df, use_container_width=True)
    else:
        st.info("No active vacancies configured.")