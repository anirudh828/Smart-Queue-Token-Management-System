-- Smart Queue Token Management System — Database Schema
-- Run this against MySQL to create the database and tables.

CREATE DATABASE IF NOT EXISTS smart_queue_db;
USE smart_queue_db;

-- Departments table
CREATE TABLE IF NOT EXISTS departments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    code VARCHAR(10) NOT NULL UNIQUE,
    avg_consultation_minutes INT DEFAULT 10,
    location_floor VARCHAR(50) DEFAULT 'Ground Floor',
    is_active TINYINT(1) DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Counters table
CREATE TABLE IF NOT EXISTS counters (
    id INT AUTO_INCREMENT PRIMARY KEY,
    department_id INT NOT NULL,
    counter_number INT NOT NULL,
    status ENUM('active', 'inactive') DEFAULT 'active',
    current_token_id INT DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE,
    UNIQUE KEY unique_counter (department_id, counter_number)
);

-- Patients table
CREATE TABLE IF NOT EXISTS patients (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    age INT NOT NULL,
    gender ENUM('Male', 'Female', 'Other') DEFAULT 'Male',
    phone VARCHAR(20) DEFAULT NULL,
    patient_type ENUM('emergency', 'senior', 'normal') DEFAULT 'normal',
    distance_km FLOAT DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Tokens table
CREATE TABLE IF NOT EXISTS tokens (
    id INT AUTO_INCREMENT PRIMARY KEY,
    token_number VARCHAR(10) NOT NULL,
    patient_id INT NOT NULL,
    department_id INT NOT NULL,
    counter_id INT DEFAULT NULL,
    priority INT NOT NULL DEFAULT 3,       -- 1=Red(Emergency), 2=Yellow(Senior), 3=Green(Normal)
    color ENUM('red', 'yellow', 'green') NOT NULL DEFAULT 'green',
    status ENUM('waiting', 'serving', 'completed', 'cancelled') DEFAULT 'waiting',
    estimated_wait_minutes INT DEFAULT 0,
    travel_time_minutes INT DEFAULT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    called_at TIMESTAMP NULL DEFAULT NULL,
    completed_at TIMESTAMP NULL DEFAULT NULL,
    FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE,
    FOREIGN KEY (department_id) REFERENCES departments(id) ON DELETE CASCADE,
    FOREIGN KEY (counter_id) REFERENCES counters(id) ON DELETE SET NULL
);

-- Seed departments
INSERT INTO departments (name, code, avg_consultation_minutes, location_floor) VALUES
    ('Outpatient Department (OPD)', 'OPD', 12, 'Ground Floor'),
    ('Laboratory', 'LAB', 8, '1st Floor'),
    ('Radiology', 'RAD', 15, '1st Floor'),
    ('Pharmacy', 'PHR', 5, 'Ground Floor'),
    ('Cardiology', 'CRD', 20, '2nd Floor'),
    ('Orthopedics', 'ORT', 18, '2nd Floor'),
    ('ENT', 'ENT', 10, '3rd Floor'),
    ('Dermatology', 'DRM', 10, '3rd Floor');

-- Seed counters (2 counters per department)
INSERT INTO counters (department_id, counter_number) VALUES
    (1, 1), (1, 2),
    (2, 1), (2, 2),
    (3, 1),
    (4, 1), (4, 2),
    (5, 1),
    (6, 1),
    (7, 1),
    (8, 1);
