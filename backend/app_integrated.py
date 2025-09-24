# app_integrated.py - Integrated Flask Application with Frontend
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, flash, send_file, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import pandas as pd
import os
from datetime import datetime, timedelta
import json
from functools import wraps
import io
import csv
from sqlalchemy import func, extract
import tempfile
import sys

# Add parent directory to path to import frontend
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Initialize Flask app
app = Flask(__name__, static_folder='../Frontend', template_folder='../Frontend')
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///ecommerce_analytics.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Initialize extensions
db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Database Models (simplified for integration)
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), default='user')  # 'admin' or 'user'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Customer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    city = db.Column(db.String(50))
    country = db.Column(db.String(50))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationship
    orders = db.relationship('Order', backref='customer', lazy=True)

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True)
    description = db.Column(db.Text)
    
    # Relationship
    products = db.relationship('Product', backref='category', lazy=True)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    cost = db.Column(db.Numeric(10, 2))
    stock_quantity = db.Column(db.Integer, default=0)
    sku = db.Column(db.String(50), unique=True)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    status = db.Column(db.String(20), default='active')  # active, inactive, discontinued
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationship
    order_items = db.relationship('OrderItem', backref='product', lazy=True)

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(50), unique=True, nullable=False)
    customer_id = db.Column(db.Integer, db.ForeignKey('customer.id'), nullable=False)
    order_date = db.Column(db.DateTime, default=datetime.utcnow)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)
    status = db.Column(db.String(20), default='pending')  # pending, processing, shipped, delivered, cancelled
    payment_method = db.Column(db.String(50))
    shipping_address = db.Column(db.Text)
    
    # Relationship
    order_items = db.relationship('OrderItem', backref='order', lazy=True, cascade='all, delete-orphan')

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    total_price = db.Column(db.Numeric(10, 2), nullable=False)

class DataUpload(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(255), nullable=False)
    file_type = db.Column(db.String(10), nullable=False)
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    records_processed = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='processing')  # processing, completed, failed

