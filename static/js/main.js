document.addEventListener("DOMContentLoaded", () => {
    // =========================================================================
    // 1. STATE & DOM SELECTORS
    // =========================================================================
    let currentUser = null;
    let cachedCandidates = [];
    let fetchedJobsCache = [];
    let currentEditJobId = null;

    let currentRankedData = [];
    let activeFilteredData = [];
    let currentJobTitle = "Job_Leaderboard";
    let activeFilter = "all";

    // Nav elements
    const navUpload = document.getElementById("nav-upload");
    const navCandidates = document.getElementById("nav-candidates");
    const navJobs = document.getElementById("nav-jobs");
    const navInterview = document.getElementById("nav-interview");
    const navAnalytics = document.getElementById("nav-analytics");

    // Views
    const uploadView = document.getElementById("uploadView");
    const candidatesView = document.getElementById("candidatesView");
    const jobsView = document.getElementById("jobsView");
    const interviewView = document.getElementById("interviewView");
    const analyticsView = document.getElementById("analyticsView");

    // Tables & Data Panels
    const recentTableBody = document.getElementById("candidateTableBody");
    const dbTableBody = document.getElementById("allCandidatesTableBody");
    const activeJobsTableBody = document.getElementById("activeJobsTableBody");
    const profilePanel = document.getElementById("profileData");
    const fileInput = document.getElementById("fileInput");
    const fileInfo = document.getElementById("fileInfo");

    // Job Form Elements
    const jobForm = document.getElementById("jobEntryForm");
    const statusMessage = document.getElementById("statusMessage");
    const btnPublishJob = document.getElementById("btnPublishJob");
    const btnUpdateJob = document.getElementById("btnUpdateJob");
    const btnCancelUpdate = document.getElementById("btnCancelUpdate");
    const formActionTitle = document.getElementById("formActionTitle");

    // Modals
    const evaluationModal = document.getElementById("evaluationModal");
    const bulkLeaderboardModal = document.getElementById("bulkLeaderboardModal");
    const scheduleModal = document.getElementById("scheduleModal");
    const statusModal = document.getElementById("statusModal");

    // =========================================================================
    // 2. HELPER UTILITIES
    // =========================================================================
    function escapeHtml(str) {
        if (!str) return "";
        return String(str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    function getScoreBadgeStyle(score) {
        const val = Number(score) || 0;
        if (val >= 80) return { bg: "#edfdf4", text: "#166534", border: "#bbf7d0" };
        if (val >= 50) return { bg: "#fffbeb", text: "#92400e", border: "#fef3c7" };
        return { bg: "#fef2f2", text: "#991b1b", border: "#fee2e2" };
    }

    function switchView(activeNav, activeView) {
        [navUpload, navCandidates, navJobs, navInterview, navAnalytics].forEach((nav) => {
            if (nav) nav.classList.remove("active");
        });
        [uploadView, candidatesView, jobsView, interviewView, analyticsView].forEach((view) => {
            if (view) view.style.display = "none";
        });

        if (activeNav) activeNav.classList.add("active");
        if (activeView) activeView.style.display = "block";
    }

    function renderSkillBadges(skillsArray, elementId, hexColor) {
        const container = document.getElementById(elementId);
        if (!container) return;
        if (!skillsArray || skillsArray.length === 0) {
            container.innerHTML = `<span style="font-size: 13px; color:#94a3b8; font-style: italic;">None identified</span>`;
            return;
        }
        container.innerHTML = "";
        skillsArray.forEach((skill) => {
            const span = document.createElement("span");
            span.style.cssText = `background: ${hexColor}; color: white; padding: 4px 10px; border-radius: 20px; font-size: 12px; text-transform: capitalize; font-weight: 500;`;
            span.textContent = skill;
            container.appendChild(span);
        });
    }

    // =========================================================================
    // 3. AUTH & WORKSPACE ROLE CONFIGURATION
    // =========================================================================
    function applyRoleWorkspace(user) {
        const badgeRole = document.getElementById("badgeRole");
        const badgeUserName = document.getElementById("badgeUserName");
        const adminJobFormCard = document.getElementById("adminJobFormCard") || document.querySelector(".job-form-card");
        const jobAdminColHeader = document.getElementById("jobAdminColHeader");
        const adminCandidateSelectContainer = document.getElementById("adminCandidateSelectContainer");
        const adminAssistCandidateContainer = document.getElementById("adminAssistCandidateContainer");

        if (user.role === "candidate") {
            if (badgeRole) {
                badgeRole.className = "role-indicator role-candidate";
                badgeRole.textContent = "Candidate";
            }
            if (badgeUserName) {
                badgeUserName.textContent = user.name || user.email || "Candidate";
            }

            if (navUpload) navUpload.style.display = "block";
            if (navCandidates) navCandidates.style.display = "none";
            if (navAnalytics) navAnalytics.style.display = "none";
            if (adminJobFormCard) adminJobFormCard.style.display = "none";
            if (jobAdminColHeader) jobAdminColHeader.style.display = "none";
            if (adminCandidateSelectContainer) adminCandidateSelectContainer.style.display = "none";
            if (adminAssistCandidateContainer) adminAssistCandidateContainer.style.display = "none";

            const upTitle = document.getElementById("uploadViewTitle");
            const recTitle = document.getElementById("recentTableTitle");
            const jTitle = document.getElementById("jobsHeaderTitle");
            const jSub = document.getElementById("jobsHeaderSubtitle");
            if (upTitle) upTitle.textContent = "Personal Resume & ATS Score Analyzer";
            if (recTitle) recTitle.textContent = "My Submission History";
            if (jTitle) jTitle.textContent = "Explore Available Job Openings";
            if (jSub) jSub.textContent = "Discover active positions and run skill-match simulations.";

            const intTitle = document.getElementById("interviewHeaderTitle");
            const intSub = document.getElementById("interviewHeaderSub");
            const qTitle = document.getElementById("questionGenTitle");
            const atsTitle = document.getElementById("atsCardTitle");
            const launchTitle = document.getElementById("launcherHeaderTitle");
            const launchSub = document.getElementById("launcherSubtitle");

            if (intTitle) intTitle.textContent = "Candidate Mock Interview Practice";
            if (intSub) intSub.textContent = "Practice role-specific interview questions and simulate technical interviews.";
            if (qTitle) qTitle.textContent = "❓ Practice Interview Question Generator";
            if (atsTitle) atsTitle.textContent = "My Application Status";
            if (launchTitle) launchTitle.textContent = "⚡ Launch My AI Mock Interview";
            if (launchSub) launchSub.textContent = "Select a position to begin your personalized technical practice session.";

            navUpload?.click();
        } else {
            const isAdmin = user.role === "admin";
            if (badgeRole) {
                badgeRole.className = isAdmin ? "role-indicator role-admin" : "role-indicator role-recruiter";
                badgeRole.textContent = isAdmin ? "Administrator" : `Recruiter (${user.company || "Recruiter"})`;
            }
            if (badgeUserName) {
                badgeUserName.textContent = user.name || (isAdmin ? "Super Admin" : user.email);
            }

            if (navUpload) navUpload.style.display = "none";
            if (uploadView) uploadView.style.display = "none";

            if (navCandidates) navCandidates.style.display = "block";
            if (navAnalytics) navAnalytics.style.display = "block";
            if (adminJobFormCard) adminJobFormCard.style.display = "block";
            if (jobAdminColHeader) jobAdminColHeader.style.display = "table-cell";
            if (adminCandidateSelectContainer) adminCandidateSelectContainer.style.display = "block";
            if (adminAssistCandidateContainer) adminAssistCandidateContainer.style.display = "block";

            const intTitle = document.getElementById("interviewHeaderTitle");
            const intSub = document.getElementById("interviewHeaderSub");
            const qTitle = document.getElementById("questionGenTitle");
            const atsTitle = document.getElementById("atsCardTitle");
            const launchTitle = document.getElementById("launcherHeaderTitle");
            const launchSub = document.getElementById("launcherSubtitle");

            if (intTitle) intTitle.textContent = "Candidate Screening & Assessment Console";
            if (intSub) intSub.textContent = "Generate targeted interview questions, schedule interviews, and evaluate candidate simulations.";
            if (qTitle) qTitle.textContent = "❓ AI Screening Question Generator";
            if (atsTitle) atsTitle.textContent = "Candidate Pipeline Tracker";
            if (launchTitle) launchTitle.textContent = "⚡ Launch Candidate Screening Simulation";
            if (launchSub) launchSub.textContent = "Select a candidate profile and target opening to assess domain depth and articulation.";

            const adminKeyContainer = document.getElementById("adminKeyContainer");
            const jobSecretKey = document.getElementById("jobSecretKey");
            if (!isAdmin && adminKeyContainer) {
                adminKeyContainer.style.display = "none";
                if (jobSecretKey) jobSecretKey.required = false;
            }

            navCandidates?.click();
        }
    }

    async function initSession() {
        try {
            const res = await fetch("/api/auth/current-user");
            const data = await res.json();
            if (data.authenticated) {
                currentUser = data.user;
                applyRoleWorkspace(currentUser);
            } else {
                window.location.href = "/";
            }
        } catch {
            window.location.href = "/";
        }
    }

    initSession();

    document.getElementById("btnLogout")?.addEventListener("click", async () => {
        await fetch("/api/auth/logout", { method: "POST" });
        window.location.href = "/";
    });

    // =========================================================================
    // 4. DATA LOADERS
    // =========================================================================
    function updateRecentRoster(data) {
        if (!recentTableBody) return;
        recentTableBody.innerHTML = "";

        if (!data || data.length === 0) {
            recentTableBody.innerHTML = `<tr><td colspan="4" style="text-align:center;">No recent candidate submissions recorded.</td></tr>`;
            return;
        }

        const rows = data.slice(0, 5).map((candidate) => {
            const skillsBadges = Array.isArray(candidate.skills) && candidate.skills.length > 0
                ? candidate.skills.map((s) => `<span class="skill-tag" style="background: #e1f5fe; color: #0288d1; padding: 2px 6px; border-radius: 4px; font-size: 11px; margin-right: 4px; display: inline-block; text-transform: capitalize;">${escapeHtml(s)}</span>`).join("")
                : "None";

            const colors = getScoreBadgeStyle(candidate.ats_score);

            return `
                <tr>
                    <td><strong>${escapeHtml(candidate.name) || "Unknown"}</strong></td>
                    <td>${escapeHtml(candidate.email) || "Not found"}</td>
                    <td>
                        <span style="background: ${colors.bg}; color: ${colors.text}; border: 1px solid ${colors.border}; padding: 3px 8px; border-radius: 6px; font-weight: bold; font-size: 12px; display: inline-block;">
                            ${Number(candidate.ats_score) || 0}%
                        </span>
                    </td>
                    <td>${skillsBadges}</td>
                </tr>
            `;
        }).join("");

        recentTableBody.innerHTML = rows;
    }

    async function loadCandidatesData(targetTable, isFullView = false) {
        if (!targetTable) return;
        targetTable.innerHTML = `<tr><td colspan="${isFullView ? 5 : 4}" style="text-align:center;">Querying database records...</td></tr>`;

        try {
            const res = await fetch("/candidates");
            if (!res.ok) throw new Error("Failed to fetch candidate records.");
            const data = await res.json();
            
            targetTable.innerHTML = "";
            cachedCandidates = data || [];

            if (currentUser && currentUser.role === "candidate" && cachedCandidates.length > 0) {
                currentUser.id = cachedCandidates[0]._id;
            }

            if (!data || data.length === 0) {
                targetTable.innerHTML = `<tr><td colspan="${isFullView ? 5 : 4}" style="text-align:center;">No candidates found in records.</td></tr>`;
                return;
            }

            if (isFullView) {
                const rows = data.map((candidate) => {
                    const skillsContent = Array.isArray(candidate.skills) && candidate.skills.length > 0
                        ? candidate.skills.map((s) => `<span class="skill-tag" style="background: #e1f5fe; color: #0288d1; padding: 2px 6px; border-radius: 4px; font-size: 11px; margin-right: 4px; display: inline-block; text-transform: capitalize;">${escapeHtml(s)}</span>`).join("")
                        : "None";

                    const colors = getScoreBadgeStyle(candidate.ats_score);

                    return `
                        <tr>
                            <td><strong>${escapeHtml(candidate.name) || "Unknown"}</strong></td>
                            <td>${escapeHtml(candidate.email) || "Not found"}</td>
                            <td style="vertical-align: top;">
                                <span style="background: ${colors.bg}; color: ${colors.text}; border: 1px solid ${colors.border}; padding: 3px 8px; border-radius: 6px; font-weight: bold; font-size: 12px; display: inline-block; margin-bottom: 4px;">
                                    ${Number(candidate.ats_score) || 0}%
                                </span>
                                <small style="color: #64748b; display: block; line-height: 1.3; max-width: 220px; font-size: 11px;">
                                    ${escapeHtml(candidate.ats_breakdown) || "No breakdown description."}
                                </small>
                            </td>
                            <td>${skillsContent}</td>
                            <td>${escapeHtml(candidate.experience) || "No summary"}</td>
                        </tr>
                    `;
                }).join("");
                targetTable.innerHTML = rows;
            } else {
                updateRecentRoster(data);
            }
        } catch (err) {
            targetTable.innerHTML = `<tr><td colspan="${isFullView ? 5 : 4}" style="text-align:center; color:#ef4444;">${escapeHtml(err.message)}</td></tr>`;
        }
    }

    async function loadJobsData() {
        if (!activeJobsTableBody) return;
        activeJobsTableBody.innerHTML = `<tr><td colspan="6" style="text-align:center;">Loading active openings...</td></tr>`;

        try {
            const res = await fetch("/api/jobs");
            const jobs = await res.json();
            activeJobsTableBody.innerHTML = "";
            fetchedJobsCache = jobs || [];

            if (!jobs || jobs.length === 0) {
                activeJobsTableBody.innerHTML = `<tr><td colspan="6" style="text-align:center;">No active vacancies configured.</td></tr>`;
                return;
            }

            const isStaff = currentUser && (currentUser.role === "recruiter" || currentUser.role === "admin");

            const rows = jobs.map((job) => {
                const skillsDisplay = Array.isArray(job.skills) ? escapeHtml(job.skills.join(", ")) : "None";

                let matchActionControls = "";
                if (isStaff) {
                    let dropdownOptions = `<option value="">-- Choose Candidate --</option>`;
                    cachedCandidates.forEach((cand) => {
                        dropdownOptions += `<option value="${escapeHtml(cand._id)}">${escapeHtml(cand.name)}</option>`;
                    });
                    matchActionControls = `
                        <div style="display: flex; gap: 5px; align-items: center;">
                            <select class="candidate-select" data-job-id="${escapeHtml(job.job_id)}" style="padding: 4px 8px; border-radius: 4px; border: 1px solid #ccc; font-size: 13px;">
                                ${dropdownOptions}
                            </select>
                            <button class="btn-primary evaluate-btn" style="padding: 4px 10px; font-size: 12px; cursor: pointer;">Evaluate</button>
                            <button class="rank-all-btn" data-job-id="${escapeHtml(job.job_id)}" style="background: #10b981; color: white; border: none; padding: 5px 10px; border-radius: 4px; font-size: 12px; cursor: pointer; font-weight: 600;">Rank All</button>
                        </div>
                    `;
                } else {
                    matchActionControls = `
                        <button class="btn-primary candidate-check-fit-btn" data-job-id="${escapeHtml(job.job_id)}" style="padding: 4px 12px; font-size: 12px; cursor: pointer;">Check My Fit</button>
                    `;
                }

                const adminActionButtons = isStaff
                    ? `
                        <td>
                            <div style="display: flex; gap: 6px;">
                                <button class="edit-job-btn" data-job-id="${escapeHtml(job.job_id)}" style="background: #e2e8f0; border: none; padding: 6px 12px; border-radius: 4px; cursor: pointer; font-size: 13px; color: #334155;">Modify</button>
                                <button class="delete-job-btn" data-job-id="${escapeHtml(job.job_id)}" style="background: #fee2e2; border: none; padding: 6px 12px; border-radius: 4px; cursor: pointer; font-size: 13px; color: #991b1b; font-weight: 500;">Remove</button>
                            </div>
                        </td>
                    `
                    : "";

                return `
                    <tr>
                        <td><code>${escapeHtml(job.job_id)}</code></td>
                        <td><strong>${escapeHtml(job.job_title)}</strong></td>
                        <td>${escapeHtml(job.company_name)}</td>
                        <td style="font-size: 13px; text-transform: capitalize;">${skillsDisplay}</td>
                        <td>${matchActionControls}</td>
                        ${adminActionButtons}
                    </tr>
                `;
            }).join("");

            activeJobsTableBody.innerHTML = rows;
        } catch {
            activeJobsTableBody.innerHTML = `<tr><td colspan="6" style="text-align:center; color:#ef4444;">Failed to pull positions.</td></tr>`;
        }
    }

    // Event delegation for jobs table
    activeJobsTableBody?.addEventListener("click", (e) => {
        const target = e.target;
        if (target.classList.contains("evaluate-btn")) {
            const container = target.parentElement;
            const selectEl = container.querySelector(".candidate-select");
            const candidateId = selectEl?.value;
            const jobId = selectEl?.getAttribute("data-job-id");

            if (!candidateId) {
                alert("Please choose a candidate first.");
                return;
            }
            triggerSkillComparison(candidateId, jobId);
        } else if (target.classList.contains("candidate-check-fit-btn")) {
            const jobId = target.getAttribute("data-job-id");
            const candId = currentUser?.id || cachedCandidates[0]?._id;
            if (candId) {
                triggerSkillComparison(candId, jobId);
            } else {
                alert("Please upload your resume in the Resume Upload tab first to check your fit.");
            }
        } else if (target.classList.contains("rank-all-btn")) {
            triggerBulkRanking(target.getAttribute("data-job-id"));
        } else if (target.classList.contains("edit-job-btn")) {
            const targetJob = fetchedJobsCache.find((j) => j.job_id === target.getAttribute("data-job-id"));
            if (targetJob) enableJobUpdateMode(targetJob);
        } else if (target.classList.contains("delete-job-btn")) {
            triggerJobDeletion(target.getAttribute("data-job-id"));
        }
    });

    async function loadAnalyticsData() {
        try {
            const res = await fetch("/api/analytics");
            if (!res.ok) throw new Error("Unauthorized or server error compiling analytics.");
            const data = await res.json();

            const totalEl = document.getElementById("analytics-total");
            const avgEl = document.getElementById("analytics-average");
            if (totalEl) totalEl.textContent = data.total_resumes;
            if (avgEl) avgEl.textContent = `${data.average_ats}%`;

            const fallbackTotal = data.total_resumes || 1;
            const topPct = ((data.score_distribution.top_choice / fallbackTotal) * 100).toFixed(1);
            const fitPct = ((data.score_distribution.good_fit / fallbackTotal) * 100).toFixed(1);
            const revPct = ((data.score_distribution.review_needed / fallbackTotal) * 100).toFixed(1);

            const topBadge = document.getElementById("dist-top-badge");
            const fitBadge = document.getElementById("dist-fit-badge");
            const revBadge = document.getElementById("dist-review-badge");

            if (topBadge) topBadge.textContent = `${data.score_distribution.top_choice} profiles (${topPct}%)`;
            if (fitBadge) fitBadge.textContent = `${data.score_distribution.good_fit} profiles (${fitPct}%)`;
            if (revBadge) revBadge.textContent = `${data.score_distribution.review_needed} profiles (${revPct}%)`;
        } catch (err) {
            console.error("Analytics Error:", err);
        }
    }

    async function populateInterviewDropdowns() {
        const jobSelects = [document.getElementById("genJobSelect"), document.getElementById("assistJobSelect")];
        const candidateSelects = [document.getElementById("genCandidateSelect"), document.getElementById("assistCandidateSelect")];

        try {
            const [jobsRes, candidatesRes] = await Promise.all([
                fetch("/api/jobs"),
                fetch("/candidates")
            ]);

            const jobs = await jobsRes.json();
            const candidates = await candidatesRes.json();
            cachedCandidates = candidates || [];

            jobSelects.forEach((selectEl) => {
                if (!selectEl) return;
                selectEl.innerHTML = `<option value="">-- Choose Job Opening --</option>`;
                jobs.forEach((j) => {
                    selectEl.innerHTML += `<option value="${escapeHtml(j.job_id)}">${escapeHtml(j.job_title)} @ ${escapeHtml(j.company_name)} (${escapeHtml(j.job_id)})</option>`;
                });
            });

            candidateSelects.forEach((selectEl) => {
                if (!selectEl) return;
                selectEl.innerHTML = `<option value="normal">👤 Normal (Job Context Only - No Resume)</option>`;
                candidates.forEach((cand) => {
                    selectEl.innerHTML += `<option value="${escapeHtml(cand._id)}">${escapeHtml(cand.name) || "Unknown"} (${escapeHtml(cand.email) || "No email"})</option>`;
                });
            });
        } catch (err) {
            console.error("Error populating dropdowns:", err);
        }
    }

    // =========================================================================
    // 5. NAVIGATION ROUTING
    // =========================================================================
    navUpload?.addEventListener("click", (e) => {
        e.preventDefault();
        switchView(navUpload, uploadView);
        loadCandidatesData(recentTableBody, false);
    });

    navCandidates?.addEventListener("click", (e) => {
        e.preventDefault();
        switchView(navCandidates, candidatesView);
        loadCandidatesData(dbTableBody, true);
    });

    navJobs?.addEventListener("click", (e) => {
        e.preventDefault();
        switchView(navJobs, jobsView);
        resetJobFormState();
        loadCandidatesData(null).then(() => loadJobsData());
    });

    navInterview?.addEventListener("click", (e) => {
        e.preventDefault();
        switchView(navInterview, interviewView);
        populateInterviewDropdowns();
        loadAtsPipeline();
    });

    navAnalytics?.addEventListener("click", (e) => {
        e.preventDefault();
        switchView(navAnalytics, analyticsView);
        loadAnalyticsData();
    });

    // =========================================================================
    // 6. RESUME UPLOAD INGESTION
    // =========================================================================
    fileInput?.addEventListener("change", (e) => {
        const file = e.target.files[0];
        if (file) {
            if (fileInfo) fileInfo.textContent = `Selected: ${file.name}`;
            uploadFile(file);
        }
    });

    async function uploadFile(file) {
        const formData = new FormData();
        formData.append("resume", file);

        if (profilePanel) {
            profilePanel.innerHTML = "<p>Processing structural entities and grading metrics...</p>";
        }

        try {
            const response = await fetch("/upload", { method: "POST", body: formData });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || "Failed to process resume.");

            if (!profilePanel) return;
            const colors = getScoreBadgeStyle(data.ats_score);

            if (currentUser && currentUser.role === "candidate") {
                currentUser.id = data._id;
            }

            profilePanel.innerHTML = `
                <div style="line-height: 1.6;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; padding-bottom: 10px; border-bottom: 1px solid #e2e8f0;">
                        <h4 style="margin:0; color:#1e293b; font-weight:600;">Extracted Metrics</h4>
                        <span style="background: ${colors.bg}; color: ${colors.text}; border: 1px solid ${colors.border}; padding: 4px 12px; border-radius: 20px; font-weight: 800; font-size: 0.85rem;">
                            ATS Score: ${Number(data.ats_score) || 0}%
                        </span>
                    </div>
                    <p><strong>Name:</strong> ${escapeHtml(data.name) || "Unknown"}</p>
                    <p><strong>Email:</strong> ${escapeHtml(data.email) || "Not found"}</p>
                    
                    <div style="background: #f8fafc; padding: 10px; border-radius: 6px; border-left: 3px solid #cbd5e1; margin: 10px 0; font-size: 13px; color: #475569;">
                        <strong>ATS Critique:</strong> <em>"${escapeHtml(data.ats_breakdown) || "No breakdown critique compiled."}"</em>
                    </div>

                    <p><strong>Experience Summary:</strong> ${escapeHtml(data.experience) || "No summary available"}</p>
                    <p><strong>Skills Identified:</strong></p>
                    <div style="display: flex; flex-wrap: wrap; gap: 5px; margin-top: 5px;">
                        ${
                            Array.isArray(data.skills) && data.skills.length > 0
                                ? data.skills.map((s) => `<span class="skill-tag" style="background: #e1f5fe; color: #0288d1; padding: 2px 8px; border-radius: 4px; font-size: 12px; text-transform: capitalize;">${escapeHtml(s)}</span>`).join(" ")
                                : "None"
                        }
                    </div>
                </div>
            `;
            loadCandidatesData(recentTableBody, false);
        } catch (error) {
            if (profilePanel) profilePanel.innerHTML = `<p style="color:red;">Error: ${escapeHtml(error.message)}</p>`;
        }
    }

    // =========================================================================
    // 7. JOB MANAGEMENT
    // =========================================================================
    function resetJobFormState() {
        currentEditJobId = null;
        const jId = document.getElementById("jobId");
        if (jId) jId.disabled = false;
        if (formActionTitle) formActionTitle.textContent = "Post a New Job";
        if (btnPublishJob) btnPublishJob.style.display = "inline-block";
        if (btnUpdateJob) btnUpdateJob.style.display = "none";
        if (btnCancelUpdate) btnCancelUpdate.style.display = "none";
        if (jobForm) jobForm.reset();
        const jobSecretKey = document.getElementById("jobSecretKey");
        if (jobSecretKey) jobSecretKey.value = "";
    }

    btnCancelUpdate?.addEventListener("click", resetJobFormState);

    function enableJobUpdateMode(job) {
        currentEditJobId = job.job_id;
        const jId = document.getElementById("jobId");
        if (jId) { jId.value = job.job_id; jId.disabled = true; }
        
        const setVal = (id, val) => { const el = document.getElementById(id); if (el) el.value = val || ""; };
        setVal("jobTitle", job.job_title);
        setVal("companyName", job.company_name);
        setVal("experience", job.experience);
        setVal("location", job.location);
        setVal("salary", job.salary);
        setVal("lastDate", job.last_date);
        setVal("jobSkills", Array.isArray(job.skills) ? job.skills.join(", ") : "");

        if (formActionTitle) formActionTitle.textContent = `Modify Job Details: ${job.job_id}`;
        if (btnPublishJob) btnPublishJob.style.display = "none";
        if (btnUpdateJob) btnUpdateJob.style.display = "inline-block";
        if (btnCancelUpdate) btnCancelUpdate.style.display = "inline-block";

        document.querySelector(".job-form-card")?.scrollIntoView({ behavior: "smooth" });
    }

    async function triggerJobDeletion(jobId) {
        let payload = {};
        if (currentUser && currentUser.role === "admin") {
            const secretKey = prompt(`Are you sure you want to remove position ${jobId}?\nPlease enter Admin Verification Key:`);
            if (secretKey === null) return;
            if (secretKey.trim() === "") {
                alert("Admin Secret Key validation is required.");
                return;
            }
            payload = { secret_key: secretKey };
        } else {
            if (!confirm(`Are you sure you want to remove position ${jobId}?`)) return;
        }

        try {
            const res = await fetch(`/api/jobs/${jobId}`, {
                method: "DELETE",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Failed to remove job.");
            alert(`Job ${jobId} successfully removed.`);
            loadJobsData();
        } catch (err) {
            alert(`Deletion Aborted: ${err.message}`);
        }
    }

    jobForm?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const rawSkills = document.getElementById("jobSkills")?.value || "";
        const cleanSkillsList = rawSkills.split(",").map((s) => s.trim()).filter(Boolean);

        const jobPayload = {
            job_id: document.getElementById("jobId")?.value.trim(),
            job_title: document.getElementById("jobTitle")?.value.trim(),
            company_name: document.getElementById("companyName")?.value.trim(),
            experience: document.getElementById("experience")?.value.trim() || "Not specified",
            location: document.getElementById("location")?.value.trim() || "Remote",
            salary: document.getElementById("salary")?.value.trim() || "Not specified",
            last_date: document.getElementById("lastDate")?.value || null,
            skills: cleanSkillsList
        };

        const jobSecretKey = document.getElementById("jobSecretKey");
        if (jobSecretKey?.value) {
            jobPayload.secret_key = jobSecretKey.value;
        }

        const targetUrl = currentEditJobId ? `/api/jobs/${currentEditJobId}` : "/api/jobs";
        const requestMethod = currentEditJobId ? "PUT" : "POST";

        if (statusMessage) {
            statusMessage.style.color = "#2563eb";
            statusMessage.textContent = "Processing records update...";
        }

        try {
            const res = await fetch(targetUrl, {
                method: requestMethod,
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(jobPayload)
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Error saving job listing.");

            if (statusMessage) {
                statusMessage.style.color = "#166534";
                statusMessage.textContent = currentEditJobId ? "Job details updated successfully!" : "Job posting created successfully!";
            }
            resetJobFormState();
            loadJobsData();
        } catch (err) {
            if (statusMessage) {
                statusMessage.style.color = "#ef4444";
                statusMessage.textContent = err.message;
            }
        }
    });

    // =========================================================================
    // 8. EVALUATION & LEADERBOARD
    // =========================================================================
    async function triggerSkillComparison(candidateId, jobId) {
        if (!evaluationModal) return;
        evaluationModal.style.display = "flex";

        document.getElementById("eval-candidate-name").textContent = "Analyzing matrices...";
        document.getElementById("eval-job-title").textContent = "";
        document.getElementById("eval-score").textContent = "--";
        document.getElementById("matching-badges").innerHTML = "";
        document.getElementById("missing-badges").innerHTML = "";
        document.getElementById("additional-badges").innerHTML = "";

        try {
            const res = await fetch(`/api/compare/${candidateId}/${jobId}`);
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Comparison fault.");

            document.getElementById("eval-candidate-name").textContent = data.candidate_name;
            document.getElementById("eval-job-title").textContent = `${data.job_title} @ ${data.company_name}`;
            document.getElementById("eval-score").textContent = data.alignment_percentage;

            renderSkillBadges(data.matching_skills, "matching-badges", "#10b981");
            renderSkillBadges(data.missing_skills, "missing-badges", "#ef4444");
            renderSkillBadges(data.additional_skills, "additional-badges", "#3b82f6");
        } catch (err) {
            alert(`Evaluation Failed: ${err.message}`);
            evaluationModal.style.display = "none";
        }
    }

    async function triggerBulkRanking(jobId) {
        const tbody = document.getElementById("leaderboardTableBody");
        const filterSelect = document.getElementById("leaderboardFilterSelect");
        if (!bulkLeaderboardModal || !tbody) return;

        bulkLeaderboardModal.style.display = "flex";
        tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;">Evaluating and ranking all candidates...</td></tr>`;

        activeFilter = "all";
        if (filterSelect) filterSelect.value = "all";

        try {
            const res = await fetch(`/api/jobs/${jobId}/candidates/rank`);
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Ranking failed.");

            currentRankedData = data.candidates || [];
            activeFilteredData = [...currentRankedData];
            currentJobTitle = `${data.job_title || "Job"}_${data.company_name || "Rankings"}`.replace(/[^a-z0-9]/gi, "_");

            const lJobTitle = document.getElementById("leaderboard-job-title");
            if (lJobTitle) lJobTitle.textContent = `${data.job_title} @ ${data.company_name} (${data.total_candidates} Candidates Total)`;
            
            renderFilteredLeaderboard();
        } catch {
            tbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:red;">Failed to evaluate candidate rankings.</td></tr>`;
        }
    }

    function renderFilteredLeaderboard() {
        const tbody = document.getElementById("leaderboardTableBody");
        if (!tbody) return;

        tbody.innerHTML = "";

        activeFilteredData = currentRankedData.filter((cand) => {
            const score = Number(cand.hiring_score) || 0;
            if (activeFilter === "highly_recommended") return score >= 80;
            if (activeFilter === "recommended") return score >= 50 && score < 80;
            if (activeFilter === "not_recommended") return score < 50;
            return true;
        });

        if (activeFilteredData.length === 0) {
            tbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:#64748b;">No candidates match this filter tier.</td></tr>`;
            return;
        }

        const rows = activeFilteredData.map((cand, index) => {
            const colors = getScoreBadgeStyle(cand.hiring_score);
            const matchedSkillsTags = Array.isArray(cand.matching_skills) && cand.matching_skills.length > 0
                ? cand.matching_skills.map((s) => `<span class="skill-tag" style="background: #e0f2fe; color: #0369a1; padding: 2px 6px; border-radius: 4px; font-size: 11px;">${escapeHtml(s)}</span>`).join(" ")
                : '<em style="color:#94a3b8;">None</em>';

            return `
                <tr>
                    <td><strong>#${index + 1}</strong></td>
                    <td><strong>${escapeHtml(cand.candidate_name)}</strong></td>
                    <td>${escapeHtml(cand.email)}</td>
                    <td>
                        <span style="background: ${colors.bg}; color: ${colors.text}; border: 1px solid ${colors.border}; padding: 4px 10px; border-radius: 6px; font-weight: bold; font-size: 12px; display: inline-block;">
                            ${Number(cand.hiring_score) || 0}%
                        </span>
                    </td>
                    <td>${matchedSkillsTags}</td>
                </tr>
            `;
        }).join("");

        tbody.innerHTML = rows;
    }

    document.getElementById("leaderboardFilterSelect")?.addEventListener("change", (e) => {
        activeFilter = e.target.value;
        renderFilteredLeaderboard();
    });

    document.getElementById("downloadLeaderboardBtn")?.addEventListener("click", () => {
        if (!activeFilteredData || activeFilteredData.length === 0) {
            alert("No candidate data available in current view to export.");
            return;
        }

        let csvContent = "data:text/csv;charset=utf-8,";
        csvContent += "Rank,Candidate Name,Email,Hiring Score (%),Skill Match (%),Base ATS Score (%),Matched Skills,Missing Skills\n";

        activeFilteredData.forEach((cand, index) => {
            const rank = index + 1;
            const name = `"${(cand.candidate_name || "").replace(/"/g, '""')}"`;
            const email = `"${(cand.email || "").replace(/"/g, '""')}"`;
            const score = cand.hiring_score || 0;
            const skillMatch = cand.skill_match_percentage || 0;
            const baseAts = cand.base_ats_score || 0;
            const matchedSkills = `"${(cand.matching_skills || []).join(", ").replace(/"/g, '""')}"`;
            const missingSkills = `"${(cand.missing_skills || []).join(", ").replace(/"/g, '""')}"`;

            csvContent += `${rank},${name},${email},${score},${skillMatch},${baseAts},${matchedSkills},${missingSkills}\n`;
        });

        const encodedUri = encodeURI(csvContent);
        const link = document.createElement("a");
        link.setAttribute("href", encodedUri);
        link.setAttribute("download", `${currentJobTitle}_${activeFilter}_Candidates.csv`);
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
    });

    // =========================================================================
    // 9. INTERVIEW GENERATOR & SIMULATION SUITE
    // =========================================================================
    document.getElementById("btnGenerateQuestions")?.addEventListener("click", async () => {
        const jobSelect = document.getElementById("genJobSelect");
        const jobId = jobSelect?.value || null;
        const selectedJobTitle = jobSelect?.options[jobSelect.selectedIndex]?.text || "Software Engineer";
        const questionType = document.getElementById("genQuestionType")?.value;

        let candidateId = (currentUser && currentUser.role === "candidate")
            ? currentUser.id || null
            : document.getElementById("genCandidateSelect")?.value || null;

        const container = document.getElementById("questionsContainer");
        if (!container) return;

        if (!jobId) {
            alert("Please select a target Job Position first.");
            return;
        }

        container.innerHTML = "<p style='color: #2563eb; text-align: center;'>Reading profile & job requirements to generate tailored AI questions...</p>";

        try {
            const res = await fetch("/api/generate-questions", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    job_id: jobId,
                    job_title: selectedJobTitle,
                    question_type: questionType,
                    candidate_id: candidateId
                })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Server error.");

            container.innerHTML = "";
            if (!data.questions || data.questions.length === 0) {
                container.innerHTML = "<p style='color: red;'>No questions received from AI Engine.</p>";
                return;
            }

            container.innerHTML = data.questions.map((q, idx) => `
                <div style="background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 0.85rem; margin-bottom: 8px;">
                    <p style="margin: 0 0 6px 0; font-weight: 600; color: #1e293b; font-size: 0.9rem;"><strong>${idx + 1}.</strong> ${escapeHtml(q.question)}</p>
                    <small style="color: #64748b; font-weight: 500;">Category: ${escapeHtml(q.category)} • Level: ${escapeHtml(q.difficulty)} • ${escapeHtml(q.expected_duration)}</small>
                </div>
            `).join("");
        } catch (err) {
            container.innerHTML = `<p style='color: red;'>Failed to generate questions: ${escapeHtml(err.message)}</p>`;
        }
    });

    const btnSendChat = document.getElementById("btnSendChat");
    const chatInput = document.getElementById("chatInput");

    async function sendChatMessage() {
        const history = document.getElementById("chatHistory");
        if (!chatInput || !history) return;

        const message = chatInput.value.trim();
        if (!message) return;

        history.innerHTML += `<div style="background: #007bff; color: white; padding: 8px 12px; border-radius: 8px; align-self: flex-end; max-width: 85%; margin-left: auto; font-size: 0.9rem;">${escapeHtml(message)}</div>`;
        chatInput.value = "";
        history.scrollTop = history.scrollHeight;

        try {
            const res = await fetch("/api/interview/chat", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ message })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Simulation error.");

            history.innerHTML += `<div style="background: #ffffff; padding: 10px 14px; border-radius: 8px; border: 1px solid #e2e8f0; max-width: 85%; font-size: 0.9rem; line-height: 1.4;">${escapeHtml(data.reply)}</div>`;
        } catch (err) {
            history.innerHTML += `<div style="background: #fef2f2; color: #991b1b; padding: 10px 14px; border-radius: 8px; border: 1px solid #fee2e2; max-width: 85%; font-size: 0.85rem; font-weight: 500;">⚠️ ${escapeHtml(err.message)}</div>`;
        } finally {
            history.scrollTop = history.scrollHeight;
        }
    }

    btnSendChat?.addEventListener("click", sendChatMessage);
    chatInput?.addEventListener("keypress", (e) => {
        if (e.key === "Enter") sendChatMessage();
    });

    // Voice recognition
    const btnVoiceMic = document.getElementById("btnVoiceMic");
    if (btnVoiceMic) {
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (SpeechRecognition) {
            const recognition = new SpeechRecognition();
            recognition.continuous = false;
            recognition.interimResults = false;

            recognition.onstart = () => { btnVoiceMic.style.background = "#ef4444"; };
            recognition.onend = () => { btnVoiceMic.style.background = "#e2e8f0"; };
            recognition.onresult = (e) => {
                const transcript = e.results[0][0].transcript;
                if (chatInput) chatInput.value = transcript;
            };

            btnVoiceMic.addEventListener("click", () => recognition.start());
        } else {
            btnVoiceMic.style.display = "none";
        }
    }

    document.getElementById("btnDownloadReport")?.addEventListener("click", async () => {
        const historyText = document.getElementById("chatHistory")?.innerText || "";
        try {
            const res = await fetch("/api/interview/report", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ history: historyText })
            });
            const data = await res.json();
            const reportContent = typeof data.report === "object" ? JSON.stringify(data.report, null, 2) : data.report;
            const blob = new Blob([reportContent], { type: "text/plain" });
            const link = document.createElement("a");
            link.href = URL.createObjectURL(blob);
            link.download = "Candidate_Interview_Evaluation.txt";
            link.click();
            URL.revokeObjectURL(link.href);
        } catch {
            alert("Failed to compile candidate evaluation report.");
        }
    });

    // =========================================================================
    // 10. ATS PIPELINE, MODALS & LAUNCHER
    // =========================================================================
    async function loadAtsPipeline() {
        const atsList = document.getElementById("atsPipelineList");
        if (!atsList) return;

        try {
            const res = await fetch("/candidates");
            const candidates = await res.json();
            atsList.innerHTML = "";

            if (!candidates || candidates.length === 0) {
                atsList.innerHTML = `<p style="font-size: 0.85rem; color: #64748b;">No candidate pipeline data.</p>`;
                return;
            }

            const isStaff = currentUser && (currentUser.role === "recruiter" || currentUser.role === "admin");

            atsList.innerHTML = candidates.slice(0, 5).map((cand) => {
                const status = escapeHtml(cand.status) || "Applied";
                const candId = escapeHtml(cand._id);
                const candName = escapeHtml(cand.name) || "Unknown";

                const statusControls = isStaff
                    ? `
                        <div style="display: flex; align-items: center; gap: 6px;">
                            <span class="status-badge-btn" data-cand-id="${candId}" data-current-status="${status}" style="background: #e0f2fe; color: #0369a1; padding: 3px 10px; border-radius: 12px; font-size: 0.75rem; font-weight: 600; cursor: pointer; border: 1px solid #bae6fd;" title="Click to change status">${status}</span>
                            <button class="schedule-modal-btn" data-cand-id="${candId}" style="background: #2563eb; color: white; border: none; padding: 3px 8px; border-radius: 4px; font-size: 0.7rem; cursor: pointer;">Schedule</button>
                        </div>
                    `
                    : `<span style="background: #e0f2fe; color: #0369a1; padding: 3px 10px; border-radius: 12px; font-size: 0.75rem; font-weight: 600; border: 1px solid #bae6fd;">${status}</span>`;

                return `
                    <div style="display: flex; justify-content: space-between; align-items: center; background: #f8fafc; padding: 6px 10px; border-radius: 6px; border: 1px solid #e2e8f0; margin-bottom: 6px;">
                        <strong style="font-size: 0.85rem; color: #1e293b;">${candName}</strong>
                        ${statusControls}
                    </div>
                `;
            }).join("");
        } catch (err) {
            console.error("ATS Pipeline error:", err);
        }
    }

    // Delegated click listeners for pipeline actions
    document.getElementById("atsPipelineList")?.addEventListener("click", (e) => {
        const target = e.target;
        if (target.classList.contains("status-badge-btn")) {
            const candId = target.getAttribute("data-cand-id");
            const currentStatus = target.getAttribute("data-current-status");
            openStatusModal(candId, currentStatus);
        } else if (target.classList.contains("schedule-modal-btn")) {
            const candId = target.getAttribute("data-cand-id");
            openScheduleModal(candId);
        }
    });

    function openStatusModal(candId, currentStatus) {
        if (!statusModal) return;
        const idInput = document.getElementById("statusCandidateId");
        const select = document.getElementById("statusSelect");
        const notes = document.getElementById("statusNotes");
        if (idInput) idInput.value = candId;
        if (select) select.value = currentStatus || "Applied";
        if (notes) notes.value = "";
        statusModal.style.display = "flex";
    }

    document.getElementById("btnSaveStatus")?.addEventListener("click", async () => {
        const candId = document.getElementById("statusCandidateId")?.value;
        const newStatus = document.getElementById("statusSelect")?.value;
        const notes = document.getElementById("statusNotes")?.value;

        try {
            const res = await fetch(`/api/candidates/${candId}/status`, {
                method: "PATCH",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ status: newStatus, notes })
            });
            const data = await res.json();
            alert(data.message || "Candidate status successfully updated!");
            statusModal.style.display = "none";
            loadAtsPipeline();
        } catch {
            alert("Failed to update candidate status.");
        }
    });

    function openScheduleModal(candId) {
        if (!scheduleModal) return;
        const idInput = document.getElementById("scheduleCandidateId");
        if (idInput) idInput.value = candId;
        scheduleModal.style.display = "flex";
    }

    document.getElementById("btnConfirmSchedule")?.addEventListener("click", async () => {
        const candId = document.getElementById("scheduleCandidateId")?.value;
        const date = document.getElementById("scheduleDate")?.value;
        const time = document.getElementById("scheduleTime")?.value;

        if (!date || !time) {
            alert("Please select both a date and time.");
            return;
        }

        try {
            const res = await fetch(`/api/candidates/${candId}/schedule`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ date, time })
            });
            const data = await res.json();
            alert(data.message || "Interview successfully scheduled!");
            scheduleModal.style.display = "none";
            loadAtsPipeline();
        } catch {
            alert("Failed to schedule interview.");
        }
    });

    document.getElementById("btnAssistMe")?.addEventListener("click", async () => {
        const jobId = document.getElementById("assistJobSelect")?.value;

        let candidateId = "normal";
        if (currentUser && currentUser.role === "candidate") {
            candidateId = currentUser.id || cachedCandidates[0]?._id || "normal";
        } else {
            candidateId = document.getElementById("assistCandidateSelect")?.value || "normal";
        }

        const chatHistory = document.getElementById("chatHistory");

        if (!jobId) {
            alert("Please select a target Job Position first.");
            return;
        }

        document.getElementById("aiSimulatorCard")?.scrollIntoView({ behavior: "smooth" });

        if (chatHistory) {
            chatHistory.innerHTML = `<div style="background: #ffffff; padding: 10px 14px; border-radius: 8px; border: 1px solid #e2e8f0; max-width: 85%; font-size: 0.9rem; color: #2563eb;">Initializing AI session...</div>`;
        }

        try {
            const res = await fetch("/api/interview/start-simulation", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ job_id: jobId, candidate_id: candidateId })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.error || "Server returned an error.");

            if (chatHistory) {
                chatHistory.innerHTML = `<div style="background: #ffffff; padding: 10px 14px; border-radius: 8px; border: 1px solid #e2e8f0; max-width: 85%; font-size: 0.9rem; line-height: 1.4;">${escapeHtml(data.opening_message)}</div>`;
                chatHistory.scrollTop = chatHistory.scrollHeight;
            }
        } catch (err) {
            if (chatHistory) {
                chatHistory.innerHTML = `<div style="color: red; font-size: 0.85rem;">Failed to start simulation: ${escapeHtml(err.message)}</div>`;
            }
        }
    });
});