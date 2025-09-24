# routes/admin.py - Admin Routes
from flask import Blueprint, request, jsonify, render_template, send_file
from flask_login import login_required, current_user
from functools import wraps
from backend.models import db, Product, Category, Customer, Order, DataUpload
from werkzeug.utils import secure_filename
import os
import pandas as pd
from datetime import datetime

admin = Blueprint('admin', __name__, url_prefix='/admin')

def admin_required(f):
    """Decorator to require admin role"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            return jsonify({'error': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated_function

@admin.route('/upload')
@login_required
@admin_required
def upload_page():
    """Data upload page"""
    return render_template('upload.html')

@admin.route('/products')
@login_required
@admin_required
def products_page():
    """Products management page"""
    return render_template('products.html')

@admin.route('/customers')
@login_required
@admin_required
def customers_page():
    """Customers management page"""
    return render_template('customers.html')

@admin.route('/reports')
@login_required
@admin_required
def reports_page():
    """Reports page"""
    return render_template('reports.html')

@admin.route('/settings')
@login_required
@admin_required
def settings_page():
    """Admin settings page"""
    return render_template('settings.html')
