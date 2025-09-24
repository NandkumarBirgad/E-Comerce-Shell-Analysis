# models.py - Database Models
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    """User model for authentication"""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default='user')  # 'admin' or 'user'
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    last_login = db.Column(db.DateTime)
    
    # Relationships
    uploads = db.relationship('DataUpload', backref='uploader', lazy=True)

    def set_password(self, password):
        """Hash and set password"""
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        """Check password against hash"""
        return check_password_hash(self.password_hash, password)

    def __repr__(self):
        return f'<User {self.username}>'

class Customer(db.Model):
    """Customer model"""
    __tablename__ = 'customers'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(20))
    address = db.Column(db.Text)
    city = db.Column(db.String(50))
    state = db.Column(db.String(50))
    country = db.Column(db.String(50))
    postal_code = db.Column(db.String(20))
    date_of_birth = db.Column(db.Date)
    gender = db.Column(db.String(10))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    orders = db.relationship('Order', backref='customer', lazy=True, cascade='all, delete-orphan')

    @property
    def total_orders(self):
        """Get total number of orders"""
        return len(self.orders)

    @property
    def total_spent(self):
        """Get total amount spent by customer"""
        return sum(order.total_amount for order in self.orders)

    @property
    def average_order_value(self):
        """Get average order value"""
        if self.total_orders == 0:
            return 0
        return self.total_spent / self.total_orders

    def __repr__(self):
        return f'<Customer {self.name}>'

class Category(db.Model):
    """Product category model"""
    __tablename__ = 'categories'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False, unique=True, index=True)
    description = db.Column(db.Text)
    image_url = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True)
    sort_order = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    products = db.relationship('Product', backref='category', lazy=True)

    @property
    def product_count(self):
        """Get number of products in this category"""
        return Product.query.filter_by(category_id=self.id, status='active').count()

    def __repr__(self):
        return f'<Category {self.name}>'

class Product(db.Model):
    """Product model"""
    __tablename__ = 'products'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False, index=True)
    description = db.Column(db.Text)
    price = db.Column(db.Numeric(10, 2), nullable=False, index=True)
    cost = db.Column(db.Numeric(10, 2))  # Cost of goods sold
    stock_quantity = db.Column(db.Integer, default=0, index=True)
    min_stock_level = db.Column(db.Integer, default=5)  # Reorder point
    sku = db.Column(db.String(50), unique=True, index=True)
    barcode = db.Column(db.String(50))
    weight = db.Column(db.Numeric(8, 2))  # in kg
    dimensions = db.Column(db.String(50))  # L x W x H
    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False, index=True)
    status = db.Column(db.String(20), default='active', index=True)  # active, inactive, discontinued
    image_url = db.Column(db.String(255))
    tags = db.Column(db.String(255))  # Comma-separated tags
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    order_items = db.relationship('OrderItem', backref='product', lazy=True)

    @property
    def profit_margin(self):
        """Calculate profit margin percentage"""
        if self.cost and self.cost > 0:
            return ((self.price - self.cost) / self.price) * 100
        return 0

    @property
    def total_sold(self):
        """Get total quantity sold"""
        return sum(item.quantity for item in self.order_items)

    @property
    def total_revenue(self):
        """Get total revenue from this product"""
        return sum(item.total_price for item in self.order_items)

    @property
    def is_low_stock(self):
        """Check if product is low on stock"""
        return self.stock_quantity <= self.min_stock_level

    def __repr__(self):
        return f'<Product {self.name}>'

