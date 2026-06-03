USE ResearchPaperDB;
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

DELIMITER ;
