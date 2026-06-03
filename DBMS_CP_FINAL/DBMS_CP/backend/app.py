import os
import uuid
from urllib.parse import urlparse

import mysql.connector
from flask import Flask, abort, jsonify, redirect, request, send_file, send_from_directory
from werkzeug.utils import secure_filename

from db import get_db_connection

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP_STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
DOCUMENT_SEARCH_DIRS = (
    BASE_DIR,
    os.path.join(BASE_DIR, "documents"),
    os.path.join(BASE_DIR, "papers"),
    UPLOAD_DIR,
    os.path.join(APP_STATIC_DIR, "documents"),
)
ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".doc", ".docx"}
PREVIEWABLE_EXTENSIONS = {".pdf"}
DOCUMENT_MIMETYPES = {
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}

app = Flask(__name__, static_folder="static", static_url_path="/static")


def build_database_error_response(error):
    error_number = getattr(error, "errno", None)
    if error_number == 1045:
        message = "Database login failed. Update DB_USER and DB_PASSWORD in backend/.env with your real MySQL account."
        return jsonify({"error": message, "code": error_number}), 503
    if error_number == 1049:
        message = "Database not found. Create/import the ResearchPaperDB schema first."
        return jsonify({"error": message, "code": error_number}), 503
    return jsonify({"error": f"Database error: {error}", "code": error_number}), 500


@app.errorhandler(mysql.connector.Error)
def handle_mysql_error(error):
    if request.path.startswith("/api/"):
        return build_database_error_response(error)
    return build_database_error_response(error)


def execute_query(query, params=None):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(query, params or ())
        return cursor.fetchall()
    finally:
        cursor.close()
        conn.close()


def ensure_upload_directory():
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def allowed_upload_filename(filename):
    extension = os.path.splitext(filename or "")[1].lower()
    return extension in ALLOWED_UPLOAD_EXTENSIONS


def get_file_extension(path):
    return os.path.splitext(path or "")[1].lower()


def is_previewable_extension(extension):
    return extension in PREVIEWABLE_EXTENSIONS


def store_uploaded_document(file_storage):
    original_name = secure_filename(file_storage.filename or "")
    if not original_name:
        raise ValueError("Please choose a document file to upload.")
    if not allowed_upload_filename(original_name):
        raise ValueError("Only PDF, DOC, and DOCX files are allowed.")

    ensure_upload_directory()
    unique_name = f"{uuid.uuid4().hex}_{original_name}"
    absolute_path = os.path.join(UPLOAD_DIR, unique_name)
    file_storage.save(absolute_path)
    return os.path.join("uploads", unique_name).replace("\\", "/")


def execute_one(query, params=None):
    rows = execute_query(query, params)
    return rows[0] if rows else None


def execute_transaction(operations):
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    try:
        result = operations(conn, cursor)
        conn.commit()
        return result
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def call_procedure(proc_name, args=None):
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.callproc(proc_name, args or ())
        results = []
        for result in cursor.stored_results():
            results.append(result.fetchall())
        conn.commit()
        return results
    finally:
        cursor.close()
        conn.close()


def is_external_url(value):
    if not value:
        return False
    parsed = urlparse(value)
    return parsed.scheme in ("http", "https")


def resolve_local_document_path(content_path):
    if not content_path:
        return None

    normalized = content_path.replace("\\", "/").strip()
    if not normalized or is_external_url(normalized):
        return None

    candidate_paths = []
    stripped = normalized.lstrip("/")
    basename = os.path.basename(stripped)

    if stripped:
        candidate_paths.append(os.path.join(BASE_DIR, stripped))
        candidate_paths.append(os.path.join(BASE_DIR, stripped.replace("/", os.sep)))

    if basename:
        for directory in DOCUMENT_SEARCH_DIRS:
            candidate_paths.append(os.path.join(directory, basename))

    allowed_roots = [os.path.realpath(path) for path in DOCUMENT_SEARCH_DIRS]
    for candidate in candidate_paths:
        real_path = os.path.realpath(candidate)
        if not os.path.isfile(real_path):
            continue
        if any(real_path.startswith(root) for root in allowed_roots):
            return real_path

    return None


