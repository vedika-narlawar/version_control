const apiRoot = "/api";
const sessionKey = "rpm_current_user";
const toastElement = document.getElementById("toast");

function saveSession(session) {
  sessionStorage.setItem(sessionKey, JSON.stringify(session));
}

function loadSession() {
  return JSON.parse(sessionStorage.getItem(sessionKey) || "null");
}

function clearSession() {
  sessionStorage.removeItem(sessionKey);
}

function showToast(message, type = "default") {
  if (!toastElement) return;
  toastElement.textContent = message;
  toastElement.className = "toast visible";
  toastElement.style.background =
    type === "error" ? "#b91c1c" : "rgba(15, 23, 42, 0.95)";
  setTimeout(() => {
    toastElement.className = "toast";
  }, 3200);
}

async function apiRequest(method, path, data) {
  try {
    const response = await fetch(`${apiRoot}${path}`, {
      method,
      headers: { "Content-Type": "application/json" },
      body: data ? JSON.stringify(data) : undefined,
    });
    const contentType = response.headers.get("content-type") || "";
    const payload = contentType.includes("application/json")
      ? await response.json()
      : {};

    if (!response.ok) {
      throw new Error(payload.error || `API error: ${response.status}`);
    }

    return payload;
  } catch (error) {
    console.error("API request error:", error);
    return { error: error.message };
  }
}

function apiPost(path, data) {
  return apiRequest("POST", path, data);
}

function apiGet(path) {
  return apiRequest("GET", path);
}

async function apiUploadDocument(file) {
  try {
    const formData = new FormData();
    formData.append("file", file);
    const response = await fetch(`${apiRoot}/upload/document`, {
      method: "POST",
      body: formData,
    });
    const payload = await response.json();
    if (!response.ok) {
      throw new Error(payload.error || `Upload failed: ${response.status}`);
    }
    return payload;
  } catch (error) {
    console.error("Document upload error:", error);
    return { error: error.message };
  }
}

