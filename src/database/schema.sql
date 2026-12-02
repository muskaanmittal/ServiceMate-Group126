CREATE TABLE books (
 book_id TEXT PRIMARY KEY NOT NULL, title TEXT NOT NULL CHECK(length(trim(title))>0),
 authors TEXT, description TEXT, category TEXT, primary_category TEXT NOT NULL,
 subcategory TEXT, publisher TEXT, publish_year INTEGER CHECK(publish_year BETWEEN 1 AND 2026)
);
CREATE TABLE members (
 member_id TEXT PRIMARY KEY NOT NULL, member_name TEXT NOT NULL,
 membership_type TEXT NOT NULL, membership_status TEXT NOT NULL CHECK(membership_status IN ('ACTIVE','INACTIVE')),
 joined_date TEXT NOT NULL, expiry_date TEXT NOT NULL
);
CREATE TABLE inventory (
 book_id TEXT PRIMARY KEY NOT NULL REFERENCES books(book_id),
 total_copies INTEGER NOT NULL CHECK(typeof(total_copies)='integer' AND total_copies>=0),
 available_copies INTEGER NOT NULL CHECK(typeof(available_copies)='integer' AND available_copies>=0),
 borrowed_copies INTEGER NOT NULL CHECK(typeof(borrowed_copies)='integer' AND borrowed_copies>=0),
 reserved_copies INTEGER NOT NULL CHECK(typeof(reserved_copies)='integer' AND reserved_copies>=0),
 shelf_location TEXT NOT NULL, last_updated TEXT NOT NULL,
 CHECK(total_copies=available_copies+borrowed_copies+reserved_copies)
);
CREATE TABLE reservations (
 reservation_id TEXT PRIMARY KEY NOT NULL, member_id TEXT NOT NULL REFERENCES members(member_id),
 book_id TEXT NOT NULL REFERENCES books(book_id), reservation_date TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('ACTIVE','CANCELLED')), cancellation_date TEXT,
 CHECK((status='ACTIVE' AND cancellation_date IS NULL) OR (status='CANCELLED' AND cancellation_date IS NOT NULL))
);
CREATE UNIQUE INDEX uq_active_reservation ON reservations(member_id,book_id) WHERE status='ACTIVE';
CREATE TABLE fines (
 fine_id TEXT PRIMARY KEY NOT NULL, member_id TEXT NOT NULL REFERENCES members(member_id),
 amount_paise INTEGER NOT NULL CHECK(typeof(amount_paise)='integer' AND amount_paise>=0),
 reason TEXT NOT NULL, issued_date TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('PAID','UNPAID')), paid_date TEXT,
 CHECK((status='PAID' AND paid_date IS NOT NULL) OR (status='UNPAID' AND paid_date IS NULL))
);
CREATE TABLE inquiry_history (
 inquiry_id TEXT PRIMARY KEY NOT NULL, member_id TEXT NOT NULL REFERENCES members(member_id),
 book_id TEXT NOT NULL REFERENCES books(book_id), inquiry_type TEXT NOT NULL,
 inquiry_date TEXT NOT NULL, outcome TEXT NOT NULL
);
CREATE TABLE member_preferences (
 preference_id TEXT PRIMARY KEY NOT NULL, member_id TEXT NOT NULL REFERENCES members(member_id),
 preference_type TEXT NOT NULL, preference_value TEXT NOT NULL,
 consent_given INTEGER NOT NULL CHECK(consent_given=1), created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 UNIQUE(member_id,preference_type)
);
CREATE TABLE memory_consent (
 member_id TEXT NOT NULL REFERENCES members(member_id), scope TEXT NOT NULL CHECK(scope IN ('PREFERENCE','INQUIRY')),
 granted INTEGER NOT NULL CHECK(granted IN (0,1)), updated_at TEXT NOT NULL, PRIMARY KEY(member_id,scope)
);
CREATE TABLE sessions (
 session_id TEXT PRIMARY KEY NOT NULL, member_id TEXT NOT NULL REFERENCES members(member_id),
 started_at TEXT NOT NULL, ended_at TEXT, UNIQUE(session_id,member_id)
);
CREATE TABLE conversation_state (
 session_id TEXT PRIMARY KEY NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
 state_json TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE conversation_history (
 message_id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
 role TEXT NOT NULL CHECK(role IN ('user','assistant')), content TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE pending_actions (
 action_id TEXT PRIMARY KEY NOT NULL, session_id TEXT NOT NULL, member_id TEXT NOT NULL,
 action_type TEXT NOT NULL, payload_json TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('PENDING','COMPLETED','DECLINED','FAILED')),
 created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
 FOREIGN KEY(session_id,member_id) REFERENCES sessions(session_id,member_id)
);
CREATE TABLE idempotency_records (
 request_id TEXT PRIMARY KEY NOT NULL, member_id TEXT NOT NULL REFERENCES members(member_id),
 action_type TEXT NOT NULL, result_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX idx_books_title ON books(title COLLATE NOCASE);
CREATE INDEX idx_books_author ON books(authors COLLATE NOCASE);
CREATE INDEX idx_books_category ON books(primary_category COLLATE NOCASE);
CREATE INDEX idx_res_member ON reservations(member_id,status);
CREATE INDEX idx_res_book ON reservations(book_id,status);
CREATE INDEX idx_fines_member ON fines(member_id,status);
CREATE INDEX idx_inquiry_member ON inquiry_history(member_id,inquiry_date);
CREATE INDEX idx_sessions_member ON sessions(member_id,started_at);
