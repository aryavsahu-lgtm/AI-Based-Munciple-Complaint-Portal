from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db
from pymongo.errors import DuplicateKeyError

# Define the authentication blueprint
auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """
    Handle user registration.
    - Validates matching passwords
    - Hashes password for security
    - Checks for existing username/email
    """
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        
        if password != confirm_password:
            flash('Passwords do not match!', 'danger')
            return redirect(url_for('auth.register'))
        
        db = get_db()
        
        try:
            hashed_password = generate_password_hash(password)
            # SECURITY: Strictly control admin account creation
            # SECURITY: Strictly control admin account creation
            is_admin = False
            if username.lower() == 'admin':
                # Check if an admin already exists to prevent hijacking
                existing_admin = db.execute("SELECT id FROM users WHERE is_admin = 1").fetchone()
                if not existing_admin:
                    is_admin = True
                else:
                    flash('An administrator already exists. Please register as a Citizen.', 'warning')
                    return redirect(url_for('auth.register'))
            
            # Explicitly cast to bool to satisfy MongoDB schema validation
            is_admin_bool = bool(is_admin)

            db.execute(
                "INSERT INTO users (username, email, password, is_admin) VALUES (?, ?, ?, ?)",
                (username, email, hashed_password, is_admin_bool)
            )
            # Get last row id for syncing
            sqlite_user_id = db.execute("SELECT last_insert_rowid()").fetchone()[0]
            db.commit()


            flash('Registration successful! Please login.', 'success')
            return redirect(url_for('auth.login'))
        except (DuplicateKeyError, Exception) as e:
            if 'duplicate' in str(e).lower() or 'IntegrityError' in str(e) or isinstance(e, DuplicateKeyError):
                flash('Username or email already exists!', 'danger')
            else:
                flash(f'Registration error: {e}', 'danger')
    
    return render_template('register.html')

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """
    Handle user login.
    - Allows login with either Username or Email
    - Verifies password hash
    - Sets session variables
    - Enforces role-based login (Citizen vs Admin/Official)
    """
    role = request.args.get('role', 'Citizen')  # Default to 'Citizen'
    
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        db = get_db()
        # Allow login with either username or email
        user = db.execute("SELECT * FROM users WHERE username = ? OR email = ?", (username, username)).fetchone()
        
        if user and check_password_hash(user['password'], password):
            # Role Enforcement
            is_admin = user['is_admin']
            
            if role == 'Admin' and not is_admin:
                flash('Access Denied: You do not have administrator privileges.', 'danger')
                return render_template('login.html', role=role)
            
            elif role == 'Citizen' and is_admin:
                # Optional: Decide if admins can login as citizens. 
                # For strict separation:
                flash('Please use the Official Login page.', 'warning')
                return redirect(url_for('auth.login', role='Admin'))

            session['user_id'] = user['id']
            session['username'] = user['username']
            session['is_admin'] = is_admin
            session['tracking_consent'] = bool(user['tracking_consent'])
            
            if is_admin:
                return redirect(url_for('complaints.admin_dashboard'))
            else:
                return redirect(url_for('complaints.user_dashboard'))
        else:
            flash('Invalid username or password!', 'danger')
    
    return render_template('login.html', role=role)

@auth_bp.route('/logout')
def logout():
    """Clear session and logout user"""
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))