# Login Manager
@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Decorators
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            return jsonify({'error': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated_function

# Helper Functions
def allowed_file(filename):
    ALLOWED_EXTENSIONS = {'csv', 'xlsx', 'xls'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def generate_order_number():
    """Generate unique order number"""
    import uuid
    return f"ORD-{str(uuid.uuid4())[:8].upper()}"

def process_csv_data(file_path, file_type):
    """Process uploaded CSV/Excel data"""
    try:
        if file_type in ['xlsx', 'xls']:
            df = pd.read_excel(file_path)
        else:
            df = pd.read_csv(file_path)
        
        # Expected columns: order_id, customer_name, customer_email, product_name, 
        # category, quantity, price, order_date
        required_columns = ['customer_name', 'customer_email', 'product_name', 
                          'category', 'quantity', 'price', 'order_date']
        
        # Check if all required columns exist
        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            return False, f"Missing columns: {', '.join(missing_columns)}"
        
        processed_records = 0
        
        for _, row in df.iterrows():
            try:
                # Create or get customer
                customer = Customer.query.filter_by(email=row['customer_email']).first()
                if not customer:
                    customer = Customer(
                        name=row['customer_name'],
                        email=row['customer_email']
                    )
                    db.session.add(customer)
                    db.session.flush()  # To get the ID
                
                # Create or get category
                category = Category.query.filter_by(name=row['category']).first()
                if not category:
                    category = Category(name=row['category'])
                    db.session.add(category)
                    db.session.flush()
                
                # Create or get product
                product = Product.query.filter_by(name=row['product_name']).first()
                if not product:
                    product = Product(
                        name=row['product_name'],
                        price=float(row['price']),
                        category_id=category.id,
                        sku=f"SKU-{row['product_name'][:3].upper()}-{len(Product.query.all()) + 1:03d}"
                    )
                    db.session.add(product)
                    db.session.flush()
                
                # Parse order date
                if isinstance(row['order_date'], str):
                    order_date = pd.to_datetime(row['order_date'])
                else:
                    order_date = row['order_date']
                
                # Create order
                order = Order(
                    order_number=generate_order_number(),
                    customer_id=customer.id,
                    order_date=order_date,
                    total_amount=float(row['quantity']) * float(row['price']),
                    status='completed'
                )
                db.session.add(order)
                db.session.flush()
                
                # Create order item
                order_item = OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    quantity=int(row['quantity']),
                    unit_price=float(row['price']),
                    total_price=float(row['quantity']) * float(row['price'])
                )
                db.session.add(order_item)
                
                processed_records += 1
                
            except Exception as e:
                print(f"Error processing row: {e}")
                continue
        
        db.session.commit()
        return True, f"Successfully processed {processed_records} records"
        
    except Exception as e:
        db.session.rollback()
        return False, f"Error processing file: {str(e)}"

# Routes
@app.route('/')
def index():
    """Serve the main dashboard"""
    return send_from_directory('../Frontend', 'Dashboard.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login"""
    if request.method == 'POST':
        data = request.get_json()
        email = data.get('email')
        password = data.get('password')
        
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            login_user(user)
            return jsonify({
                'success': True,
                'message': 'Login successful',
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'role': user.role
                }
            })
        else:
            return jsonify({'success': False, 'message': 'Invalid credentials'}), 401
    
    return jsonify({'error': 'Method not allowed'}), 405

@app.route('/logout')
@login_required
def logout():
    """User logout"""
    logout_user()
    return jsonify({'success': True, 'message': 'Logged out successfully'})

@app.route('/register', methods=['POST'])
def register():
    """User registration"""
    data = request.get_json()
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')
    
    # Check if user already exists
    if User.query.filter_by(email=email).first():
        return jsonify({'success': False, 'message': 'Email already registered'}), 400
    
    if User.query.filter_by(username=username).first():
        return jsonify({'success': False, 'message': 'Username already taken'}), 400
    
    # Create new user
    user = User(username=username, email=email)
    user.set_password(password)
    
    db.session.add(user)
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Registration successful'})

@app.route('/api/dashboard-stats')
@login_required
def dashboard_stats():
    """Get dashboard statistics"""
    try:
        # Calculate total sales
        total_sales = db.session.query(func.sum(Order.total_amount)).scalar() or 0
        
        # Calculate total orders
        total_orders = Order.query.count()
        
        # Calculate total customers
        total_customers = Customer.query.count()
        
        # Calculate average order value
        avg_order_value = total_sales / total_orders if total_orders > 0 else 0
        
        # Get monthly sales data for chart
        monthly_sales = db.session.query(
            extract('month', Order.order_date).label('month'),
            func.sum(Order.total_amount).label('total')
        ).group_by(extract('month', Order.order_date)).all()
        
        sales_data = {
            'labels': ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
            'data': [0] * 12
        }
        
        for month, total in monthly_sales:
            if month and 1 <= int(month) <= 12:
                sales_data['data'][int(month) - 1] = float(total)
        
        # Get category data
        category_data = db.session.query(
            Category.name,
            func.sum(OrderItem.total_price).label('total')
        ).join(Product).join(OrderItem).group_by(Category.name).all()
        
        categories = {
            'labels': [cat[0] for cat in category_data],
            'data': [float(cat[1]) for cat in category_data]
        }
        
        # Get top products
        top_products = db.session.query(
            Product.name,
            Category.name.label('category'),
            func.sum(OrderItem.quantity).label('total_sold'),
            func.sum(OrderItem.total_price).label('revenue')
        ).join(OrderItem).join(Category).group_by(Product.id)\
         .order_by(func.sum(OrderItem.total_price).desc()).limit(5).all()
        
        top_products_data = [
            {
                'name': product[0],
                'category': product[1],
                'units_sold': int(product[2]),
                'revenue': float(product[3])
            }
            for product in top_products
        ]
        
        return jsonify({
            'total_sales': float(total_sales),
            'total_orders': total_orders,
            'total_customers': total_customers,
            'avg_order_value': float(avg_order_value),
            'sales_chart': sales_data,
            'category_chart': categories,
            'top_products': top_products_data
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/upload', methods=['POST'])
@login_required
@admin_required
def upload_data():
    """Handle file upload"""
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'}), 400
        
        if not allowed_file(file.filename):
            return jsonify({'success': False, 'message': 'Invalid file type'}), 400
        
        # Save file
        filename = secure_filename(file.filename)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_')
        filename = timestamp + filename
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        
        # Record upload
        file_type = filename.rsplit('.', 1)[1].lower()
        upload_record = DataUpload(
            filename=filename,
            file_type=file_type,
            uploaded_by=current_user.id,
            status='processing'
        )
        db.session.add(upload_record)
        db.session.commit()
        
        # Process file
        success, message = process_csv_data(file_path, file_type)
        
        # Update upload record
        upload_record.status = 'completed' if success else 'failed'
        if success:
            # Count processed records
            upload_record.records_processed = len(pd.read_csv(file_path) if file_type == 'csv' 
                                                 else pd.read_excel(file_path))
        db.session.commit()
        
        # Clean up file
        os.remove(file_path)
        
        if success:
            return jsonify({'success': True, 'message': message})
        else:
            return jsonify({'success': False, 'message': message}), 400
            
    except Exception as e:
        return jsonify({'success': False, 'message': f'Upload failed: {str(e)}'}), 500

@app.route('/api/products')
@login_required
def get_products():
    """Get products with pagination and filtering"""
    try:
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 10, type=int)
        search = request.args.get('search', '')
        category_filter = request.args.get('category', '')
        
        query = Product.query.join(Category)
        
        if search:
            query = query.filter(Product.name.contains(search))
        
        if category_filter:
            query = query.filter(Category.name == category_filter)
        
        products = query.paginate(
            page=page, 
            per_page=per_page,
            error_out=False
        )
        
        return jsonify({
            'products': [
                {
                    'id': p.id,
                    'name': p.name,
                    'sku': p.sku,
                    'category': p.category.name,
                    'price': float(p.price),
                    'stock': p.stock_quantity,
                    'status': p.status
                }
                for p in products.items
            ],
            'pagination': {
                'page': page,
                'pages': products.pages,
                'per_page': per_page,
                'total': products.total
            }
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/customers')
@login_required
def get_customers():
    """Get customers with their order statistics"""
    try:
        customers = db.session.query(
            Customer,
            func.count(Order.id).label('order_count'),
            func.sum(Order.total_amount).label('total_spent')
        ).outerjoin(Order).group_by(Customer.id).all()
        
        customer_data = [
            {
                'id': customer.id,
                'name': customer.name,
                'email': customer.email,
                'phone': customer.phone,
                'orders': order_count or 0,
                'total_spent': float(total_spent or 0),
                'join_date': customer.created_at.strftime('%Y-%m-%d')
            }
            for customer, order_count, total_spent in customers
        ]
        
        return jsonify({'customers': customer_data})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/reports/sales-summary')
@login_required
def sales_summary_report():
    """Generate sales summary report"""
    try:
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.writer(output)
        
        # Header
        writer.writerow(['Order Number', 'Customer', 'Product', 'Category', 
                        'Quantity', 'Unit Price', 'Total', 'Order Date'])
        
        # Data
        orders = db.session.query(Order, OrderItem, Product, Category, Customer)\
                   .join(OrderItem).join(Product).join(Category)\
                   .join(Customer).all()
        
        for order, item, product, category, customer in orders:
            writer.writerow([
                order.order_number,
                customer.name,
                product.name,
                category.name,
                item.quantity,
                float(item.unit_price),
                float(item.total_price),
                order.order_date.strftime('%Y-%m-%d')
            ])
        
        # Prepare file for download
        output.seek(0)
        
        return send_file(
            io.BytesIO(output.getvalue().encode()),
            mimetype='text/csv',
            as_attachment=True,
            download_name='sales_summary.csv'
        )
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

# Initialize database and create admin user
def init_db():
    """Initialize database with sample data"""
    with app.app_context():
        db.create_all()
        
        # Create admin user if not exists
        admin = User.query.filter_by(email='admin@example.com').first()
        if not admin:
            admin = User(
                username='admin',
                email='admin@example.com',
                role='admin'
            )
            admin.set_password('password123')
            db.session.add(admin)
            db.session.commit()
            print("Admin user created: admin@example.com / password123")

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)