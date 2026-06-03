# Research Paper Management System

## Setup
1. Load the MySQL schema in this order:
   - `Table_Creation.sql`
   - `Trigger.sql`
   - `Procedure.sql`
2. If you want to keep your existing real database records, stop after those 3 files and do not run any sample-data script.
3. If you want optional demo data only for testing, run `data_insertion.sql` or `sample_data.sql` separately.
2. From `backend`, install dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
4. Copy `.env.example` to `.env` and set your MySQL credentials.
5. Start the server:
   ```powershell
   python app.py
   ```

## Workflow
- Authors can create a paper, create new versions, and submit draft versions for review.
- Reviewers only see papers in their assigned domain.
- A paper is not assigned randomly. The first reviewer who clicks `Accept Review` claims it.
- Only the reviewer who claimed the paper can submit the review.
- Editors only see versions that already have a completed review.
- Reviewer and editor pages can preview the stored paper file through `/api/version/<id>/document`.
- Use your own paper PDFs and store their real path in `ContentPath`.
