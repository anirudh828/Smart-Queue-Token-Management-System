-- Smart Queue Token Management System — SQLite Schema

-- Departments table
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    code TEXT NOT NULL UNIQUE,
    avg_consultation_minutes INTEGER DEFAULT 10,
    location_floor TEXT DEFAULT 'Ground Floor',
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Counters table
CREATE TABLE IF NOT EXISTS counters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id INTEGER NOT NULL,
    counter_number INTEGER NOT NULL,
    status TEXT DEFAULT 'active', -- 'active' or 'inactive'
    current_token_id INTEGER DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE,
    UNIQUE(department_id, counter_number)
);

-- Patients table
CREATE TABLE IF NOT EXISTS patients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    age INTEGER NOT NULL,
    gender TEXT DEFAULT 'Male', -- 'Male', 'Female', 'Other'
    phone TEXT DEFAULT NULL,
    patient_type TEXT DEFAULT 'normal', -- 'emergency', 'senior', 'normal'
    distance_km REAL DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tokens table
CREATE TABLE IF NOT EXISTS tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_number TEXT NOT NULL,
    patient_id INTEGER NOT NULL,
    department_id INTEGER NOT NULL,
    counter_id INTEGER DEFAULT NULL,
    priority INTEGER NOT NULL DEFAULT 3, -- 1=Red, 2=Yellow, 3=Green
    color TEXT NOT NULL DEFAULT 'green', -- 'red', 'yellow', 'green'
    status TEXT DEFAULT 'waiting', -- 'waiting', 'serving', 'completed', 'cancelled'
    estimated_wait_minutes INTEGER DEFAULT 0,
    travel_time_minutes INTEGER DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    called_at TIMESTAMP DEFAULT NULL,
    completed_at TIMESTAMP DEFAULT NULL,
    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
    FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE,
    FOREIGN KEY (counter_id) REFERENCES counters(id) ON DELETE SET NULL
);

-- Admin users table
CREATE TABLE IF NOT EXISTS admin_users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Seed departments (only if empty)
INSERT OR IGNORE INTO departments (id, name, code, avg_consultation_minutes, location_floor) VALUES
    (1, 'Outpatient Department (OPD)', 'OPD', 12, 'Ground Floor'),
    (2, 'Laboratory', 'LAB', 8, '1st Floor'),
    (3, 'Radiology', 'RAD', 15, '1st Floor'),
    (4, 'Pharmacy', 'PHR', 5, 'Ground Floor'),
    (5, 'Cardiology', 'CRD', 20, '2nd Floor'),
    (6, 'Orthopedics', 'ORT', 18, '2nd Floor'),
    (7, 'ENT', 'ENT', 10, '3rd Floor'),
    (8, 'Dermatology', 'DRM', 10, '3rd Floor');

-- Seed counters (only if empty)
INSERT OR IGNORE INTO counters (id, department_id, counter_number) VALUES
    (1, 1, 1), (2, 1, 2),
    (3, 2, 1), (4, 2, 2),
    (5, 3, 1),
    (6, 4, 1), (7, 4, 2),
    (8, 5, 1),
    (9, 6, 1),
    (10, 7, 1),
    (11, 8, 1);