function formatDate(value) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function formatDateTime(value) {
  if (!value) return "-";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function renderAuditTable(logs) {
  const container = document.getElementById("auditContainer");
  if (!container) return;

  if (!logs || logs.length === 0) {
    container.innerHTML = '<p class="small-note">No audit data available.</p>';
    return;
  }

  container.innerHTML = `
    <div class="table-wrapper">
      <table>
        <thead>
          <tr>
            <th>Time</th>
            <th>Action</th>
            <th>Paper</th>
            <th>Version</th>
            <th>By</th>
            <th>Details</th>
          </tr>
        </thead>
        <tbody>
          ${logs
            .map(
              (log) => `
                <tr>
                  <td>${escapeHtml(formatDateTime(log.timestamp))}</td>
                  <td>${escapeHtml(log.action)}</td>
                  <td>${escapeHtml(log.paperTitle || `Paper ${log.paperId}`)}</td>
                  <td>${escapeHtml(log.versionNumber ? `Version ${log.versionNumber}` : `Version ID ${log.versionId}`)}</td>
                  <td>${escapeHtml(log.userName || log.userId)}</td>
                  <td>${escapeHtml(log.details || "-")}</td>
                </tr>
              `,
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderStatusLabel(status) {
  if (!status) return "Unknown";
  const normalized = status.toLowerCase();
  if (normalized === "draft") return "Draft";
  if (normalized === "underreview") return "Under Review";
  if (normalized === "approved") return "Approved";
  if (normalized === "rejected") return "Rejected";
  if (normalized === "claimed") return "Claimed";
  if (normalized === "completed") return "Completed";
  return status;
}

function renderDocumentLinks(item, buttonLabel = "Open Document") {
  const storedPath = escapeHtml(item.contentPath || "No file path stored");
  const extension = (item.documentExtension || "").toLowerCase();
  const helperText =
    extension === ".pdf"
      ? "Preview is available in the dashboard."
      : extension === ".doc" || extension === ".docx"
        ? "DOC and DOCX files open in a new tab or download through your browser."
        : "";
  if (!item.documentUrl) {
    return `<p class="small-note">Stored path: ${storedPath}</p>`;
  }
  return `
    <div class="document-links">
      <a class="document-link" href="${item.documentUrl}" target="_blank" rel="noopener noreferrer">${escapeHtml(buttonLabel)}</a>
      <p class="small-note">Stored path: ${storedPath}</p>
      ${helperText ? `<p class="small-note">${escapeHtml(helperText)}</p>` : ""}
      ${
        item.documentAvailable
          ? ""
          : '<p class="small-note error-note">The stored file was not found inside this project yet.</p>'
      }
    </div>
  `;
}

function renderDocumentPreview(item, emptyMessage = "Document preview is unavailable for this version.") {
  if (!item.previewAvailable || !item.documentUrl) {
    return `<div class="document-preview empty-preview"><p class="small-note">${escapeHtml(emptyMessage)}</p></div>`;
  }

  return `
    <div class="document-preview">
      <iframe src="${item.documentUrl}" title="Document preview for version ${escapeHtml(item.versionNumber || item.versionId)}"></iframe>
    </div>
  `;
}

function requireRole(role) {
  const session = loadSession();
  if (!session || session.role !== role) {
    window.location = "/login.html";
    return null;
  }

  const logoutBtn = document.getElementById("logoutBtn");
  if (logoutBtn) {
    logoutBtn.addEventListener("click", () => {
      clearSession();
      window.location = "/login.html";
    });
  }

  return session;
}

function redirectToPage(role) {
  const pages = {
    Author: "/author.html",
    Reviewer: "/reviewer.html",
    Editor: "/editor.html",
    Admin: "/admin.html",
  };
  window.location = pages[role] || "/login.html";
}

async function handleLoginPage() {
  const loginForm = document.getElementById("loginForm");
  if (!loginForm) return;

  loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const email = document.getElementById("email").value.trim();
    const password = document.getElementById("password").value.trim();
    const role = document.getElementById("role").value;
    const result = await apiPost("/login", { email, password, role });

    if (result.error) {
      showToast(result.error, "error");
      return;
    }

    if (result.warning) {
      showToast(result.warning);
    }

    saveSession(result);
    redirectToPage(result.role);
  });
}

async function handleRegisterPage() {
  const registerForm = document.getElementById("registerForm");
  const roleSelector = document.getElementById("role");
  if (!registerForm || !roleSelector) return;

  const authorFields = document.getElementById("authorFields");
  const reviewerFields = document.getElementById("reviewerFields");
  const editorFields = document.getElementById("editorFields");

  const updateRoleFields = () => {
    const role = roleSelector.value;
    authorFields.classList.toggle("hidden", role !== "Author");
    reviewerFields.classList.toggle("hidden", role !== "Reviewer");
    editorFields.classList.toggle("hidden", role !== "Editor");
  };

  roleSelector.addEventListener("change", updateRoleFields);
  updateRoleFields();

  registerForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const role = roleSelector.value;
    const payload = {
      firstName: document.getElementById("firstName").value.trim(),
      lastName: document.getElementById("lastName").value.trim(),
      email: document.getElementById("email").value.trim(),
      password: document.getElementById("password").value.trim(),
      affiliation: document.getElementById("affiliation").value.trim(),
      role,
      expertiseArea:
        role === "Reviewer"
          ? document.getElementById("reviewerExpertise").value.trim()
          : document.getElementById("expertiseArea").value.trim(),
      assignedDomain: document.getElementById("assignedDomain")?.value.trim() || "",
      editorialLevel: document.getElementById("editorialLevel")?.value.trim() || "",
    };

    const result = await apiPost("/register", payload);
    if (result.error) {
      showToast(result.error, "error");
      return;
    }

    showToast("Account created successfully. Redirecting to login...");
    setTimeout(() => {
      window.location = "/login.html";
    }, 1400);
  });
}

async function handleAdminPage() {
  const session = requireRole("Admin");
  if (!session) return;

  const summaryCards = document.getElementById("summaryCards");
  const usersTable = document.getElementById("usersTable");
  const papersTable = document.getElementById("papersTable");
  const auditTable = document.getElementById("auditTable");

  function buildTable(headers, rows, rowRenderer) {
    if (!rows.length) {
      return '<p class="small-note">No records available.</p>';
    }

    return `
      <table>
        <thead>
          <tr>${headers.map((th) => `<th>${escapeHtml(th)}</th>`).join("")}</tr>
        </thead>
        <tbody>
          ${rows.map(rowRenderer).join("")}
        </tbody>
      </table>
    `;
  }

  function renderSummaryCard(title, value, subtitle) {
    return `
      <div class="card compact-card">
        <h2>${escapeHtml(title)}</h2>
        <p class="small-note">${escapeHtml(subtitle)}</p>
        <p class="metric-value">${escapeHtml(value)}</p>
      </div>
    `;
  }

  const summary = await apiGet("/admin/summary");
  const users = await apiGet("/admin/users");
  const papers = await apiGet("/admin/papers");
  const audit = await apiGet("/admin/audit");

  if (summary.error || users.error || papers.error || audit.error) {
    showToast(summary.error || users.error || papers.error || audit.error, "error");
    return;
  }

  summaryCards.innerHTML = `
    <div class="summary-grid">
      ${renderSummaryCard("Total Users", summary.totalUsers || 0, "All registered accounts")}
      ${renderSummaryCard("Papers", summary.totalPapers || 0, "Total paper submissions")}
      ${renderSummaryCard("Under Review", summary.underReview || 0, "Versions waiting for action")}
      ${renderSummaryCard("Claimed Reviews", summary.claimedAssignments || 0, "Reviewer-owned active claims")}
      ${renderSummaryCard("Reviews", summary.totalReviews || 0, "Completed review submissions")}
    </div>
  `;

  usersTable.innerHTML = buildTable(
    ["User", "Email", "Role", "Affiliation"],
    users.users || [],
    (user) => `
      <tr>
        <td>${escapeHtml(`${user.FirstName} ${user.LastName}`)}</td>
        <td>${escapeHtml(user.Email)}</td>
        <td>${escapeHtml(user.Role)}</td>
        <td>${escapeHtml(user.Affiliation || "-")}</td>
      </tr>
    `,
  );

  papersTable.innerHTML = buildTable(
    ["Paper", "Domain", "Submitted", "Last Updated", "Under Review", "Approved", "Rejected"],
    papers.papers || [],
    (paper) => `
      <tr>
        <td>${escapeHtml(paper.title)}</td>
        <td>${escapeHtml(paper.domain)}</td>
        <td>${escapeHtml(formatDate(paper.submissionDate))}</td>
        <td>${escapeHtml(formatDate(paper.lastUpdated))}</td>
        <td>${escapeHtml(paper.underReviewCount)}</td>
        <td>${escapeHtml(paper.approvedCount)}</td>
        <td>${escapeHtml(paper.rejectedCount)}</td>
      </tr>
    `,
  );

  auditTable.innerHTML = buildTable(
    ["Time", "Action", "Paper", "Version", "User", "Details"],
    audit.auditLogs || [],
    (log) => `
      <tr>
        <td>${escapeHtml(formatDateTime(log.timestamp))}</td>
        <td>${escapeHtml(log.action)}</td>
        <td>${escapeHtml(log.paperTitle || `Paper ${log.paperId}`)}</td>
        <td>${escapeHtml(log.versionNumber ? `Version ${log.versionNumber}` : `Version ID ${log.versionId}`)}</td>
        <td>${escapeHtml(log.userName)}</td>
        <td>${escapeHtml(log.details || "-")}</td>
      </tr>
    `,
  );
}

async function handleAuthorPage() {
  const session = requireRole("Author");
  if (!session) return;

  const createPaperForm = document.getElementById("createPaperForm");
  const createVersionForm = document.getElementById("createVersionForm");
  const paperSelect = document.getElementById("paperSelect");
  const papersContainer = document.getElementById("papersContainer");
  const paperSelectHint = document.getElementById("paperSelectHint");
  const paperFileInput = document.getElementById("paperPdf");
  const versionFileInput = document.getElementById("versionPdf");

  async function loadAuthorData() {
    const result = await apiGet(`/author/${session.userId}/papers`);
    if (result.error) {
      showToast(result.error, "error");
      return;
    }

    paperSelect.innerHTML = "";
    papersContainer.innerHTML = "";

    const papers = result.papers || [];
    if (!papers.length) {
      papersContainer.innerHTML = '<p class="small-note">No papers found for your account yet. Create your first paper above.</p>';
      paperSelectHint.textContent = "Create a paper first, then you can add more versions here.";
    } else {
      paperSelectHint.textContent = "Select one of your papers to create a new draft version.";
      papers.forEach((paper) => {
        const option = document.createElement("option");
        option.value = paper.paperId;
        option.textContent = paper.title;
        paperSelect.appendChild(option);

        const versions = [...(paper.versions || [])].sort(
          (left, right) => (right.versionNumber || 0) - (left.versionNumber || 0),
        );

        const versionRows = versions.length
          ? versions
              .map(
                (version) => `
                  <tr>
                    <td>${escapeHtml(`Version ${version.versionNumber || version.versionId}`)}</td>
                    <td>${escapeHtml(renderStatusLabel(version.status))}</td>
                    <td>${escapeHtml(formatDate(version.timestamp))}</td>
                    <td>${renderDocumentLinks(version, "Open Draft")}</td>
                    <td>
                      ${
                        version.reviews.length
                          ? version.reviews
                              .map(
                                (review) =>
                                  `<div class="review-snippet"><strong>${escapeHtml(review.reviewerName)}</strong> (${escapeHtml(review.rating)}/5): ${escapeHtml(review.comments)}</div>`,
                              )
                              .join("")
                          : '<span class="small-note">No reviews yet</span>'
                      }
                    </td>
                    <td>
                      ${
                        version.status === "Draft"
                          ? `<button class="inline" onclick="submitVersionForReview(${version.versionId})">Submit for Review</button>`
                          : '<span class="small-note">No action available</span>'
                      }
                    </td>
                  </tr>
                `,
              )
              .join("")
          : `
              <tr>
                <td colspan="6"><span class="small-note">No versions created yet.</span></td>
              </tr>
            `;

        const paperCard = document.createElement("div");
        paperCard.className = "card glass-card";
        paperCard.innerHTML = `
          <div class="header-row">
            <div>
              <h2>${escapeHtml(paper.title)}</h2>
              <p class="small-note">Domain: ${escapeHtml(paper.domain)} | Submitted: ${escapeHtml(formatDate(paper.submissionDate))}</p>
            </div>
          </div>
          <p>${escapeHtml(paper.abstract)}</p>
          <div class="table-wrapper">
            <table>
              <thead>
                <tr>
                  <th>Version</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Stored File</th>
                  <th>Reviews</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>${versionRows}</tbody>
            </table>
          </div>
        `;
        papersContainer.appendChild(paperCard);
      });
    }

    renderAuditTable(result.auditLogs);
  }

  createPaperForm.addEventListener("submit", async (event) => {
    event.preventDefault();

    const selectedFile = paperFileInput.files[0];
    if (!selectedFile) {
      showToast("Please upload a PDF, DOC, or DOCX file for the paper.", "error");
      return;
    }

    showToast("Uploading document...");
    const uploadResult = await apiUploadDocument(selectedFile);
    if (uploadResult.error) {
      showToast(uploadResult.error, "error");
      return;
    }

    const payload = {
      authorId: session.userId,
      title: document.getElementById("paperTitle").value.trim(),
      abstract: document.getElementById("paperAbstract").value.trim(),
      domain: document.getElementById("paperDomain").value.trim(),
      contentPath: uploadResult.contentPath,
    };

    const result = await apiPost("/author/paper", payload);
    if (result.error) {
      showToast(result.error, "error");
      return;
    }

    createPaperForm.reset();
    showToast("Paper created with an initial draft version.");
    await loadAuthorData();
  });

  createVersionForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!paperSelect.value) {
      showToast("Create a paper first before adding a new version.", "error");
      return;
    }

    const selectedFile = versionFileInput.files[0];
    if (!selectedFile) {
      showToast("Please upload the updated PDF, DOC, or DOCX file.", "error");
      return;
    }

    showToast("Uploading document...");
    const uploadResult = await apiUploadDocument(selectedFile);
    if (uploadResult.error) {
      showToast(uploadResult.error, "error");
      return;
    }

    const result = await apiPost("/author/version", {
      paperId: Number(paperSelect.value),
      contentPath: uploadResult.contentPath,
      authorId: session.userId,
    });

    if (result.error) {
      showToast(result.error, "error");
      return;
    }

    versionFileInput.value = "";
    showToast("New draft version created.");
    await loadAuthorData();
  });

  window.submitVersionForReview = async (versionId) => {
    const result = await apiPost("/author/submit", {
      versionId,
      authorId: session.userId,
    });

    if (result.error) {
      showToast(result.error, "error");
      return;
    }

    showToast("Version submitted for reviewer claim.");
    await loadAuthorData();
  };

  await loadAuthorData();
}

async function handleReviewerPage() {
  const session = requireRole("Reviewer");
  if (!session) return;

  const availableContainer = document.getElementById("availableAssignmentsContainer");
  const assignmentsContainer = document.getElementById("assignmentsContainer");

  async function loadReviewerData() {
    const [availableResult, assignedResult, auditResult] = await Promise.all([
      apiGet(`/reviewer/${session.userId}/available`),
      apiGet(`/reviewer/${session.userId}/assignments`),
      apiGet(`/reviewer/${session.userId}/audit`),
    ]);

    if (availableResult.error || assignedResult.error) {
      showToast(availableResult.error || assignedResult.error, "error");
      return;
    }

    const availableAssignments = availableResult.availableAssignments || [];
    const assignments = assignedResult.assignments || [];

    availableContainer.innerHTML = availableAssignments.length
      ? availableAssignments
          .map(
            (assignment) => `
              <div class="card review-card">
                <div class="header-row">
                  <div>
                    <h2>${escapeHtml(assignment.title)}</h2>
                    <p class="small-note">Paper ${escapeHtml(assignment.paperId)} | ${escapeHtml(assignment.domain)} | Version ${escapeHtml(assignment.versionNumber || assignment.versionId)}</p>
                  </div>
                  <button class="inline" onclick="claimReview(${assignment.versionId})">Accept Review</button>
                </div>
                <p>${escapeHtml(assignment.abstract)}</p>
                <p class="small-note">This request is available to matching reviewers. The first person to accept it becomes the assigned reviewer.</p>
                ${renderDocumentLinks(assignment, "Open Paper")}
              </div>
            `,
          )
          .join("")
      : '<p class="small-note">No matching review requests are available for your domain right now.</p>';

    assignmentsContainer.innerHTML = assignments.length
      ? assignments
          .map((assignment) => {
            const deadlineText =
              assignment.assignmentStatus === "Completed"
                ? `Completed on ${formatDate(assignment.completedAt)}`
                : assignment.daysLeft > 0
                  ? `${assignment.daysLeft} day(s) left`
                  : "Deadline passed";

            const reviewAction =
              assignment.assignmentStatus === "Claimed" && assignment.reviewCount === 0
                ? `
                    <button class="inline" onclick="toggleReviewForm(${assignment.versionId})">Write Review</button>
                  `
                : '<span class="small-note">Review already submitted</span>';

            return `
              <div class="card review-card">
                <div class="header-row">
                  <div>
                    <h2>${escapeHtml(assignment.title)}</h2>
                    <p class="small-note">Version ${escapeHtml(assignment.versionNumber || assignment.versionId)} | Status: ${escapeHtml(renderStatusLabel(assignment.assignmentStatus || assignment.status))} | ${escapeHtml(deadlineText)}</p>
                  </div>
                  <div>${reviewAction}</div>
                </div>
                <p>${escapeHtml(assignment.abstract)}</p>
                ${renderDocumentLinks(assignment, "Open Paper")}
                ${renderDocumentPreview(assignment, "Inline preview is available only for PDF files. Use Open Paper for DOC or DOCX files.")}
                <div id="review-form-${assignment.versionId}" class="review-form hidden">
                  <div class="input-group">
                    <label for="comments-${assignment.versionId}">Comments</label>
                    <textarea id="comments-${assignment.versionId}" rows="5" placeholder="Share strengths, concerns, and suggested improvements"></textarea>
                  </div>
                  <div class="input-group">
                    <label for="rating-${assignment.versionId}">Rating</label>
                    <select id="rating-${assignment.versionId}">
                      <option value="5">5 - Excellent</option>
                      <option value="4">4 - Good</option>
                      <option value="3">3 - Fair</option>
                      <option value="2">2 - Needs improvement</option>
                      <option value="1">1 - Poor</option>
                    </select>
                  </div>
                  <button onclick="submitReview(${assignment.versionId})">Submit Review</button>
                </div>
              </div>
            `;
          })
          .join("")
      : '<p class="small-note">You have not claimed any review yet.</p>';

    if (auditResult.error) {
      showToast(auditResult.error, "error");
    } else {
      renderAuditTable(auditResult.auditLogs);
    }
  }

  window.claimReview = async (versionId) => {
    const result = await apiPost("/reviewer/claim", {
      versionId,
      reviewerId: session.userId,
    });

    if (result.error) {
      showToast(result.error, "error");
      return;
    }

    showToast("Review accepted. This paper is now assigned to you.");
    await loadReviewerData();
  };

  window.toggleReviewForm = (versionId) => {
    const element = document.getElementById(`review-form-${versionId}`);
    if (element) {
      element.classList.toggle("hidden");
    }
  };

  window.submitReview = async (versionId) => {
    const comments = document.getElementById(`comments-${versionId}`).value.trim();
    const rating = Number(document.getElementById(`rating-${versionId}`).value);

    if (!comments) {
      showToast("Please enter review comments.", "error");
      return;
    }

    const result = await apiPost("/review", {
      versionId,
      reviewerId: session.userId,
      comments,
      rating,
    });

    if (result.error) {
      showToast(result.error, "error");
      return;
    }

    showToast("Review submitted successfully.");
    await loadReviewerData();
  };

  await loadReviewerData();
}

async function handleEditorPage() {
  const session = requireRole("Editor");
  if (!session) return;

  const container = document.getElementById("approvalsContainer");

  async function loadEditorData() {
    const [approvalsResult, auditResult] = await Promise.all([
      apiGet("/editor/approvals"),
      apiGet(`/editor/${session.userId}/audit`),
    ]);

    if (approvalsResult.error) {
      showToast(approvalsResult.error, "error");
      return;
    }

    const approvals = approvalsResult.approvals || [];
    container.innerHTML = approvals.length
      ? approvals
          .map(
            (item) => `
              <div class="card review-card">
                <div class="header-row">
                  <div>
                    <h2>${escapeHtml(item.title)}</h2>
                    <p class="small-note">Authors: ${escapeHtml(item.authorName)} | Assigned Reviewer: ${escapeHtml(item.assignedReviewerName || "-")}</p>
                    <p class="small-note">Version ${escapeHtml(item.versionNumber || item.versionId)} | ${escapeHtml(item.reviewCount)} review(s) completed</p>
                  </div>
                  <button class="inline" onclick="toggleReviewDetails(${item.versionId})">View Reviews</button>
                </div>
                <p>${escapeHtml(item.abstract)}</p>
                ${renderDocumentLinks(item, "Open Paper")}
                ${renderDocumentPreview(item, "Inline preview is available only for PDF files. Use Open Paper for DOC or DOCX files.")}
                <div class="review-form">
                  <div class="input-group">
                    <label for="decision-${item.versionId}">Final Decision</label>
                    <select id="decision-${item.versionId}">
                      <option value="Approved">Approve</option>
                      <option value="Rejected">Reject</option>
                    </select>
                  </div>
                  <button onclick="submitDecision(${item.versionId})">Save Decision</button>
                </div>
                <div id="review-details-${item.versionId}" class="review-form hidden">
                  <h3>Reviewer Feedback</h3>
                  <div id="reviews-list-${item.versionId}">Loading...</div>
                </div>
              </div>
            `,
          )
          .join("")
      : '<p class="small-note">No versions are ready for an editor decision yet.</p>';

    if (auditResult.error) {
      showToast(auditResult.error, "error");
    } else {
      renderAuditTable(auditResult.auditLogs);
    }
  }

  window.toggleReviewDetails = async (versionId) => {
    const details = document.getElementById(`review-details-${versionId}`);
    const list = document.getElementById(`reviews-list-${versionId}`);
    if (!details || !list) return;

    details.classList.toggle("hidden");
    if (details.classList.contains("hidden")) return;

    const result = await apiGet(`/version/${versionId}/reviews`);
    if (result.error) {
      list.innerHTML = `<p class="small-note">${escapeHtml(result.error)}</p>`;
      return;
    }

    if (!result.reviews.length) {
      list.innerHTML = '<p class="small-note">No reviews are available for this version.</p>';
      return;
    }

    list.innerHTML = `
      <div class="table-wrapper">
        <table>
          <thead>
            <tr>
              <th>Reviewer</th>
              <th>Rating</th>
              <th>Comments</th>
              <th>Date</th>
            </tr>
          </thead>
          <tbody>
            ${result.reviews
              .map(
                (review) => `
                  <tr>
                    <td>${escapeHtml(review.reviewerName)}</td>
                    <td>${escapeHtml(review.rating)}/5</td>
                    <td>${escapeHtml(review.comments)}</td>
                    <td>${escapeHtml(formatDate(review.reviewDate))}</td>
                  </tr>
                `,
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `;
  };

  window.submitDecision = async (versionId) => {
    const decision = document.getElementById(`decision-${versionId}`).value;
    const result = await apiPost("/editor/decision", {
      versionId,
      editorId: session.userId,
      decision,
    });

    if (result.error) {
      showToast(result.error, "error");
      return;
    }

    showToast(`Version ${decision.toLowerCase()} successfully.`);
    await loadEditorData();
  };

  await loadEditorData();
}

function attachPageHandler() {
  const page = document.body.dataset.page;
  if (page === "login") handleLoginPage();
  if (page === "register") handleRegisterPage();
  if (page === "author") handleAuthorPage();
  if (page === "reviewer") handleReviewerPage();
  if (page === "editor") handleEditorPage();
  if (page === "admin") handleAdminPage();
}

attachPageHandler();
