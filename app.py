"""
Smart Queue Token Management System — Main Flask Application (SQLite Version)
"""

import functools
import hashlib
import os
from flask import Flask, render_template, request, redirect, url_for, jsonify, session, flash
from db import query, execute, init_db
from ai_triage import get_ai_triage

from token_logic import (
    generate_token,
    call_next_patient,
    call_specific_patient,
    complete_token,
    cancel_token,
    clear_all_tokens,
    calculate_wait_time,
    estimate_travel_time,
)

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'smartqueue2026secretkey')


# ─────────────────────────────────────────────
# ADMIN AUTH HELPERS
# ─────────────────────────────────────────────

def hash_password(password):
    """Hash a password with SHA-256 (simple approach for this project)."""
    return hashlib.sha256(password.encode('utf-8')).hexdigest()


def admin_required(f):
    """Decorator to protect admin routes. Redirects to login if not authenticated."""
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('admin_logged_in'):
            flash('Please log in to access the admin panel.', 'warning')
            return redirect(url_for('admin_login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function


def ensure_default_admin():
    """Create a default admin user if no admin users exist."""
    row = query("SELECT COUNT(*) AS cnt FROM admin_users", fetchone=True)
    if row and row['cnt'] == 0:
        execute(
            "INSERT INTO admin_users (username, password_hash) VALUES (?, ?)",
            ('admin', hash_password('admin123')),
        )
        print("Default admin user created — username: admin, password: admin123")


# ─────────────────────────────────────────────
# PATIENT-FACING ROUTES
# ─────────────────────────────────────────────

import re

def is_emergency(text):
    """Check if the symptoms indicate an emergency."""
    emergency_keywords = [
        # General urgency
        'emergency', 'severe', 'critical', 'urgent', 'extreme', 'unbearable', 'sudden',
        
        # Cardiac & Respiratory
        'heart attack', 'cardiac arrest', 'myocardial', 'infarction', 'chest pain', 'angina', 'palpitation', 'arrhythmia', 'tachycardia',
        'breathing', 'breath', 'choking', 'asthma', 'anaphylaxis', 'allergic reaction', 'airway', 'wheezing', 'suffocat',
        
        # Neurological
        'stroke', 'seizure', 'fits', 'convulsion', 'paralyzed', 'paralysis', 
        'unresponsive', 'coma', 'fainted', 'passed out', 'unconscious', 'collapse',
        
        # Trauma & Bleeding
        'bleeding', 'blood', 'hemorrhage', 'accident', 'trauma', 'crash', 
        'gunshot', 'stab', 'penetrating', 'wound', 'severed', 'amputat', 'broken neck', 'spine',
        'burn', 'head injury', 'concussion',
        
        # Other critical
        'poison', 'overdose', 'suicide', 'toxic', 'arrest', 'shock'
    ]
    text = text.lower()
    for word in emergency_keywords:
        if re.search(r'\b' + word + r'\b', text):
            return True
    return False

def match_department(issue_text, departments):
    """
    Match patient symptoms to the most relevant department.
    Returns the department_id. Falls back to OPD.
    """
    text = issue_text.lower()
    
    keywords = {
        'Cardiology': ['heart', 'chest', 'pulse', 'attack', 'palpitation', 'breath'],
        'Orthopedics': ['bone', 'joint', 'fracture', 'broken', 'leg', 'arm', 'back', 'knee', 'spine', 'muscle', 'sprain', 'pain'],
        'ENT': ['ear', 'nose', 'throat', 'hearing', 'cough', 'cold', 'tonsil', 'sneezing', 'sinus'],
        'Dermatology': ['skin', 'rash', 'itch', 'burn', 'acne', 'hair', 'psoriasis', 'eczema', 'spot', 'mole'],
        'Radiology': ['x-ray', 'scan', 'mri', 'ultrasound', 'ct'],
    }
    
    scores = {name: 0 for name in keywords}
    for dept, words in keywords.items():
        for w in words:
            if re.search(r'\b' + w + r'\b', text):
                scores[dept] += 1
                
    best_dept = max(scores, key=scores.get)
    if scores[best_dept] > 0:
        for d in departments:
            if best_dept.lower() in d['name'].lower() or best_dept.lower() in d['code'].lower():
                return d['id']
                
    # Fallback to OPD
    for d in departments:
        if 'opd' in d['code'].lower() or 'outpatient' in d['name'].lower():
            return d['id']
            
    return departments[0]['id'] if departments else 1

@app.route('/')
def index():
    """Landing page with live stats."""
    stats = {
        'total_today': 0,
        'waiting': 0,
        'serving': 0,
        'completed': 0,
    }
    row = query(
        "SELECT "
        "  COUNT(*) AS total_today, "
        "  SUM(status='waiting') AS waiting, "
        "  SUM(status='serving') AS serving, "
        "  SUM(status='completed') AS completed "
        "FROM tokens WHERE date(created_at) = date('now', 'localtime')",
        fetchone=True,
    )
    if row and row['total_today']:
        stats = {
            'total_today': int(row['total_today']),
            'waiting': int(row['waiting'] or 0),
            'serving': int(row['serving'] or 0),
            'completed': int(row['completed'] or 0),
        }

    departments = query("SELECT * FROM departments WHERE is_active = 1 ORDER BY name")
    return render_template('index.html', stats=stats, departments=departments)


@app.route('/register', methods=['GET', 'POST'])
def register():
    """Patient registration form & token generation."""
    departments = query("SELECT * FROM departments WHERE is_active = 1 ORDER BY name")

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        age = int(request.form.get('age', 0))
        gender = request.form.get('gender', 'Male')
        phone = request.form.get('phone', '').strip()
        
        issue_text = request.form.get('issue', '').strip()

        # 1. Try AI Triage first
        ai_result = get_ai_triage(issue_text, departments)
        
        if ai_result:
            print(f"DEBUG: AI Triage used successfully for: '{issue_text}'")
            # Set Department based on AI
            dept_code = ai_result.get('department_code', '')
            matched_dept = next((d for d in departments if d['code'] == dept_code), None)
            department_id = matched_dept['id'] if matched_dept else departments[0]['id']
            
            # Set Priority based on AI
            ai_priority = ai_result.get('priority', 'normal')
            if age >= 60 and ai_priority != 'emergency':
                patient_type = 'senior'
            else:
                patient_type = ai_priority
        else:
            print(f"DEBUG: Falling back to Keyword Matching for: '{issue_text}'")
            # 2. Fallback to keyword matching
            department_id = match_department(issue_text, departments)
    
            patient_type = 'normal'
            if age >= 60:
                patient_type = 'senior'
            if is_emergency(issue_text):
                patient_type = 'emergency'

        # Insert patient
        patient_id = execute(
            "INSERT INTO patients (name, age, gender, phone, patient_type) "
            "VALUES (?, ?, ?, ?, ?)",
            (name, age, gender, phone, patient_type),
        )

        # Generate token
        token = generate_token(patient_id, department_id, age, patient_type)

        return redirect(url_for('token_receipt', token_id=token['id']))

    return render_template('register.html', departments=departments)


@app.route('/token/<int:token_id>')
def token_receipt(token_id):
    """Token receipt page showing token details."""
    token = query(
        "SELECT t.*, p.name AS patient_name, p.age, p.patient_type, "
        "d.name AS department_name, d.location_floor "
        "FROM tokens t "
        "JOIN patients p ON t.patient_id = p.id "
        "JOIN departments d ON t.department_id = d.id "
        "WHERE t.id = ?",
        (token_id,),
        fetchone=True,
    )
    if not token:
        return "Token not found", 404

    # Count position in queue
    position = query(
        "SELECT COUNT(*) AS pos FROM tokens "
        "WHERE department_id = ? AND status = 'waiting' "
        "AND (priority < ? OR (priority = ? AND created_at < ?))",
        (token['department_id'], token['priority'], token['priority'], token['created_at']),
        fetchone=True,
    )
    token['queue_position'] = (position['pos'] if position else 0) + 1

    return render_template('token.html', token=token)


@app.route('/queue-status')
def queue_status():
    """Public queue status page."""
    departments = query("SELECT * FROM departments WHERE is_active = 1 ORDER BY name")
    dept_id = request.args.get('department_id', type=int)

    serving = []
    waiting = []

    if dept_id:
        serving = query(
            "SELECT t.*, p.name AS patient_name, c.counter_number "
            "FROM tokens t "
            "JOIN patients p ON t.patient_id = p.id "
            "LEFT JOIN counters c ON t.counter_id = c.id "
            "WHERE t.department_id = ? AND t.status = 'serving' "
            "ORDER BY c.counter_number",
            (dept_id,),
        )
        waiting = query(
            "SELECT t.*, p.name AS patient_name "
            "FROM tokens t "
            "JOIN patients p ON t.patient_id = p.id "
            "WHERE t.department_id = ? AND t.status = 'waiting' "
            "ORDER BY t.priority ASC, t.created_at ASC",
            (dept_id,),
        )
    else:
        serving = query(
            "SELECT t.*, p.name AS patient_name, c.counter_number, d.name AS department_name "
            "FROM tokens t "
            "JOIN patients p ON t.patient_id = p.id "
            "LEFT JOIN counters c ON t.counter_id = c.id "
            "JOIN departments d ON t.department_id = d.id "
            "WHERE t.status = 'serving' "
            "ORDER BY d.name, c.counter_number",
        )
        waiting = query(
            "SELECT t.*, p.name AS patient_name, d.name AS department_name "
            "FROM tokens t "
            "JOIN patients p ON t.patient_id = p.id "
            "JOIN departments d ON t.department_id = d.id "
            "WHERE t.status = 'waiting' "
            "ORDER BY t.priority ASC, t.created_at ASC LIMIT 50",
        )

    return render_template(
        'queue_status.html',
        departments=departments,
        selected_dept=dept_id,
        serving=serving,
        waiting=waiting,
    )


# ─────────────────────────────────────────────
# HOSPITAL DISPLAY BOARD
# ─────────────────────────────────────────────

@app.route('/display')
def display():
    """Full-screen hospital display board."""
    counters = query(
        "SELECT c.id, c.counter_number, c.status, d.name AS department_name, d.code AS dept_code, "
        "t.token_number, t.color, p.name AS patient_name "
        "FROM counters c "
        "JOIN departments d ON c.department_id = d.id "
        "LEFT JOIN tokens t ON c.current_token_id = t.id "
        "LEFT JOIN patients p ON t.patient_id = p.id "
        "WHERE c.status = 'active' "
        "ORDER BY d.name, c.counter_number"
    )

    # Next in line per department
    departments = query("SELECT * FROM departments WHERE is_active = 1 ORDER BY name")
    next_tokens = {}
    for dept in departments:
        nxt = query(
            "SELECT t.token_number, t.color FROM tokens t "
            "WHERE t.department_id = ? AND t.status = 'waiting' "
            "ORDER BY t.priority ASC, t.created_at ASC LIMIT 1",
            (dept['id'],),
            fetchone=True,
        )
        if nxt:
            next_tokens[dept['id']] = nxt

    return render_template('display.html', counters=counters, departments=departments, next_tokens=next_tokens)


# ─────────────────────────────────────────────
# ADMIN AUTH ROUTES
# ─────────────────────────────────────────────

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    """Admin login page."""
    if session.get('admin_logged_in'):
        return redirect(url_for('admin_dashboard'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = query(
            "SELECT * FROM admin_users WHERE username = ? AND password_hash = ?",
            (username, hash_password(password)),
            fetchone=True,
        )

        if user:
            session['admin_logged_in'] = True
            session['admin_username'] = username
            flash('Logged in successfully!', 'success')
            next_url = request.args.get('next', url_for('admin_dashboard'))
            return redirect(next_url)
        else:
            flash('Invalid username or password.', 'error')

    return render_template('admin/login.html')


@app.route('/admin/logout')
def admin_logout():
    """Log out the admin."""
    session.pop('admin_logged_in', None)
    session.pop('admin_username', None)
    flash('Logged out successfully.', 'success')
    return redirect(url_for('index'))


# ─────────────────────────────────────────────
# ADMIN ROUTES (Protected)
# ─────────────────────────────────────────────

@app.route('/admin')
@admin_required
def admin_dashboard():
    """Admin dashboard with stats and queue table."""
    stats = {'total_today': 0, 'waiting': 0, 'serving': 0, 'completed': 0, 'cancelled': 0}
    row = query(
        "SELECT "
        "  COUNT(*) AS total_today, "
        "  SUM(status='waiting') AS waiting, "
        "  SUM(status='serving') AS serving, "
        "  SUM(status='completed') AS completed, "
        "  SUM(status='cancelled') AS cancelled "
        "FROM tokens WHERE date(created_at) = date('now', 'localtime')",
        fetchone=True,
    )
    if row and row['total_today']:
        stats = {
            'total_today': int(row['total_today']),
            'waiting': int(row['waiting'] or 0),
            'serving': int(row['serving'] or 0),
            'completed': int(row['completed'] or 0),
            'cancelled': int(row['cancelled'] or 0),
        }

    tokens = query(
        "SELECT t.*, p.name AS patient_name, p.age, p.patient_type, "
        "d.name AS department_name, c.counter_number "
        "FROM tokens t "
        "JOIN patients p ON t.patient_id = p.id "
        "JOIN departments d ON t.department_id = d.id "
        "LEFT JOIN counters c ON t.counter_id = c.id "
        "WHERE date(t.created_at) = date('now', 'localtime') "
        "ORDER BY t.status = 'serving' DESC, t.status = 'waiting' DESC, t.priority ASC, t.created_at ASC"
    )

    departments = query("SELECT * FROM departments WHERE is_active = 1 ORDER BY name")

    return render_template('admin/dashboard.html', stats=stats, tokens=tokens, departments=departments)


@app.route('/admin/counters')
@admin_required
def admin_counters():
    """Counter management page."""
    counters = query(
        "SELECT c.*, d.name AS department_name, d.code AS dept_code, "
        "t.token_number, t.color "
        "FROM counters c "
        "JOIN departments d ON c.department_id = d.id "
        "LEFT JOIN tokens t ON c.current_token_id = t.id "
        "ORDER BY d.name, c.counter_number"
    )
    departments = query("SELECT * FROM departments ORDER BY name")
    return render_template('admin/counters.html', counters=counters, departments=departments)


@app.route('/admin/counter/toggle/<int:counter_id>', methods=['POST'])
@admin_required
def toggle_counter(counter_id):
    """Toggle a counter active/inactive."""
    counter = query("SELECT * FROM counters WHERE id = ?", (counter_id,), fetchone=True)
    if counter:
        new_status = 'inactive' if counter['status'] == 'active' else 'active'
        execute("UPDATE counters SET status = ? WHERE id = ?", (new_status, counter_id))
    return redirect(url_for('admin_counters'))


@app.route('/admin/counter/add', methods=['POST'])
@admin_required
def add_counter():
    """Add a new counter to a department."""
    department_id = int(request.form.get('department_id', 1))
    # Find next counter number
    row = query(
        "SELECT MAX(counter_number) AS max_num FROM counters WHERE department_id = ?",
        (department_id,),
        fetchone=True,
    )
    next_num = (row['max_num'] or 0) + 1
    execute(
        "INSERT INTO counters (department_id, counter_number) VALUES (?, ?)",
        (department_id, next_num),
    )
    return redirect(url_for('admin_counters'))


@app.route('/admin/counter/remove/<int:counter_id>', methods=['POST'])
@admin_required
def remove_counter(counter_id):
    """Remove a counter permanently."""
    counter = query("SELECT * FROM counters WHERE id = ?", (counter_id,), fetchone=True)
    if counter:
        if counter['current_token_id']:
            flash('Cannot remove counter while it is serving a patient. Complete or cancel the token first.', 'error')
        else:
            execute("DELETE FROM counters WHERE id = ?", (counter_id,))
            flash(f'Counter #{counter["counter_number"]} removed successfully.', 'success')
    return redirect(url_for('admin_counters'))


@app.route('/admin/call-next', methods=['POST'])
@admin_required
def admin_call_next():
    """Call the next patient for a given counter."""
    counter_id = int(request.form.get('counter_id'))
    counter = query(
        "SELECT c.*, d.id AS dept_id FROM counters c JOIN departments d ON c.department_id = d.id WHERE c.id = ?",
        (counter_id,),
        fetchone=True,
    )
    if counter:
        call_next_patient(counter['dept_id'], counter_id)
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/call/<int:token_id>', methods=['POST'])
@admin_required
def admin_call_specific(token_id):
    """Call a specific token and assign it to an available counter."""
    success = call_specific_patient(token_id)
    if not success:
        flash("Could not call patient. Ensure there is an active counter for this department.", "error")
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/complete/<int:token_id>', methods=['POST'])
@admin_required
def admin_complete(token_id):
    """Mark a token as completed."""
    complete_token(token_id)
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/cancel/<int:token_id>', methods=['POST'])
@admin_required
def admin_cancel(token_id):
    """Cancel a token."""
    cancel_token(token_id)
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/clear-tokens', methods=['POST'])
@admin_required
def admin_clear_tokens():
    """Clear all tokens and reset the queue."""
    clear_all_tokens()
    flash('All tokens have been cleared and the queue reset.', 'success')
    return redirect(url_for('admin_dashboard'))


# ─────────────────────────────────────────────
# API ROUTES (for AJAX / real-time polling)
# ─────────────────────────────────────────────

@app.route('/api/counters')
def api_counters():
    """JSON list of active counters (for admin dropdown)."""
    counters = query(
        "SELECT c.id, c.counter_number, c.status, d.name AS department_name, "
        "t.token_number "
        "FROM counters c "
        "JOIN departments d ON c.department_id = d.id "
        "LEFT JOIN tokens t ON c.current_token_id = t.id "
        "WHERE c.status = 'active' "
        "ORDER BY d.name, c.counter_number"
    )
    return jsonify(counters)


@app.route('/api/queue-status')
def api_queue_status():
    """JSON endpoint for queue status (used by display board auto-refresh)."""
    counters = query(
        "SELECT c.id, c.counter_number, c.status, d.name AS department_name, d.code AS dept_code, "
        "t.token_number, t.color, p.name AS patient_name "
        "FROM counters c "
        "JOIN departments d ON c.department_id = d.id "
        "LEFT JOIN tokens t ON c.current_token_id = t.id "
        "LEFT JOIN patients p ON t.patient_id = p.id "
        "WHERE c.status = 'active' "
        "ORDER BY d.name, c.counter_number"
    )

    waiting = query(
        "SELECT t.token_number, t.color, t.priority, d.name AS department_name "
        "FROM tokens t "
        "JOIN departments d ON t.department_id = d.id "
        "WHERE t.status = 'waiting' "
        "ORDER BY t.priority ASC, t.created_at ASC LIMIT 20"
    )

    stats_row = query(
        "SELECT COUNT(*) AS total, SUM(status='waiting') AS waiting, "
        "SUM(status='serving') AS serving, SUM(status='completed') AS completed "
        "FROM tokens WHERE date(created_at) = date('now', 'localtime')",
        fetchone=True,
    )

    return jsonify({
        'counters': counters,
        'waiting': waiting,
        'stats': {
            'total': int(stats_row['total'] or 0),
            'waiting': int(stats_row['waiting'] or 0),
            'serving': int(stats_row['serving'] or 0),
            'completed': int(stats_row['completed'] or 0),
        } if stats_row else {},
    })


@app.route('/api/estimated-time')
def api_estimated_time():
    """Calculate estimated wait time for a department and priority."""
    department_id = request.args.get('department_id', type=int, default=1)
    priority = request.args.get('priority', type=int, default=3)
    distance_km = request.args.get('distance_km', type=float, default=0)

    wait = calculate_wait_time(department_id, priority)
    travel = estimate_travel_time(distance_km) if distance_km else None

    return jsonify({
        'estimated_wait_minutes': wait,
        'travel_time_minutes': travel,
        'total_minutes': wait + (travel or 0),
    })


# ─────────────────────────────────────────────
if __name__ == '__main__':
    print("Initializing SQLite Database...")
    init_db()
    ensure_default_admin()
    print("Database ready. Starting local server...")
    app.run(debug=True, host='0.0.0.0', port=5000)
