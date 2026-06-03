CREATE DATABASE IF NOT EXISTS ResearchPaperDB;
USE ResearchPaperDB;

DROP TABLE IF EXISTS AuditLog;
DROP TABLE IF EXISTS Approval;
DROP TABLE IF EXISTS Review;
DROP TABLE IF EXISTS ReviewAssignment;
DROP TABLE IF EXISTS PaperVersion;
DROP TABLE IF EXISTS AuthorPaper;
DROP TABLE IF EXISTS Editor;
DROP TABLE IF EXISTS Reviewer;
DROP TABLE IF EXISTS Author;
DROP TABLE IF EXISTS Paper;
DROP TABLE IF EXISTS User;

CREATE TABLE User (
    UserID INT PRIMARY KEY AUTO_INCREMENT,
    FirstName VARCHAR(50) NOT NULL,
    LastName VARCHAR(50) NOT NULL,
    Email VARCHAR(100) NOT NULL UNIQUE,
    Password VARCHAR(100) NOT NULL,
    Affiliation VARCHAR(100) NOT NULL
);

CREATE TABLE Author (
    AuthorID INT PRIMARY KEY,
    ExpertiseArea VARCHAR(100) NOT NULL,
    CONSTRAINT fk_author_user
        FOREIGN KEY (AuthorID)
        REFERENCES User(UserID)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

CREATE TABLE Reviewer (
    ReviewerID INT PRIMARY KEY,
    AssignedDomain VARCHAR(100) NOT NULL,
    ExpertiseArea VARCHAR(100) NOT NULL,
    CONSTRAINT fk_reviewer_user
        FOREIGN KEY (ReviewerID)
        REFERENCES User(UserID)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

CREATE TABLE Editor (
    EditorID INT PRIMARY KEY,
    EditorialLevel VARCHAR(50) NOT NULL,
    CONSTRAINT fk_editor_user
        FOREIGN KEY (EditorID)
        REFERENCES User(UserID)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

CREATE TABLE Paper (
    PaperID INT PRIMARY KEY AUTO_INCREMENT,
    Title VARCHAR(255) NOT NULL,
    Abstract TEXT NOT NULL,
    DomainArea VARCHAR(100) NOT NULL,
    SubmissionDate DATE NOT NULL
);

CREATE TABLE AuthorPaper (
    AuthorID INT NOT NULL,
    PaperID INT NOT NULL,
    PRIMARY KEY (AuthorID, PaperID),
    CONSTRAINT fk_authorpaper_author
        FOREIGN KEY (AuthorID)
        REFERENCES Author(AuthorID)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_authorpaper_paper
        FOREIGN KEY (PaperID)
        REFERENCES Paper(PaperID)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

CREATE TABLE PaperVersion (
    VersionID INT PRIMARY KEY AUTO_INCREMENT,
    PaperID INT NOT NULL,
    ContentPath TEXT NOT NULL,
    Status ENUM('Draft', 'UnderReview', 'Approved', 'Rejected') NOT NULL DEFAULT 'Draft',
    Timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ParentVersionID INT NULL,
    CONSTRAINT fk_paperversion_paper
        FOREIGN KEY (PaperID)
        REFERENCES Paper(PaperID)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_paperversion_parent
        FOREIGN KEY (ParentVersionID)
        REFERENCES PaperVersion(VersionID)
        ON DELETE SET NULL
        ON UPDATE CASCADE
);

CREATE TABLE ReviewAssignment (
    AssignmentID INT PRIMARY KEY AUTO_INCREMENT,
    VersionID INT NOT NULL UNIQUE,
    ReviewerID INT NOT NULL,
    Status ENUM('Claimed', 'Completed') NOT NULL DEFAULT 'Claimed',
    ClaimedAt TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CompletedAt TIMESTAMP NULL DEFAULT NULL,
    CONSTRAINT fk_assignment_version
        FOREIGN KEY (VersionID)
        REFERENCES PaperVersion(VersionID)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_assignment_reviewer
        FOREIGN KEY (ReviewerID)
        REFERENCES Reviewer(ReviewerID)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

CREATE TABLE Review (
    ReviewID INT PRIMARY KEY AUTO_INCREMENT,
    VersionID INT NOT NULL,
    ReviewerID INT NOT NULL,
    Comments TEXT NOT NULL,
    Rating INT NOT NULL,
    ReviewDate DATETIME NOT NULL,
    CONSTRAINT fk_review_version
        FOREIGN KEY (VersionID)
        REFERENCES PaperVersion(VersionID)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_review_reviewer
        FOREIGN KEY (ReviewerID)
        REFERENCES Reviewer(ReviewerID)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT uq_review_version_reviewer UNIQUE (VersionID, ReviewerID),
    CONSTRAINT chk_review_rating CHECK (Rating BETWEEN 1 AND 5)
);

CREATE TABLE Approval (
    ApprovalID INT PRIMARY KEY AUTO_INCREMENT,
    VersionID INT NOT NULL UNIQUE,
    EditorID INT NOT NULL,
    Decision ENUM('Approved', 'Rejected') NOT NULL,
    ApprovalDate DATETIME NOT NULL,
    CONSTRAINT fk_approval_version
        FOREIGN KEY (VersionID)
        REFERENCES PaperVersion(VersionID)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_approval_editor
        FOREIGN KEY (EditorID)
        REFERENCES Editor(EditorID)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);

CREATE TABLE AuditLog (
    LogID INT PRIMARY KEY AUTO_INCREMENT,
    VersionID INT NOT NULL,
    UserID INT NOT NULL,
    Action VARCHAR(100) NOT NULL,
    Timestamp TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    Details TEXT,
    CONSTRAINT fk_audit_version
        FOREIGN KEY (VersionID)
        REFERENCES PaperVersion(VersionID)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_audit_user
        FOREIGN KEY (UserID)
        REFERENCES User(UserID)
        ON DELETE CASCADE
        ON UPDATE CASCADE
);
