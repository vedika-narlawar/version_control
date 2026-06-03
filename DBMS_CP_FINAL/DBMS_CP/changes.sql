/*USE ResearchPaperDB;
ALTER TABLE PaperVersion 
ADD VersionNumber INT;
SET @p = 0;
SET @v = 0;

UPDATE PaperVersion
SET VersionNumber = (
    SELECT COUNT(*) 
    FROM PaperVersion pv2 
    WHERE pv2.PaperID = PaperVersion.PaperID 
    AND pv2.VersionID <= PaperVersion.VersionID
);
UPDATE PaperVersion pv
JOIN (
    SELECT 
        VersionID,
        PaperID,
        ROW_NUMBER() OVER (PARTITION BY PaperID ORDER BY VersionID) AS rn
    FROM PaperVersion
) temp
ON pv.VersionID = temp.VersionID
SET pv.VersionNumber = temp.rn; */
DESC PaperVersion;