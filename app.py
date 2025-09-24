# app.py - Main Application Entry Point
from flask import Flask
from flask_login import LoginManager
from backend.config import config
from backend.models import db, User
import os
from jinja2 import ChoiceLoader, FileSystemLoader

def create_app(config_name=None):
    """Application factory pattern"""
    if config_name is None:
        config_name = os.environ.get('FLASK_CONFIG', 'development')
    
    app = Flask(__name__, 
                static_folder='Frontend')
    
    # Set up multiple template folders
    template_folders = ['backend/templates', 'Frontend']
    app.jinja_loader = ChoiceLoader([
        FileSystemLoader(os.path.join(app.root_path, folder)) for folder in template_folders
    ])
    
    app.config.from_object(config[config_name])
    
    # Initialize extensions
    db.init_app(app)
    
    # Initialize Flask-Login
    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'auth.login'
    login_manager.login_message = 'Please log in to access this page.'
    login_manager.login_message_category = 'info'
    
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))
    
    # Register blueprints
    from backend.routes.main import main as main_blueprint
    from backend.routes.auth import auth as auth_blueprint
    from backend.routes.admin import admin as admin_blueprint
    from backend.routes.api import api as api_blueprint
    
    app.register_blueprint(main_blueprint)
    app.register_blueprint(auth_blueprint)
    app.register_blueprint(admin_blueprint)
    app.register_blueprint(api_blueprint)
    
    # Create default admin user if it doesn't exist
    with app.app_context():
        # Create database tables
        db.create_all()
        
        # Create upload directory
        upload_dir = app.config['UPLOAD_FOLDER']
        if not os.path.exists(upload_dir):
            os.makedirs(upload_dir)
            
        # Create default admin user
        admin_user = User.query.filter_by(email='admin@example.com').first()
        if not admin_user:
            admin_user = User(
                username='admin',
                email='admin@example.com',
                role='admin'
            )
            admin_user.set_password('admin123')
            db.session.add(admin_user)
            db.session.commit()
            print("Default admin user created: admin@example.com / admin123")
    
    return app

# For debugging and development
if __name__ == '__main__':
    app = create_app()
    app.run(debug=True, host='0.0.0.0', port=5000)