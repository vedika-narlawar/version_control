DBMS Project: Research Paper Version Control System

Run the SQL files in this order:
1. `Table_Creation.sql`
2. `Trigger.sql`
3. `Procedure.sql`

If you already have real data in your database:
- Run only the first 3 files above.
- Do not run `data_insertion.sql` or `sample_data.sql`.

If you want optional demo data for testing only:
- Run `data_insertion.sql` or `sample_data.sql` separately.
- These files are optional and are not required by the app.

What is fixed in this version:
- The schema file is runnable and recreates all tables cleanly.
- Review assignment is no longer random. Reviewers only see papers in their domain, and the first reviewer who accepts a paper becomes the assigned reviewer.
- Audit logging is handled consistently by stored procedures.
- Editor approval is blocked until at least one review is completed.
- The app can work on your existing data without any seed records.

Backend notes:
- Configure MySQL settings in `backend/.env`.
- Install Python packages from `backend/requirements.txt`.
- Start the app from `backend` with `python app.py`.