def build_document_payload(version_id, content_path):
    document_url = f"/api/version/{version_id}/document" if version_id else None
    document_available = bool(is_external_url(content_path) or resolve_local_document_path(content_path))
    extension = get_file_extension(content_path)
    return {
        "contentPath": content_path,
        "documentUrl": document_url,
        "documentAvailable": document_available,
        "documentExtension": extension,
        "previewAvailable": is_previewable_extension(extension) and document_available,
    }


def latest_version_condition(version_alias="v"):
    return f"""
        NOT EXISTS (
            SELECT 1
            FROM PaperVersion newer
            WHERE newer.PaperID = {version_alias}.PaperID
              AND newer.VersionID > {version_alias}.VersionID
        )
    """


def version_number_sql(version_alias="v"):
    return f"""
        (
            SELECT COUNT(*)
            FROM PaperVersion pv2
            WHERE pv2.PaperID = {version_alias}.PaperID
              AND (
                    pv2.Timestamp < {version_alias}.Timestamp
                 OR (pv2.Timestamp = {version_alias}.Timestamp AND pv2.VersionID <= {version_alias}.VersionID)
              )
        )
    """


def serialize_assignment(row):
    payload = {
        "assignmentId": row.get("AssignmentID"),
        "assignmentStatus": row.get("AssignmentStatus"),
        "claimedAt": row["ClaimedAt"].isoformat() if row.get("ClaimedAt") else None,
        "completedAt": row["CompletedAt"].isoformat() if row.get("CompletedAt") else None,
        "versionId": row["VersionID"],
        "versionNumber": row.get("VersionNumber"),
        "paperId": row["PaperID"],
        "title": row["Title"],
        "abstract": row["Abstract"],
        "domain": row["DomainArea"],
        "status": row["Status"],
        "timestamp": row["Timestamp"].isoformat() if row.get("Timestamp") else None,
        "daysLeft": int(row.get("daysLeft", 0) or 0),
        "elapsedDays": int(row.get("elapsedDays", 0) or 0),
        "reviewCount": int(row.get("ReviewCount", 0) or 0),
        "assignedReviewerName": row.get("AssignedReviewerName"),
    }
    payload.update(build_document_payload(row["VersionID"], row.get("ContentPath")))
    return payload


def fetch_audit_logs(where_clause="", params=(), limit=None):
    limit_clause = f"LIMIT {int(limit)}" if limit else ""
    query = f"""
        SELECT
            a.LogID,
            a.VersionID,
            a.UserID,
            a.Action,
            a.Timestamp,
            a.Details,
            CONCAT(u.FirstName, ' ', u.LastName) AS UserName,
            p.PaperID,
            p.Title AS PaperTitle,
            {version_number_sql('v')} AS VersionNumber
        FROM AuditLog a
        JOIN User u ON u.UserID = a.UserID
        JOIN PaperVersion v ON v.VersionID = a.VersionID
        JOIN Paper p ON p.PaperID = v.PaperID
        {where_clause}
        ORDER BY a.Timestamp DESC
        {limit_clause}
    """
    rows = execute_query(query, params)
    return [
        {
            "logId": row["LogID"],
            "versionId": row["VersionID"],
            "userId": row["UserID"],
            "userName": row["UserName"],
            "action": row["Action"],
            "details": row["Details"],
            "paperId": row["PaperID"],
            "paperTitle": row["PaperTitle"],
            "versionNumber": row["VersionNumber"],
            "timestamp": row["Timestamp"].isoformat() if row.get("Timestamp") else None,
        }
        for row in rows
    ]


@app.route("/")
def serve_login():
    return send_from_directory(BASE_DIR, "login.html")


@app.route("/login.html")
def login_page():
    return send_from_directory(BASE_DIR, "login.html")


@app.route("/author.html")
def author_page():
    return send_from_directory(BASE_DIR, "author.html")


@app.route("/reviewer.html")
def reviewer_page():
    return send_from_directory(BASE_DIR, "reviewer.html")


@app.route("/editor.html")
def editor_page():
    return send_from_directory(BASE_DIR, "editor.html")


@app.route("/register.html")
def register_page():
    return send_from_directory(BASE_DIR, "register.html")


@app.route("/admin.html")
def admin_page():
    return send_from_directory(BASE_DIR, "admin.html")


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    ensure_upload_directory()
    return send_from_directory(UPLOAD_DIR, filename)


