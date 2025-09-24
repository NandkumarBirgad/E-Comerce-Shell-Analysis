# routes/auth.py - Authentication Routes
from flask import Blueprint, request, jsonify, render_template, redirect, url_for, flash
from flask_login import login_user, logout_user, login_required, current_user
from backend.models import db, User
from datetime import datetime

auth = Blueprint('auth', __name__, url_prefix='/auth')

@auth.route('/login', methods=['GET', 'POST'])
def login():
    """User login"""
    if request.method == 'GET':
        return render_template('login.html')

    # Handle both form data and JSON requests
    if request.is_json:
        data = request.get_json()
        email = data.get('email')
        password = data.get('password')
    else:
        email = request.form.get('email')
        password = request.form.get('password')

    user = User.query.filter_by(email=email).first()

    if user and user.check_password(password):
        # Update last login
        user.last_login = datetime.utcnow()
        db.session.commit()

        login_user(user)
        
        # Handle both JSON and form requests
        if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({
                'success': True,
                'message': 'Login successful',
                'redirect': url_for('main.dashboard'),
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'role': user.role
                }
            })
        else:
            flash('Login successful', 'success')
            return redirect(url_for('main.dashboard'))
    else:
        if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return jsonify({
                'success': False,
                'message': 'Invalid email or password'
            }), 401
        else:
            flash('Invalid email or password', 'danger')
            return redirect(url_for('auth.login'))

@auth.route('/logout')
@login_required
def logout():
    """User logout"""
    logout_user()
    
    # Handle both regular and JSON requests
    if request.is_json or request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return jsonify({
            'success': True,
        'message': 'Logged out successfully',
        'redirect': url_for('main.index')
    })
    else:
        flash('Logged out successfully', 'success')
        return redirect(url_for('main.index'))

@auth.route('/register', methods=['POST'])
def register():
    """User registration"""
    data = request.get_json()

    # Validate input
    required_fields = ['username', 'email', 'password']
    for field in required_fields:
        if not data.get(field):
            return jsonify({
                'success': False,
                'message': f'{field.title()} is required'
            }), 400

    # Check if user already exists
    if User.query.filter_by(email=data['email']).first():
        return jsonify({
            'success': False,
            'message': 'Email already registered'
        }), 400

    if User.query.filter_by(username=data['username']).first():
        return jsonify({
            'success': False,
            'message': 'Username already taken'
        }), 400

    # Create new user
    try:
        user = User(
            username=data['username'],
            email=data['email'],
            role='user'  # Default role
        )
        user.set_password(data['password'])

        db.session.add(user)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Registration successful! Please log in.'
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({
            'success': False,
            'message': 'Registration failed. Please try again.'
        }), 500
