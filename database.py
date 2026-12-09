
import sqlite3
from pathlib import Path
from contextlib import contextmanager

# ============================================================
# ROSTERIQ - DATABASE CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "rosteriq.db"


# ============================================================
# DATABASE CONNECTION
# ============================================================

@contextmanager
def get_connection():
    """Open and safely close a database connection."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


# ============================================================
# DATABASE INITIALIZATION
# ============================================================

def initialize_database():
    """Create and safely upgrade all RosterIQ database tables."""

    with get_connection() as connection:

        connection.executescript("""

        CREATE TABLE IF NOT EXISTS pods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pod_name TEXT UNIQUE NOT NULL,
            pod_lead_id INTEGER,
            description TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS employees (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_code TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE,
            phone TEXT,
            pod_id INTEGER,
            employment_type TEXT DEFAULT 'Full-time',
            daily_capacity REAL DEFAULT 8,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (pod_id) REFERENCES pods(id)
        );

        CREATE TABLE IF NOT EXISTS brands (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            brand_name TEXT UNIQUE NOT NULL,
            description TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS processes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            brand_id INTEGER NOT NULL,
            process_name TEXT NOT NULL,
            description TEXT,
            minimum_staff INTEGER DEFAULT 1,
            duration_hours REAL DEFAULT 4,
            operating_rule TEXT DEFAULT 'daily',
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (brand_id) REFERENCES brands(id),
            UNIQUE (brand_id, process_name)
        );

        CREATE TABLE IF NOT EXISTS shifts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shift_name TEXT UNIQUE NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            duration_hours REAL DEFAULT 8,
            is_active INTEGER DEFAULT 1
        );

        CREATE TABLE IF NOT EXISTS employee_assignments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            brand_id INTEGER NOT NULL,
            process_id INTEGER NOT NULL,
            pod_id INTEGER,
            shift_id INTEGER,
            assignment_type TEXT DEFAULT 'primary',
            effective_from TEXT,
            effective_to TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (employee_id) REFERENCES employees(id),
            FOREIGN KEY (brand_id) REFERENCES brands(id),
            FOREIGN KEY (process_id) REFERENCES processes(id),
            FOREIGN KEY (pod_id) REFERENCES pods(id),
            FOREIGN KEY (shift_id) REFERENCES shifts(id)
        );

        CREATE TABLE IF NOT EXISTS process_calendar (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            process_id INTEGER NOT NULL,
            calendar_date TEXT NOT NULL,
            is_operating INTEGER DEFAULT 1,
            minimum_staff INTEGER,
            holiday_name TEXT,
            notes TEXT,
            FOREIGN KEY (process_id) REFERENCES processes(id),
            UNIQUE (process_id, calendar_date)
        );

        CREATE TABLE IF NOT EXISTS employee_availability (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            availability_date TEXT NOT NULL,
            availability_status TEXT NOT NULL,
            start_time TEXT,
            end_time TEXT,
            reason TEXT,
            FOREIGN KEY (employee_id) REFERENCES employees(id),
            UNIQUE (employee_id, availability_date)
        );

        CREATE TABLE IF NOT EXISTS weekly_off_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            day_of_week INTEGER NOT NULL,
            effective_from TEXT,
            effective_to TEXT,
            is_active INTEGER DEFAULT 1,
            FOREIGN KEY (employee_id) REFERENCES employees(id),
            UNIQUE (employee_id, day_of_week, effective_from)
        );

        CREATE TABLE IF NOT EXISTS leave_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            leave_type TEXT DEFAULT 'planned',
            reason TEXT,
            status TEXT DEFAULT 'pending',
            reviewed_by INTEGER,
            reviewed_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (employee_id) REFERENCES employees(id),
            FOREIGN KEY (reviewed_by) REFERENCES employees(id)
        );

        CREATE TABLE IF NOT EXISTS comp_off_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            comp_off_date TEXT NOT NULL,
            earned_date TEXT,
            reason TEXT,
            status TEXT DEFAULT 'pending',
            reviewed_by INTEGER,
            reviewed_at TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (employee_id) REFERENCES employees(id),
            FOREIGN KEY (reviewed_by) REFERENCES employees(id)
        );

        CREATE TABLE IF NOT EXISTS scheduling_preferences (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER NOT NULL,
            preference_type TEXT NOT NULL,
            preference_value TEXT NOT NULL,
            priority INTEGER DEFAULT 1,
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (employee_id) REFERENCES employees(id)
        );

        CREATE TABLE IF NOT EXISTS roster_periods (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            month INTEGER NOT NULL,
            year INTEGER NOT NULL,
            version INTEGER DEFAULT 1,
            status TEXT DEFAULT 'draft',
            generated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            generated_by TEXT,
            approved_by TEXT,
            approved_at TEXT,
            notes TEXT,
            UNIQUE (month, year, version)
        );

        CREATE TABLE IF NOT EXISTS roster_entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roster_period_id INTEGER NOT NULL,
            employee_id INTEGER NOT NULL,
            brand_id INTEGER,
            process_id INTEGER,
            shift_id INTEGER,
            roster_date TEXT NOT NULL,
            start_time TEXT,
            end_time TEXT,
            duration_hours REAL DEFAULT 4,
            status TEXT NOT NULL DEFAULT 'working',
            is_manual_edit INTEGER DEFAULT 0,
            notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (roster_period_id) REFERENCES roster_periods(id),
            FOREIGN KEY (employee_id) REFERENCES employees(id),
            FOREIGN KEY (brand_id) REFERENCES brands(id),
            FOREIGN KEY (process_id) REFERENCES processes(id),
            FOREIGN KEY (shift_id) REFERENCES shifts(id)
        );

        CREATE TABLE IF NOT EXISTS roster_approvals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roster_period_id INTEGER NOT NULL,
            approver_id INTEGER NOT NULL,
            approval_role TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            comments TEXT,
            reviewed_at TEXT,
            FOREIGN KEY (roster_period_id) REFERENCES roster_periods(id),
            FOREIGN KEY (approver_id) REFERENCES employees(id)
        );

        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            employee_id INTEGER,
            roster_period_id INTEGER,
            notification_type TEXT NOT NULL,
            message TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (employee_id) REFERENCES employees(id),
            FOREIGN KEY (roster_period_id) REFERENCES roster_periods(id)
        );

        CREATE TABLE IF NOT EXISTS conflict_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            roster_period_id INTEGER,
            employee_id INTEGER,
            brand_id INTEGER,
            process_id INTEGER,
            conflict_type TEXT NOT NULL,
            severity TEXT DEFAULT 'warning',
            description TEXT NOT NULL,
            resolution_status TEXT DEFAULT 'open',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (roster_period_id) REFERENCES roster_periods(id),
            FOREIGN KEY (employee_id) REFERENCES employees(id),
            FOREIGN KEY (brand_id) REFERENCES brands(id),
            FOREIGN KEY (process_id) REFERENCES processes(id)
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_name TEXT,
            action TEXT NOT NULL,
            table_name TEXT,
            record_id INTEGER,
            details TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS schema_version (
            id INTEGER PRIMARY KEY,
            version INTEGER NOT NULL,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        INSERT OR IGNORE INTO schema_version (id, version)
        VALUES (1, 1);

        """)

        # ====================================================
        # SAFE DATABASE MIGRATIONS
        # Existing data will NOT be deleted.
        # ====================================================

        migrations = {
            "processes": [
                ("duration_hours", "REAL DEFAULT 4")
            ],
            "roster_entries": [
                ("start_time", "TEXT"),
                ("end_time", "TEXT"),
                ("duration_hours", "REAL DEFAULT 4")
            ]
        }

        for table, columns in migrations.items():

            existing_columns = {
                row["name"]
                for row in connection.execute(
                    f"PRAGMA table_info({table})"
                ).fetchall()
            }

            for column_name, column_type in columns:

                if column_name not in existing_columns:
                    connection.execute(
                        f"ALTER TABLE {table} ADD COLUMN "
                        f"{column_name} {column_type}"
                    )

        # Update schema version
        connection.execute("""
            UPDATE schema_version
            SET version = 2,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = 1
        """)

        # ====================================================
        # INDEXES
        # ====================================================

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_assignments_employee
            ON employee_assignments(employee_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_assignments_process
            ON employee_assignments(process_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_roster_date
            ON roster_entries(roster_date)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_roster_employee
            ON roster_entries(employee_id)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_leave_employee
            ON leave_requests(employee_id, start_date, end_date)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_calendar_date
            ON process_calendar(process_id, calendar_date)
        """)


# ============================================================
# DATABASE TESTING
# ============================================================

def check_database():
    """Check database tables and return their names."""

    with get_connection() as connection:

        result = connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            ORDER BY name
        """).fetchall()

        return [row["name"] for row in result]