class Order(db.Model):
    """Order model"""
    __tablename__ = 'orders'
    
    id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(50), unique=True, nullable=False, index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey('customers.id'), nullable=False, index=True)
    order_date = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    shipped_date = db.Column(db.DateTime)
    delivered_date = db.Column(db.DateTime)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False, index=True)
    tax_amount = db.Column(db.Numeric(10, 2), default=0)
    shipping_amount = db.Column(db.Numeric(10, 2), default=0)
    discount_amount = db.Column(db.Numeric(10, 2), default=0)
    status = db.Column(db.String(20), default='pending', index=True)  # pending, processing, shipped, delivered, cancelled, returned
    payment_status = db.Column(db.String(20), default='pending')  # pending, paid, failed, refunded
    payment_method = db.Column(db.String(50))
    shipping_address = db.Column(db.Text)
    billing_address = db.Column(db.Text)
    notes = db.Column(db.Text)
    tracking_number = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    order_items = db.relationship('OrderItem', backref='order', lazy=True, cascade='all, delete-orphan')

    @property
    def subtotal(self):
        """Calculate subtotal (before tax and shipping)"""
        return sum(item.total_price for item in self.order_items)

    @property
    def item_count(self):
        """Get total number of items in order"""
        return sum(item.quantity for item in self.order_items)

    @property
    def days_since_order(self):
        """Get number of days since order was placed"""
        return (datetime.utcnow() - self.order_date).days

    def __repr__(self):
        return f'<Order {self.order_number}>'

class OrderItem(db.Model):
    """Order item model"""
    __tablename__ = 'order_items'
    
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.id'), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'), nullable=False, index=True)
    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    total_price = db.Column(db.Numeric(10, 2), nullable=False)
    discount_amount = db.Column(db.Numeric(10, 2), default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<OrderItem Order:{self.order_id} Product:{self.product_id}>'

class DataUpload(db.Model):
    """Data upload tracking model"""
    __tablename__ = 'data_uploads'
    
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_type = db.Column(db.String(10), nullable=False)  # csv, xlsx, xls
    file_size = db.Column(db.Integer)  # in bytes
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)
    uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    records_processed = db.Column(db.Integer, default=0)
    records_failed = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='processing')  # processing, completed, failed, partial
    error_message = db.Column(db.Text)
    processing_started = db.Column(db.DateTime)
    processing_completed = db.Column(db.DateTime)

    @property
    def processing_time(self):
        """Get processing time in seconds"""
        if self.processing_started and self.processing_completed:
            return (self.processing_completed - self.processing_started).total_seconds()
        return None

    @property
    def success_rate(self):
        """Get success rate of record processing"""
        total_records = self.records_processed + self.records_failed
        if total_records > 0:
            return (self.records_processed / total_records) * 100
        return 0

    def __repr__(self):
        return f'<DataUpload {self.filename}>'

# Association table for many-to-many relationships (if needed later)
# product_tags = db.Table('product_tags',
#     db.Column('product_id', db.Integer, db.ForeignKey('products.id'), primary_key=True),
#     db.Column('tag_id', db.Integer, db.ForeignKey('tags.id'), primary_key=True)
# )

class AuditLog(db.Model):
    """Audit log for tracking changes"""
    __tablename__ = 'audit_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    table_name = db.Column(db.String(50), nullable=False)
    record_id = db.Column(db.Integer, nullable=False)
    action = db.Column(db.String(20), nullable=False)  # CREATE, UPDATE, DELETE
    old_values = db.Column(db.Text)  # JSON string
    new_values = db.Column(db.Text)  # JSON string
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    ip_address = db.Column(db.String(45))
    user_agent = db.Column(db.String(255))

    def __repr__(self):
        return f'<AuditLog {self.action} {self.table_name}:{self.record_id}>'

class SystemSetting(db.Model):
    """System settings model"""
    __tablename__ = 'system_settings'
    
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.Text)
    description = db.Column(db.String(255))
    data_type = db.Column(db.String(20), default='string')  # string, integer, float, boolean, json
    is_public = db.Column(db.Boolean, default=False)  # Can be accessed by non-admin users
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def parsed_value(self):
        """Get value parsed according to data_type"""
        if self.data_type == 'integer':
            return int(self.value) if self.value else 0
        elif self.data_type == 'float':
            return float(self.value) if self.value else 0.0
        elif self.data_type == 'boolean':
            return self.value.lower() in ['true', '1', 'yes', 'on'] if self.value else False
        elif self.data_type == 'json':
            import json
            return json.loads(self.value) if self.value else {}
        return self.value

    def __repr__(self):
        return f'<SystemSetting {self.key}>'