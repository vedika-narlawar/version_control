USE ResearchPaperDB;

-- Use this file if you already have real data and do not want to recreate tables.
-- It keeps existing records and adds only the objects needed by the updated app.

CREATE TABLE IF NOT EXISTS ReviewAssignment (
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

DELIMITER $$

DROP TRIGGER IF EXISTS validate_paperversion_update$$
CREATE TRIGGER validate_paperversion_update
BEFORE UPDATE ON PaperVersion
FOR EACH ROW
BEGIN
    IF OLD.Status = 'Draft' AND NEW.Status NOT IN ('Draft', 'UnderReview') THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Draft versions can only stay Draft or move to UnderReview';
    END IF;

    IF OLD.Status = 'UnderReview' AND NEW.Status NOT IN ('UnderReview', 'Approved', 'Rejected') THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'UnderReview versions can only stay UnderReview or move to Approved/Rejected';
    END IF;

    IF OLD.Status IN ('Approved', 'Rejected') AND NEW.Status <> OLD.Status THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Finalized versions cannot change status again';
    END IF;

    IF OLD.Status <> 'Draft' AND NEW.ContentPath <> OLD.ContentPath THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only draft versions can update their content path';
    END IF;
END$$

DROP TRIGGER IF EXISTS prevent_assignment_after_final_status$$
CREATE TRIGGER prevent_assignment_after_final_status
BEFORE INSERT ON ReviewAssignment
FOR EACH ROW
BEGIN
    DECLARE currentStatus VARCHAR(20);

    SELECT Status
    INTO currentStatus
    FROM PaperVersion
    WHERE VersionID = NEW.VersionID;

    IF currentStatus <> 'UnderReview' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Assignments can only be created for versions under review';
    END IF;
END$$

DROP PROCEDURE IF EXISTS CreateNewVersion$$
CREATE PROCEDURE CreateNewVersion(
    IN p_PaperID INT,
    IN p_ContentPath TEXT,
    IN p_UserID INT
)
BEGIN
    DECLARE lastVersionID INT;
    DECLARE authorOwnsPaper INT DEFAULT 0;

    SELECT COUNT(*)
    INTO authorOwnsPaper
    FROM AuthorPaper
    WHERE AuthorID = p_UserID
      AND PaperID = p_PaperID;

    IF authorOwnsPaper = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only a linked author can create a new version for this paper';
    END IF;

    SELECT VersionID
    INTO lastVersionID
    FROM PaperVersion
    WHERE PaperID = p_PaperID
    ORDER BY Timestamp DESC, VersionID DESC
    LIMIT 1;

    INSERT INTO PaperVersion (PaperID, ContentPath, Status, ParentVersionID)
    VALUES (p_PaperID, p_ContentPath, 'Draft', lastVersionID);

    INSERT INTO AuditLog (VersionID, UserID, Action, Timestamp, Details)
    VALUES (LAST_INSERT_ID(), p_UserID, 'CREATE_VERSION', NOW(), 'Draft version created');
END$$

DROP PROCEDURE IF EXISTS SubmitForReview$$
CREATE PROCEDURE SubmitForReview(
    IN p_VersionID INT,
    IN p_UserID INT
)
BEGIN
    DECLARE currentStatus VARCHAR(20);
    DECLARE paperOwnerCount INT DEFAULT 0;

    SELECT COUNT(*)
    INTO paperOwnerCount
    FROM PaperVersion pv
    JOIN AuthorPaper ap ON ap.PaperID = pv.PaperID
    WHERE pv.VersionID = p_VersionID
      AND ap.AuthorID = p_UserID;

    SELECT Status
    INTO currentStatus
    FROM PaperVersion
    WHERE VersionID = p_VersionID;

    IF currentStatus IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Version not found';
    END IF;

    IF paperOwnerCount = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only a paper author can submit this version for review';
    END IF;

    IF currentStatus <> 'Draft' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only draft versions can be submitted for review';
    END IF;

    UPDATE PaperVersion
    SET Status = 'UnderReview'
    WHERE VersionID = p_VersionID;

    INSERT INTO AuditLog (VersionID, UserID, Action, Timestamp, Details)
    VALUES (p_VersionID, p_UserID, 'SUBMIT_FOR_REVIEW', NOW(), 'Version submitted for reviewer claim');
END$$

DROP PROCEDURE IF EXISTS ClaimReviewAssignment$$
CREATE PROCEDURE ClaimReviewAssignment(
    IN p_VersionID INT,
    IN p_ReviewerID INT
)
BEGIN
    DECLARE versionStatus VARCHAR(20);
    DECLARE paperDomain VARCHAR(100);
    DECLARE reviewerDomain VARCHAR(100);
    DECLARE existingAssignmentReviewer INT;

    SELECT pv.Status, p.DomainArea
    INTO versionStatus, paperDomain
    FROM PaperVersion pv
    JOIN Paper p ON p.PaperID = pv.PaperID
    WHERE pv.VersionID = p_VersionID;

    IF versionStatus IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Version not found';
    END IF;

    IF versionStatus <> 'UnderReview' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only versions under review can be claimed';
    END IF;

    SELECT AssignedDomain
    INTO reviewerDomain
    FROM Reviewer
    WHERE ReviewerID = p_ReviewerID;

    IF reviewerDomain IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Reviewer not found';
    END IF;

    IF LOWER(TRIM(reviewerDomain)) <> LOWER(TRIM(paperDomain)) THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'This paper does not match your assigned review domain';
    END IF;

    SELECT ReviewerID
    INTO existingAssignmentReviewer
    FROM ReviewAssignment
    WHERE VersionID = p_VersionID
    LIMIT 1;

    IF existingAssignmentReviewer IS NOT NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'This version has already been claimed by another reviewer';
    END IF;

    INSERT INTO ReviewAssignment (VersionID, ReviewerID, Status, ClaimedAt)
    VALUES (p_VersionID, p_ReviewerID, 'Claimed', NOW());

    INSERT INTO AuditLog (VersionID, UserID, Action, Timestamp, Details)
    VALUES (p_VersionID, p_ReviewerID, 'CLAIM_REVIEW', NOW(), 'Reviewer accepted this review assignment');
END$$

DROP PROCEDURE IF EXISTS AddReview$$
CREATE PROCEDURE AddReview(
    IN p_VersionID INT,
    IN p_ReviewerID INT,
    IN p_Comments TEXT,
    IN p_Rating INT
)
BEGIN
    DECLARE assignmentStatus VARCHAR(20);
    DECLARE assignmentOwner INT;
    DECLARE versionStatus VARCHAR(20);

    IF p_Rating < 1 OR p_Rating > 5 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Rating must be between 1 and 5';
    END IF;

    SELECT Status
    INTO versionStatus
    FROM PaperVersion
    WHERE VersionID = p_VersionID;

    IF versionStatus <> 'UnderReview' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Reviews can only be submitted for versions under review';
    END IF;

    SELECT ReviewerID, Status
    INTO assignmentOwner, assignmentStatus
    FROM ReviewAssignment
    WHERE VersionID = p_VersionID
    LIMIT 1;

    IF assignmentOwner IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'This version has not been accepted by any reviewer yet';
    END IF;

    IF assignmentOwner <> p_ReviewerID THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only the reviewer who claimed this version can submit the review';
    END IF;

    IF assignmentStatus <> 'Claimed' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'The review for this version has already been completed';
    END IF;

    INSERT INTO Review (VersionID, ReviewerID, Comments, Rating, ReviewDate)
    VALUES (p_VersionID, p_ReviewerID, p_Comments, p_Rating, NOW());

    UPDATE ReviewAssignment
    SET Status = 'Completed',
        CompletedAt = NOW()
    WHERE VersionID = p_VersionID
      AND ReviewerID = p_ReviewerID;

    INSERT INTO AuditLog (VersionID, UserID, Action, Timestamp, Details)
    VALUES (p_VersionID, p_ReviewerID, 'ADD_REVIEW', NOW(), 'Review submitted');
END$$

DROP PROCEDURE IF EXISTS ApproveVersion$$
CREATE PROCEDURE ApproveVersion(
    IN p_VersionID INT,
    IN p_EditorID INT,
    IN p_Decision VARCHAR(20)
)
BEGIN
    DECLARE existingReviewCount INT DEFAULT 0;
    DECLARE currentStatus VARCHAR(20);
    DECLARE existingApprovalCount INT DEFAULT 0;

    IF p_Decision NOT IN ('Approved', 'Rejected') THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Decision must be Approved or Rejected';
    END IF;

    SELECT Status
    INTO currentStatus
    FROM PaperVersion
    WHERE VersionID = p_VersionID;

    IF currentStatus IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Version not found';
    END IF;

    IF currentStatus <> 'UnderReview' THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Only versions under review can receive an editor decision';
    END IF;

    SELECT COUNT(*)
    INTO existingReviewCount
    FROM Review
    WHERE VersionID = p_VersionID;

    IF existingReviewCount = 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'At least one completed review is required before final approval';
    END IF;

    SELECT COUNT(*)
    INTO existingApprovalCount
    FROM Approval
    WHERE VersionID = p_VersionID;

    IF existingApprovalCount > 0 THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'A decision has already been recorded for this version';
    END IF;

    INSERT INTO Approval (VersionID, EditorID, Decision, ApprovalDate)
    VALUES (p_VersionID, p_EditorID, p_Decision, NOW());

    UPDATE PaperVersion
    SET Status = p_Decision
    WHERE VersionID = p_VersionID;

    INSERT INTO AuditLog (VersionID, UserID, Action, Timestamp, Details)
    VALUES (p_VersionID, p_EditorID, 'APPROVAL', NOW(), CONCAT('Decision: ', p_Decision));
END$$

DROP PROCEDURE IF EXISTS RollbackVersion$$
CREATE PROCEDURE RollbackVersion(
    IN p_PaperID INT,
    IN p_TargetVersionID INT,
    IN p_UserID INT
)
BEGIN
    DECLARE oldContent TEXT;

    SELECT ContentPath
    INTO oldContent
    FROM PaperVersion
    WHERE VersionID = p_TargetVersionID
      AND PaperID = p_PaperID;

    IF oldContent IS NULL THEN
        SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'Target version does not belong to the selected paper';
    END IF;

    INSERT INTO PaperVersion (PaperID, ContentPath, Status, ParentVersionID)
    VALUES (p_PaperID, oldContent, 'Draft', p_TargetVersionID);

    INSERT INTO AuditLog (VersionID, UserID, Action, Timestamp, Details)
    VALUES (LAST_INSERT_ID(), p_UserID, 'ROLLBACK', NOW(), CONCAT('Rollback created from version ', p_TargetVersionID));
END$$

DELIMITER ;
