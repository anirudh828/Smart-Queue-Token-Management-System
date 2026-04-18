"""
Token generation and priority logic for Smart Queue Token Management System.
"""

import math
from db import query, execute


def get_priority_from_patient(age, patient_type):
    """
    Determine priority based on patient type and age.
    Returns: (priority_int, color_str)
        1 / 'red'    — Emergency
        2 / 'yellow' — Senior (age >= 60) or explicitly marked senior
        3 / 'green'  — Normal / General
    """
    if patient_type == 'emergency':
        return 1, 'red'
    if patient_type == 'senior' or age >= 60:
        return 2, 'yellow'
    return 3, 'green'


def _next_token_number(color):
    """Get the next sequential token number for a given color today."""
    prefix = color[0].upper()  # R, Y, G
    row = query(
        "SELECT COUNT(*) AS cnt FROM tokens WHERE color = ? AND date(created_at) = date('now', 'localtime')",
        (color,),
        fetchone=True,
    )
    seq = (row['cnt'] if row else 0) + 1
    return f"{prefix}{seq:03d}"


def calculate_wait_time(department_id, priority):
    """
    Estimate waiting time in minutes.
    Formula: (patients_ahead / active_counters) * avg_consultation_time
    Higher-priority patients jump the queue, so we only count patients
    with equal or higher priority that are still waiting.
    """
    dept = query(
        "SELECT avg_consultation_minutes FROM departments WHERE id = ?",
        (department_id,),
        fetchone=True,
    )
    avg_time = dept['avg_consultation_minutes'] if dept else 10

    # Count patients ahead (same or higher priority, still waiting)
    ahead = query(
        "SELECT COUNT(*) AS cnt FROM tokens "
        "WHERE department_id = ? AND status = 'waiting' AND priority <= ?",
        (department_id, priority),
        fetchone=True,
    )
    patients_ahead = ahead['cnt'] if ahead else 0

    # Active counters in this department
    counters = query(
        "SELECT COUNT(*) AS cnt FROM counters "
        "WHERE department_id = ? AND status = 'active'",
        (department_id,),
        fetchone=True,
    )
    active_counters = max(counters['cnt'] if counters else 1, 1)

    wait = math.ceil(patients_ahead / active_counters) * avg_time
    return wait


def estimate_travel_time(distance_km, traffic_factor=1.0):
    """
    Simple travel time estimation.
    Assumes average speed 30 km/h adjusted by traffic factor (1.0 = normal, 2.0 = heavy).
    Returns minutes.
    """
    if not distance_km or distance_km <= 0:
        return None
    avg_speed = 30  # km/h
    hours = (distance_km / avg_speed) * traffic_factor
    return math.ceil(hours * 60)


def generate_token(patient_id, department_id, age, patient_type, distance_km=None):
    """
    Full token generation pipeline:
    1. Determine priority & color
    2. Generate token number
    3. Calculate estimated wait time
    4. Optionally calculate travel time
    5. Insert token into DB
    Returns the created token dict.
    """
    priority, color = get_priority_from_patient(age, patient_type)
    token_number = _next_token_number(color)
    wait_time = calculate_wait_time(department_id, priority)
    travel_time = estimate_travel_time(distance_km) if distance_km else None

    token_id = execute(
        "INSERT INTO tokens (token_number, patient_id, department_id, priority, color, "
        "status, estimated_wait_minutes, travel_time_minutes) "
        "VALUES (?, ?, ?, ?, ?, 'waiting', ?, ?)",
        (token_number, patient_id, department_id, priority, color, wait_time, travel_time),
    )

    return {
        'id': token_id,
        'token_number': token_number,
        'priority': priority,
        'color': color,
        'estimated_wait_minutes': wait_time,
        'travel_time_minutes': travel_time,
    }


def call_next_patient(department_id, counter_id):
    """
    Call the next waiting patient for a department/counter.
    Priority order: 1 (red) → 2 (yellow) → 3 (green), then FIFO within same priority.
    Returns the token dict or None.
    """
    # First, complete any currently serving token on this counter
    execute(
        "UPDATE tokens SET status = 'completed', completed_at = datetime('now', 'localtime') "
        "WHERE counter_id = ? AND status = 'serving'",
        (counter_id,),
    )

    # Find the next waiting token
    token = query(
        "SELECT * FROM tokens WHERE department_id = ? AND status = 'waiting' "
        "ORDER BY priority ASC, created_at ASC LIMIT 1",
        (department_id,),
        fetchone=True,
    )

    if not token:
        # Clear counter
        execute("UPDATE counters SET current_token_id = NULL WHERE id = ?", (counter_id,))
        return None

    # Mark as serving
    execute(
        "UPDATE tokens SET status = 'serving', counter_id = ?, called_at = datetime('now', 'localtime') WHERE id = ?",
        (counter_id, token['id']),
    )
    execute(
        "UPDATE counters SET current_token_id = ? WHERE id = ?",
        (token['id'], counter_id),
    )

    return token


def call_specific_patient(token_id):
    """
    Call a specific waiting patient and assign to an active counter in their department.
    """
    token = query("SELECT * FROM tokens WHERE id = ?", (token_id,), fetchone=True)
    if not token or token['status'] != 'waiting':
        return False

    # Find the best counter: prefer empty active counters, otherwise just take the first active one
    counter = query(
        "SELECT * FROM counters WHERE department_id = ? AND status = 'active' "
        "ORDER BY current_token_id IS NULL DESC, id ASC LIMIT 1",
        (token['department_id'],),
        fetchone=True,
    )

    if not counter:
        return False  # No active counters for this department

    counter_id = counter['id']

    # Complete any currently serving token on this counter
    if counter['current_token_id']:
        execute(
            "UPDATE tokens SET status = 'completed', completed_at = datetime('now', 'localtime') "
            "WHERE counter_id = ? AND status = 'serving'",
            (counter_id,),
        )

    # Mark as serving
    execute(
        "UPDATE tokens SET status = 'serving', counter_id = ?, called_at = datetime('now', 'localtime') WHERE id = ?",
        (counter_id, token_id),
    )
    execute(
        "UPDATE counters SET current_token_id = ? WHERE id = ?",
        (token_id, counter_id),
    )

    return True


def complete_token(token_id):
    """Mark a token as completed."""
    execute(
        "UPDATE tokens SET status = 'completed', completed_at = datetime('now', 'localtime') WHERE id = ?",
        (token_id,),
    )
    # Clear counter reference
    execute(
        "UPDATE counters SET current_token_id = NULL WHERE current_token_id = ?",
        (token_id,),
    )


def cancel_token(token_id):
    """Cancel a token."""
    execute(
        "UPDATE tokens SET status = 'cancelled' WHERE id = ?",
        (token_id,),
    )
    execute(
        "UPDATE counters SET current_token_id = NULL WHERE current_token_id = ?",
        (token_id,),
    )


def clear_all_tokens():
    """Clear all tokens and reset counters."""
    execute("DELETE FROM tokens")
    execute("UPDATE counters SET current_token_id = NULL")
    # Also clear patients if we want a fresh start
    execute("DELETE FROM patients")
