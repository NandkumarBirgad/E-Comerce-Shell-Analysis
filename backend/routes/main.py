# routes/main.py - Main Routes
from flask import Blueprint, render_template, request, jsonify, send_file, redirect, url_for, send_from_directory
from flask_login import login_required, current_user
from backend.models import db, Order, Customer, Product, Category, OrderItem
from sqlalchemy import func, extract
from datetime import datetime
import os

main = Blueprint('main', __name__)

@main.route('/')
def index():
    """Landing page"""
    if current_user.is_authenticated:
        return redirect(url_for('main.dashboard'))
    return render_template('index.html')

@main.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard page"""
    return render_template('Dashboard.html')

@main.route('/frontend/<path:filename>')
def frontend_files(filename):
    """Serve files from the Frontend folder"""
    frontend_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'Frontend')
    return send_from_directory(frontend_dir, filename)

@main.route('/static/<path:filename>')
def static_files(filename):
    """Serve static files from the Frontend folder"""
    frontend_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'Frontend')
    return send_from_directory(frontend_dir, filename)
