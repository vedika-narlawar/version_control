USE ResearchPaperDB;

-- Optional demo data only.
-- Do not run this file if you want to keep your existing real database records.

DELETE FROM AuditLog;
DELETE FROM Approval;
DELETE FROM Review;
DELETE FROM ReviewAssignment;
DELETE FROM PaperVersion;
DELETE FROM AuthorPaper;
DELETE FROM Editor;
DELETE FROM Reviewer;
DELETE FROM Author;
DELETE FROM Paper;
DELETE FROM User;

ALTER TABLE User AUTO_INCREMENT = 1;
ALTER TABLE Paper AUTO_INCREMENT = 1;
ALTER TABLE PaperVersion AUTO_INCREMENT = 1;
ALTER TABLE ReviewAssignment AUTO_INCREMENT = 1;
ALTER TABLE Review AUTO_INCREMENT = 1;
ALTER TABLE Approval AUTO_INCREMENT = 1;
ALTER TABLE AuditLog AUTO_INCREMENT = 1;

INSERT INTO User (FirstName, LastName, Email, Password, Affiliation) VALUES
('Admin', 'User', 'admin@example.com', 'admin123', 'Admin'),
('Aarav', 'Sharma', 'aarav.author@example.com', 'pass123', 'MIT'),
('Riya', 'Mehta', 'riya.author@example.com', 'pass123', 'Stanford'),
('Rahul', 'Nair', 'rahul.reviewer@example.com', 'pass123', 'Oxford'),
('Sneha', 'Iyer', 'sneha.reviewer@example.com', 'pass123', 'Harvard'),
('Priya', 'Kapoor', 'priya.editor@example.com', 'pass123', 'Cambridge');

INSERT INTO Author (AuthorID, ExpertiseArea) VALUES
(2, 'Databases'),
(3, 'Artificial Intelligence');

INSERT INTO Reviewer (ReviewerID, AssignedDomain, ExpertiseArea) VALUES
(4, 'Databases', 'Query Optimization'),
(5, 'Artificial Intelligence', 'Machine Learning');

INSERT INTO Editor (EditorID, EditorialLevel) VALUES
(6, 'Senior Editor');

INSERT INTO Paper (Title, Abstract, DomainArea, SubmissionDate) VALUES
('Adaptive Query Planning for Distributed DBMS', 'A paper on dynamic optimization in distributed query execution.', 'Databases', CURDATE()),
('Efficient Prompt Routing for Research Agents', 'A paper on routing prompts to domain-specific models.', 'Artificial Intelligence', CURDATE());

INSERT INTO AuthorPaper (AuthorID, PaperID) VALUES
(2, 1),
(3, 2);

CALL CreateNewVersion(1, 'documents/sample-paper.pdf', 2);
CALL CreateNewVersion(2, 'documents/sample-paper.pdf', 3);

CALL SubmitForReview(1, 2);
CALL SubmitForReview(2, 3);

CALL ClaimReviewAssignment(1, 4);
CALL AddReview(1, 4, 'Well-structured paper. The evaluation section can be expanded.', 4);