@app.route("/api/register", methods=["POST"])
def api_register():
    data = request.get_json() or {}
    first_name = data.get("firstName")
    last_name = data.get("lastName")
    email = data.get("email")
    password = data.get("password")
    affiliation = data.get("affiliation") or "Researcher"
    role = data.get("role")
    expertise_area = data.get("expertiseArea")
    assigned_domain = data.get("assignedDomain")
    editorial_level = data.get("editorialLevel")

    if not first_name or not last_name or not email or not password or not role:
        return jsonify({"error": "firstName, lastName, email, password, and role are required"}), 400
    if role not in ("Author", "Reviewer", "Editor"):
        return jsonify({"error": "role must be Author, Reviewer, or Editor"}), 400

    def operations(conn, cursor):
        cursor.execute(
            """
            INSERT INTO User (FirstName, LastName, Email, Password, Affiliation)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (first_name, last_name, email, password, affiliation),
        )
        user_id = cursor.lastrowid

        if role == "Author":
            if not expertise_area:
                raise ValueError("Expertise area is required for author registration")
            cursor.execute(
                "INSERT INTO Author (AuthorID, ExpertiseArea) VALUES (%s, %s)",
                (user_id, expertise_area),
            )
        elif role == "Reviewer":
            if not assigned_domain or not expertise_area:
                raise ValueError("Assigned domain and expertise area are required for reviewer registration")
            cursor.execute(
                """
                INSERT INTO Reviewer (ReviewerID, AssignedDomain, ExpertiseArea)
                VALUES (%s, %s, %s)
                """,
                (user_id, assigned_domain, expertise_area),
            )
        else:
            if not editorial_level:
                raise ValueError("Editorial level is required for editor registration")
            cursor.execute(
                "INSERT INTO Editor (EditorID, EditorialLevel) VALUES (%s, %s)",
                (user_id, editorial_level),
            )

        return user_id

    try:
        user_id = execute_transaction(operations)
        return jsonify({"success": True, "userId": user_id, "role": role})
    except Exception as exc:
        error_text = str(exc)
        if "Duplicate entry" in error_text or "UNIQUE" in error_text:
            return jsonify({"error": "A user with that email already exists."}), 409
        return jsonify({"error": error_text}), 500


@app.route("/api/login", methods=["POST"])
def api_login():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")
    role = data.get("role")

    if not email or not password or not role:
        return jsonify({"error": "email, password and role are required"}), 400

    query = """
        SELECT
            u.UserID,
            u.FirstName,
            u.LastName,
            u.Email,
            CASE
                WHEN LOWER(u.Email) IN ('admin@gmail.com', 'admin@example.com') THEN 'Admin'
                WHEN LOWER(u.Affiliation) = 'admin' THEN 'Admin'
                WHEN a.AuthorID IS NOT NULL THEN 'Author'
                WHEN r.ReviewerID IS NOT NULL THEN 'Reviewer'
                WHEN e.EditorID IS NOT NULL THEN 'Editor'
                ELSE 'User'
            END AS Role
        FROM User u
        LEFT JOIN Author a ON a.AuthorID = u.UserID
        LEFT JOIN Reviewer r ON r.ReviewerID = u.UserID
        LEFT JOIN Editor e ON e.EditorID = u.UserID
        WHERE u.Email = %s AND u.Password = %s
    """
    user = execute_one(query, (email, password))
    if not user:
        return jsonify({"error": "Invalid login credentials"}), 401

    result = {
        "userId": user["UserID"],
        "name": f"{user['FirstName']} {user['LastName']}",
        "role": user["Role"],
        "email": user["Email"],
    }
    if role and role != user["Role"]:
        result["warning"] = f'Role selected does not match your account. Signing in as {user["Role"]}.'

    return jsonify(result)


@app.route("/api/author/<int:author_id>/papers", methods=["GET"])
def api_author_papers(author_id):
    try:
        query = f"""
            SELECT
                p.PaperID,
                p.Title,
                p.Abstract,
                p.DomainArea,
                p.SubmissionDate,
                v.VersionID,
                v.ContentPath,
                v.Status,
                v.ParentVersionID,
                v.Timestamp,
                {version_number_sql('v')} AS VersionNumber
            FROM AuthorPaper ap
            JOIN Paper p ON p.PaperID = ap.PaperID
            LEFT JOIN PaperVersion v ON v.PaperID = p.PaperID
            WHERE ap.AuthorID = %s
            ORDER BY p.PaperID, v.Timestamp DESC, v.VersionID DESC
        """
        version_rows = execute_query(query, (author_id,))

        paper_map = {}
        version_map = {}
        version_ids = []
        for row in version_rows:
            paper_id = row["PaperID"]
            paper = paper_map.setdefault(
                paper_id,
                {
                    "paperId": paper_id,
                    "title": row["Title"],
                    "abstract": row["Abstract"],
                    "domain": row["DomainArea"],
                    "submissionDate": row["SubmissionDate"].isoformat() if row.get("SubmissionDate") else None,
                    "versions": [],
                },
            )
            if not row.get("VersionID"):
                continue

            version_ids.append(row["VersionID"])
            version_payload = {
                "versionId": row["VersionID"],
                "versionNumber": row["VersionNumber"],
                "status": row["Status"],
                "parentVersionId": row["ParentVersionID"],
                "timestamp": row["Timestamp"].isoformat() if row.get("Timestamp") else None,
                "reviews": [],
            }
            version_payload.update(build_document_payload(row["VersionID"], row.get("ContentPath")))
            paper["versions"].append(version_payload)
            version_map[row["VersionID"]] = version_payload

        if version_ids:
            placeholders = ",".join(["%s"] * len(version_ids))
            review_query = f"""
                SELECT
                    r.ReviewID,
                    r.VersionID,
                    r.ReviewerID,
                    r.Comments,
                    r.Rating,
                    r.ReviewDate,
                    CONCAT(u.FirstName, ' ', u.LastName) AS ReviewerName
                FROM Review r
                JOIN User u ON u.UserID = r.ReviewerID
                WHERE r.VersionID IN ({placeholders})
                ORDER BY r.ReviewDate DESC
            """
            review_rows = execute_query(review_query, tuple(version_ids))
            for review in review_rows:
                version = version_map.get(review["VersionID"])
                if not version:
                    continue
                version["reviews"].append(
                    {
                        "reviewId": review["ReviewID"],
                        "reviewerId": review["ReviewerID"],
                        "reviewerName": review["ReviewerName"],
                        "comments": review["Comments"],
                        "rating": review["Rating"],
                        "reviewDate": review["ReviewDate"].isoformat() if review.get("ReviewDate") else None,
                    }
                )

        audit_logs = fetch_audit_logs(
            """
            WHERE p.PaperID IN (
                SELECT PaperID
                FROM AuthorPaper
                WHERE AuthorID = %s
            )
            """,
            (author_id,),
        )

        return jsonify({"papers": list(paper_map.values()), "auditLogs": audit_logs})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/upload/document", methods=["POST"])
@app.route("/api/upload/pdf", methods=["POST"])
def api_upload_document():
    uploaded_file = request.files.get("file")
    if not uploaded_file:
        return jsonify({"error": "Please choose a PDF, DOC, or DOCX file to upload."}), 400

    try:
        stored_path = store_uploaded_document(uploaded_file)
        return jsonify(
            {
                "success": True,
                "contentPath": stored_path,
                "documentUrl": f"/{stored_path}",
                "documentExtension": get_file_extension(stored_path),
            }
        )
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/author/paper", methods=["POST"])
def api_author_create_paper():
    data = request.get_json() or {}
    author_id = data.get("authorId")
    title = (data.get("title") or "").strip()
    abstract = (data.get("abstract") or "").strip()
    domain = (data.get("domain") or "").strip()
    content_path = (data.get("contentPath") or "").strip()

    if not author_id or not title or not abstract or not domain or not content_path:
        return jsonify({"error": "authorId, title, abstract, domain, and contentPath are required"}), 400

    def operations(conn, cursor):
        cursor.execute(
            """
            INSERT INTO Paper (Title, Abstract, DomainArea, SubmissionDate)
            VALUES (%s, %s, %s, CURDATE())
            """,
            (title, abstract, domain),
        )
        paper_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO AuthorPaper (AuthorID, PaperID) VALUES (%s, %s)",
            (author_id, paper_id),
        )
        cursor.execute(
            """
            INSERT INTO PaperVersion (PaperID, ContentPath, Status, ParentVersionID)
            VALUES (%s, %s, 'Draft', NULL)
            """,
            (paper_id, content_path),
        )
        version_id = cursor.lastrowid
        cursor.execute(
            """
            INSERT INTO AuditLog (VersionID, UserID, Action, Details)
            VALUES (%s, %s, 'CREATE_PAPER', %s)
            """,
            (version_id, author_id, "Paper created with initial draft"),
        )
        return {"paperId": paper_id, "versionId": version_id}

    try:
        result = execute_transaction(operations)
        return jsonify({"success": True, **result})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/author/version", methods=["POST"])
def api_author_create_version():
    data = request.get_json() or {}
    paper_id = data.get("paperId")
    content_path = data.get("contentPath")
    author_id = data.get("authorId")

    if not paper_id or not content_path or not author_id:
        return jsonify({"error": "paperId, contentPath, and authorId are required"}), 400

    try:
        call_procedure("CreateNewVersion", [paper_id, content_path, author_id])
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/author/submit", methods=["POST"])
def api_author_submit_version():
    data = request.get_json() or {}
    version_id = data.get("versionId")
    author_id = data.get("authorId")

    if not version_id or not author_id:
        return jsonify({"error": "versionId and authorId are required"}), 400

    try:
        call_procedure("SubmitForReview", [version_id, author_id])
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/reviewer/<int:reviewer_id>/available", methods=["GET"])
def api_reviewer_available(reviewer_id):
    query = f"""
        SELECT
            NULL AS AssignmentID,
            NULL AS AssignmentStatus,
            NULL AS ClaimedAt,
            NULL AS CompletedAt,
            v.VersionID,
            p.PaperID,
            p.Title,
            p.Abstract,
            p.DomainArea,
            v.ContentPath,
            v.Status,
            v.Timestamp,
            {version_number_sql('v')} AS VersionNumber,
            DATEDIFF(CURDATE(), v.Timestamp) AS elapsedDays,
            GREATEST(0, 7 - DATEDIFF(CURDATE(), v.Timestamp)) AS daysLeft,
            0 AS ReviewCount,
            NULL AS AssignedReviewerName
        FROM PaperVersion v
        JOIN Paper p ON p.PaperID = v.PaperID
        JOIN Reviewer rv ON rv.ReviewerID = %s
        LEFT JOIN ReviewAssignment ra ON ra.VersionID = v.VersionID
        WHERE v.Status = 'UnderReview'
          AND ra.AssignmentID IS NULL
          AND {latest_version_condition('v')}
          AND LOWER(TRIM(rv.AssignedDomain)) = LOWER(TRIM(p.DomainArea))
        ORDER BY v.Timestamp DESC, v.VersionID DESC
    """
    rows = execute_query(query, (reviewer_id,))
    return jsonify({"availableAssignments": [serialize_assignment(row) for row in rows]})


@app.route("/api/reviewer/<int:reviewer_id>/assignments", methods=["GET"])
def api_reviewer_assignments(reviewer_id):
    query = f"""
        SELECT
            ra.AssignmentID,
            ra.Status AS AssignmentStatus,
            ra.ClaimedAt,
            ra.CompletedAt,
            v.VersionID,
            p.PaperID,
            p.Title,
            p.Abstract,
            p.DomainArea,
            v.ContentPath,
            v.Status,
            v.Timestamp,
            {version_number_sql('v')} AS VersionNumber,
            DATEDIFF(CURDATE(), COALESCE(ra.ClaimedAt, v.Timestamp)) AS elapsedDays,
            GREATEST(0, 7 - DATEDIFF(CURDATE(), COALESCE(ra.ClaimedAt, v.Timestamp))) AS daysLeft,
            COUNT(DISTINCT r.ReviewID) AS ReviewCount,
            CONCAT(ru.FirstName, ' ', ru.LastName) AS AssignedReviewerName
        FROM ReviewAssignment ra
        JOIN PaperVersion v ON v.VersionID = ra.VersionID
        JOIN Paper p ON p.PaperID = v.PaperID
        LEFT JOIN Review r ON r.VersionID = v.VersionID AND r.ReviewerID = ra.ReviewerID
        JOIN User ru ON ru.UserID = ra.ReviewerID
        WHERE ra.ReviewerID = %s
        GROUP BY
            ra.AssignmentID,
            ra.Status,
            ra.ClaimedAt,
            ra.CompletedAt,
            v.VersionID,
            p.PaperID,
            p.Title,
            p.Abstract,
            p.DomainArea,
            v.ContentPath,
            v.Status,
            v.Timestamp,
            ru.FirstName,
            ru.LastName
        ORDER BY
            CASE WHEN ra.Status = 'Claimed' THEN 0 ELSE 1 END,
            COALESCE(ra.ClaimedAt, v.Timestamp) DESC,
            v.VersionID DESC
    """
    rows = execute_query(query, (reviewer_id,))
    return jsonify({"assignments": [serialize_assignment(row) for row in rows]})


@app.route("/api/reviewer/claim", methods=["POST"])
def api_claim_review():
    data = request.get_json() or {}
    version_id = data.get("versionId")
    reviewer_id = data.get("reviewerId")

    if not version_id or not reviewer_id:
        return jsonify({"error": "versionId and reviewerId are required"}), 400

    try:
        call_procedure("ClaimReviewAssignment", [version_id, reviewer_id])
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 409


@app.route("/api/review", methods=["POST"])
def api_add_review():
    data = request.get_json() or {}
    version_id = data.get("versionId")
    reviewer_id = data.get("reviewerId")
    comments = data.get("comments")
    rating = data.get("rating")

    if not version_id or not reviewer_id or not comments or not rating:
        return jsonify({"error": "versionId, reviewerId, comments, and rating are required"}), 400

    try:
        call_procedure("AddReview", [version_id, reviewer_id, comments, rating])
        return jsonify({"success": True})
    except Exception as exc:
        error_text = str(exc)
        if "Duplicate entry" in error_text or "UNIQUE" in error_text:
            return jsonify({"error": "You have already reviewed this version."}), 409
        return jsonify({"error": error_text}), 500


@app.route("/api/editor/approvals", methods=["GET"])
def api_editor_approvals():
    query = f"""
        SELECT
            v.VersionID,
            p.PaperID,
            p.Title,
            p.Abstract,
            p.DomainArea,
            v.ContentPath,
            v.Status,
            v.Timestamp,
            {version_number_sql('v')} AS VersionNumber,
            GROUP_CONCAT(DISTINCT CONCAT(u.FirstName, ' ', u.LastName) ORDER BY u.FirstName SEPARATOR ', ') AS AuthorName,
            COUNT(DISTINCT r.ReviewID) AS ReviewCount,
            CONCAT(ru.FirstName, ' ', ru.LastName) AS AssignedReviewerName
        FROM PaperVersion v
        JOIN Paper p ON p.PaperID = v.PaperID
        JOIN AuthorPaper ap ON ap.PaperID = p.PaperID
        JOIN User u ON u.UserID = ap.AuthorID
        JOIN ReviewAssignment ra ON ra.VersionID = v.VersionID
        JOIN User ru ON ru.UserID = ra.ReviewerID
        LEFT JOIN Review r ON r.VersionID = v.VersionID
        LEFT JOIN Approval a ON a.VersionID = v.VersionID
        WHERE v.Status = 'UnderReview'
          AND a.ApprovalID IS NULL
          AND {latest_version_condition('v')}
        GROUP BY
            v.VersionID,
            p.PaperID,
            p.Title,
            p.Abstract,
            p.DomainArea,
            v.ContentPath,
            v.Status,
            v.Timestamp,
            ru.FirstName,
            ru.LastName
        HAVING COUNT(DISTINCT r.ReviewID) > 0
        ORDER BY v.Timestamp DESC, v.VersionID DESC
    """
    rows = execute_query(query)
    approvals = []
    for row in rows:
        payload = {
            "versionId": row["VersionID"],
            "versionNumber": row["VersionNumber"],
            "paperId": row["PaperID"],
            "title": row["Title"],
            "abstract": row["Abstract"],
            "domain": row["DomainArea"],
            "status": row["Status"],
            "timestamp": row["Timestamp"].isoformat() if row.get("Timestamp") else None,
            "authorName": row["AuthorName"],
            "reviewCount": int(row.get("ReviewCount", 0) or 0),
            "assignedReviewerName": row.get("AssignedReviewerName"),
        }
        payload.update(build_document_payload(row["VersionID"], row.get("ContentPath")))
        approvals.append(payload)
    return jsonify({"approvals": approvals})


@app.route("/api/version/<int:version_id>/reviews", methods=["GET"])
def api_version_reviews(version_id):
    query = """
        SELECT
            r.ReviewID,
            r.ReviewerID,
            r.Comments,
            r.Rating,
            r.ReviewDate,
            CONCAT(u.FirstName, ' ', u.LastName) AS ReviewerName
        FROM Review r
        JOIN User u ON u.UserID = r.ReviewerID
        WHERE r.VersionID = %s
        ORDER BY r.ReviewDate DESC, r.ReviewID DESC
    """
    rows = execute_query(query, (version_id,))
    return jsonify(
        {
            "reviews": [
                {
                    "reviewId": row["ReviewID"],
                    "reviewerId": row["ReviewerID"],
                    "reviewerName": row["ReviewerName"],
                    "comments": row["Comments"],
                    "rating": row["Rating"],
                    "reviewDate": row["ReviewDate"].isoformat() if row.get("ReviewDate") else None,
                }
                for row in rows
            ]
        }
    )


@app.route("/api/version/<int:version_id>/document", methods=["GET"])
def api_version_document(version_id):
    row = execute_one("SELECT ContentPath FROM PaperVersion WHERE VersionID = %s", (version_id,))
    if not row or not row.get("ContentPath"):
        abort(404, description="No document path is stored for this version.")

    content_path = row["ContentPath"]
    if is_external_url(content_path):
        return redirect(content_path)

    local_path = resolve_local_document_path(content_path)
    if not local_path:
        abort(404, description=f"Document file not found for stored path: {content_path}")

    extension = os.path.splitext(local_path)[1].lower()
    mimetype = DOCUMENT_MIMETYPES.get(extension)
    return send_file(local_path, mimetype=mimetype, as_attachment=False)


@app.route("/api/editor/decision", methods=["POST"])
def api_editor_decision():
    data = request.get_json() or {}
    version_id = data.get("versionId")
    editor_id = data.get("editorId")
    decision = data.get("decision")

    if not version_id or not editor_id or not decision:
        return jsonify({"error": "versionId, editorId, and decision are required"}), 400
    if decision not in ("Approved", "Rejected"):
        return jsonify({"error": "Decision must be Approved or Rejected"}), 400

    try:
        call_procedure("ApproveVersion", [version_id, editor_id, decision])
        return jsonify({"success": True})
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


@app.route("/api/admin/summary", methods=["GET"])
def api_admin_summary():
    query = """
        SELECT
            (SELECT COUNT(*) FROM User) AS totalUsers,
            (SELECT COUNT(*) FROM Author) AS totalAuthors,
            (SELECT COUNT(*) FROM Reviewer) AS totalReviewers,
            (SELECT COUNT(*) FROM Editor) AS totalEditors,
            (SELECT COUNT(*) FROM Paper) AS totalPapers,
            (SELECT COUNT(*) FROM PaperVersion WHERE Status = 'UnderReview') AS underReview,
            (SELECT COUNT(*) FROM PaperVersion WHERE Status = 'Approved') AS approved,
            (SELECT COUNT(*) FROM PaperVersion WHERE Status = 'Rejected') AS rejected,
            (SELECT COUNT(*) FROM Review) AS totalReviews,
            (SELECT COUNT(*) FROM ReviewAssignment WHERE Status = 'Claimed') AS claimedAssignments
    """
    row = execute_one(query)
    return jsonify(row or {})


@app.route("/api/admin/users", methods=["GET"])
def api_admin_users():
    query = """
        SELECT
            u.UserID,
            u.FirstName,
            u.LastName,
            u.Email,
            u.Affiliation,
            CASE
                WHEN LOWER(u.Affiliation) = 'admin' THEN 'Admin'
                WHEN a.AuthorID IS NOT NULL THEN 'Author'
                WHEN r.ReviewerID IS NOT NULL THEN 'Reviewer'
                WHEN e.EditorID IS NOT NULL THEN 'Editor'
                ELSE 'User'
            END AS Role
        FROM User u
        LEFT JOIN Author a ON a.AuthorID = u.UserID
        LEFT JOIN Reviewer r ON r.ReviewerID = u.UserID
        LEFT JOIN Editor e ON e.EditorID = u.UserID
        ORDER BY u.UserID DESC
    """
    return jsonify({"users": execute_query(query)})


@app.route("/api/admin/papers", methods=["GET"])
def api_admin_papers():
    query = """
        SELECT
            p.PaperID,
            p.Title,
            p.DomainArea,
            p.SubmissionDate,
            MAX(v.Timestamp) AS lastUpdated,
            SUM(CASE WHEN v.Status = 'UnderReview' THEN 1 ELSE 0 END) AS underReviewCount,
            SUM(CASE WHEN v.Status = 'Approved' THEN 1 ELSE 0 END) AS approvedCount,
            SUM(CASE WHEN v.Status = 'Rejected' THEN 1 ELSE 0 END) AS rejectedCount
        FROM Paper p
        LEFT JOIN PaperVersion v ON v.PaperID = p.PaperID
        GROUP BY p.PaperID, p.Title, p.DomainArea, p.SubmissionDate
        ORDER BY p.SubmissionDate DESC, p.PaperID DESC
    """
    rows = execute_query(query)
    return jsonify(
        {
            "papers": [
                {
                    "paperId": row["PaperID"],
                    "title": row["Title"],
                    "domain": row["DomainArea"],
                    "submissionDate": row["SubmissionDate"].isoformat() if row.get("SubmissionDate") else None,
                    "lastUpdated": row["lastUpdated"].isoformat() if row.get("lastUpdated") else None,
                    "underReviewCount": int(row.get("underReviewCount", 0) or 0),
                    "approvedCount": int(row.get("approvedCount", 0) or 0),
                    "rejectedCount": int(row.get("rejectedCount", 0) or 0),
                }
                for row in rows
            ]
        }
    )


@app.route("/api/admin/audit", methods=["GET"])
def api_admin_audit():
    return jsonify({"auditLogs": fetch_audit_logs(limit=50)})


@app.route("/api/admin/reviews", methods=["GET"])
def api_admin_reviews():
    query = """
        SELECT
            r.ReviewID,
            r.VersionID,
            r.ReviewerID,
            r.Comments,
            r.Rating,
            r.ReviewDate,
            CONCAT(u.FirstName, ' ', u.LastName) AS ReviewerName,
            p.PaperID,
            p.Title
        FROM Review r
        JOIN User u ON u.UserID = r.ReviewerID
        JOIN PaperVersion v ON v.VersionID = r.VersionID
        JOIN Paper p ON p.PaperID = v.PaperID
        ORDER BY r.ReviewDate DESC, r.ReviewID DESC
        LIMIT 50
    """
    rows = execute_query(query)
    return jsonify(
        {
            "reviews": [
                {
                    "reviewId": row["ReviewID"],
                    "versionId": row["VersionID"],
                    "reviewerId": row["ReviewerID"],
                    "reviewerName": row["ReviewerName"],
                    "comments": row["Comments"],
                    "rating": row["Rating"],
                    "reviewDate": row["ReviewDate"].isoformat() if row.get("ReviewDate") else None,
                    "paperId": row["PaperID"],
                    "paperTitle": row["Title"],
                }
                for row in rows
            ]
        }
    )


@app.route("/api/reviewer/<int:reviewer_id>/audit", methods=["GET"])
def api_reviewer_audit(reviewer_id):
    logs = fetch_audit_logs(
        """
        WHERE v.VersionID IN (
            SELECT VersionID
            FROM ReviewAssignment
            WHERE ReviewerID = %s
        )
        """,
        (reviewer_id,),
    )
    return jsonify({"auditLogs": logs})


@app.route("/api/editor/<int:editor_id>/audit", methods=["GET"])
def api_editor_audit(editor_id):
    logs = fetch_audit_logs("WHERE a.UserID = %s", (editor_id,))
    return jsonify({"auditLogs": logs})


@app.route("/api/audit/<int:user_id>", methods=["GET"])
def api_audit_log(user_id):
    logs = fetch_audit_logs(
        """
        WHERE p.PaperID IN (
            SELECT PaperID
            FROM AuthorPaper
            WHERE AuthorID = %s
        )
        """,
        (user_id,),
    )
    return jsonify({"auditLogs": logs})


if __name__ == "__main__":
    app.run(debug=True, port=5000)
