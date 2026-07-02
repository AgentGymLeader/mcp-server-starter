# Local Scheduler Sketch

The scheduler checks a folder for pending job files and moves each job through
queued, running, and finished states. File renames make the state changes easy
to inspect during development without adding a database.
