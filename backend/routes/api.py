# routes/api.py - Additional API Routes
from flask import Blueprint, request, jsonify, send_file, current_app
from flask_login import login_required, current_user
from backend.models import db, Product, Category, Customer, Order, OrderItem, DataUpload
from sqlalchemy import func, desc, extract
import io
import csv
import json
from datetime import datetime, timedelta
import pandas as pd
import os
import uuid
from werkzeug.utils import secure_filename

def generate_order_number():
    """Generate unique order number"""
    timestamp = datetime.now().strftime('%Y%m%d')
    unique_id = str(uuid.uuid4())[:8].upper()
    return f"ORD-{timestamp}-{unique_id}"

def generate_sku(product_name, category_name):
    """Generate SKU for product"""
    # Take first 3 letters of category and product name
    cat_code = ''.join(filter(str.isalpha, category_name))[:3].upper()
    prod_code = ''.join(filter(str.isalpha, product_name))[:3].upper()

    # Get next sequence number
    existing_count = Product.query.count()
    sequence = f"{existing_count + 1:04d}"

    return f"{cat_code}-{prod_code}-{sequence}"

def allowed_file(filename, allowed_extensions=None):
    """Check if file extension is allowed"""
    if allowed_extensions is None:
        allowed_extensions = {'csv', 'xlsx', 'xls'}

    return ('.' in filename and
            filename.rsplit('.', 1)[1].lower() in allowed_extensions)

def process_csv_data(file_path, file_type):
    """
    Process uploaded sales data file
    Expected columns: customer_name, customer_email, product_name, category,
                     quantity, price, order_date
    """
    try:
        # Read file based on type
        if file_type in ['xlsx', 'xls']:
            df = pd.read_excel(file_path)
        else:
            df = pd.read_csv(file_path)

        # Clean column names (remove spaces, convert to lowercase)
        df.columns = df.columns.str.strip().str.lower().str.replace(' ', '_')

        # Required columns mapping
        required_columns = {
            'customer_name': ['customer_name', 'customer', 'name'],
            'customer_email': ['customer_email', 'email'],
            'product_name': ['product_name', 'product', 'item'],
            'category': ['category', 'product_category'],
            'quantity': ['quantity', 'qty'],
            'price': ['price', 'unit_price', 'amount'],
            'order_date': ['order_date', 'date', 'purchase_date']
        }

        # Map columns to standard names
        column_mapping = {}
        for standard_col, possible_names in required_columns.items():
            found = False
            for possible_name in possible_names:
                if possible_name in df.columns:
                    column_mapping[possible_name] = standard_col
                    found = True
                    break
            if not found:
                return False, f"Missing required column: {standard_col}", 0, 0

        # Rename columns
        df = df.rename(columns=column_mapping)

        # Validate data types
        try:
            df['quantity'] = pd.to_numeric(df['quantity'], errors='coerce')
            df['price'] = pd.to_numeric(df['price'], errors='coerce')
            df['order_date'] = pd.to_datetime(df['order_date'], errors='coerce')
        except Exception as e:
            return False, f"Data type conversion error: {str(e)}", 0, 0

        # Remove rows with missing critical data
        initial_rows = len(df)
        df = df.dropna(subset=['customer_name', 'customer_email', 'product_name',
                              'category', 'quantity', 'price', 'order_date'])

        processed_records = 0
        failed_records = initial_rows - len(df)

        # Process each row
        for index, row in df.iterrows():
            try:
                # Create or get customer
                customer = Customer.query.filter_by(email=row['customer_email']).first()
                if not customer:
                    customer = Customer(
                        name=row['customer_name'],
                        email=row['customer_email']
                    )
                    db.session.add(customer)
                    db.session.flush()

                # Create or get category
                category = Category.query.filter_by(name=row['category']).first()
                if not category:
                    category = Category(
                        name=row['category'],
                        description=f"Auto-created category for {row['category']}"
                    )
                    db.session.add(category)
                    db.session.flush()

                # Create or get product
                product = Product.query.filter_by(
                    name=row['product_name'],
                    category_id=category.id
                ).first()

                if not product:
                    sku = generate_sku(row['product_name'], row['category'])
                    product = Product(
                        name=row['product_name'],
                        price=float(row['price']),
                        cost=float(row['price']) * 0.7,  # Assume 30% margin
                        category_id=category.id,
                        sku=sku,
                        stock_quantity=100,  # Default stock
                        description=f"Auto-imported product: {row['product_name']}"
                    )
                    db.session.add(product)
                    db.session.flush()

                # Create order
                order = Order(
                    order_number=generate_order_number(),
                    customer_id=customer.id,
                    order_date=row['order_date'].to_pydatetime(),
                    total_amount=float(row['quantity']) * float(row['price']),
                    status='completed',
                    payment_status='paid'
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
                print(f"Error processing row {index + 1}: {str(e)}")
                failed_records += 1
                continue

        # Commit all changes
        db.session.commit()

        success_message = f"Successfully processed {processed_records} records"
        if failed_records > 0:
            success_message += f" ({failed_records} records failed)"

        return True, success_message, processed_records, failed_records

    except Exception as e:
        db.session.rollback()
        return False, f"File processing error: {str(e)}", 0, 0

api = Blueprint('api', __name__, url_prefix='/api')

@api.route('/categories', methods=['GET'])
@login_required
def get_categories():
    """Get all product categories"""
    try:
        categories = Category.query.all()
        return jsonify({
            'categories': [
                {
                    'id': cat.id,
                    'name': cat.name,
                    'description': cat.description,
                    'product_count': len(cat.products)
                }
                for cat in categories
            ]
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/categories', methods=['POST'])
@login_required
def create_category():
    """Create new category (Admin only)"""
    if current_user.role != 'admin':
        return jsonify({'error': 'Admin access required'}), 403

    try:
        data = request.get_json()
        category = Category(
            name=data['name'],
            description=data.get('description', '')
        )
        db.session.add(category)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Category created successfully',
            'category': {
                'id': category.id,
                'name': category.name,
                'description': category.description
            }
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@api.route('/products', methods=['POST'])
@login_required
def create_product():
    """Create new product (Admin only)"""
    if current_user.role != 'admin':
        return jsonify({'error': 'Admin access required'}), 403

    try:
        data = request.get_json()

        # Generate SKU if not provided
        sku = data.get('sku')
        if not sku:
            sku = f"SKU-{data['name'][:3].upper()}-{Product.query.count() + 1:03d}"

        product = Product(
            name=data['name'],
            description=data.get('description', ''),
            price=data['price'],
            cost=data.get('cost', 0),
            stock_quantity=data.get('stock_quantity', 0),
            sku=sku,
            category_id=data['category_id'],
            status=data.get('status', 'active')
        )
        db.session.add(product)
        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Product created successfully',
            'product': {
                'id': product.id,
                'name': product.name,
                'sku': product.sku,
                'price': float(product.price),
                'category': product.category.name
            }
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@api.route('/products/<int:product_id>', methods=['PUT'])
@login_required
def update_product(product_id):
    """Update product (Admin only)"""
    if current_user.role != 'admin':
        return jsonify({'error': 'Admin access required'}), 403

    try:
        product = Product.query.get_or_404(product_id)
        data = request.get_json()

        # Update fields
        for field in ['name', 'description', 'price', 'cost', 'stock_quantity', 'status']:
            if field in data:
                setattr(product, field, data[field])

        if 'category_id' in data:
            product.category_id = data['category_id']

        db.session.commit()

        return jsonify({
            'success': True,
            'message': 'Product updated successfully'
        })
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@api.route('/products/<int:product_id>', methods=['DELETE'])
@login_required
def delete_product(product_id):
    """Delete product (Admin only)"""
    if current_user.role != 'admin':
        return jsonify({'error': 'Admin access required'}), 403

    try:
        product = Product.query.get_or_404(product_id)

        # Check if product has orders
        if product.order_items:
            # Don't delete, just mark as discontinued
            product.status = 'discontinued'
            db.session.commit()
            return jsonify({
                'success': True,
                'message': 'Product marked as discontinued (has existing orders)'
            })
        else:
            db.session.delete(product)
            db.session.commit()
            return jsonify({
                'success': True,
                'message': 'Product deleted successfully'
            })
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@api.route('/analytics/sales-trends')
@login_required
def sales_trends():
    """Get sales trends over time"""
    try:
        period = request.args.get('period', 'month')  # month, week, day

        if period == 'month':
            # Get sales by month for current year
            sales_data = db.session.query(
                extract('month', Order.order_date).label('period'),
                func.sum(Order.total_amount).label('total'),
                func.count(Order.id).label('count')
            ).filter(
                extract('year', Order.order_date) == datetime.now().year
            ).group_by(extract('month', Order.order_date)).all()

            # Initialize data structure
            months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun',
                     'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
            data = {
                'labels': months,
                'sales': [0] * 12,
                'orders': [0] * 12
            }

            for period_num, total, count in sales_data:
                if period_num and 1 <= int(period_num) <= 12:
                    data['sales'][int(period_num) - 1] = float(total)
                    data['orders'][int(period_num) - 1] = int(count)

        elif period == 'week':
            # Get sales by week for last 12 weeks
            weeks_ago = datetime.now() - timedelta(weeks=12)
            sales_data = db.session.query(
                func.date_trunc('week', Order.order_date).label('week'),
                func.sum(Order.total_amount).label('total'),
                func.count(Order.id).label('count')
            ).filter(Order.order_date >= weeks_ago)\
             .group_by(func.date_trunc('week', Order.order_date))\
             .order_by(func.date_trunc('week', Order.order_date)).all()

            data = {
                'labels': [f"Week {i+1}" for i in range(len(sales_data))],
                'sales': [float(row[1]) for row in sales_data],
                'orders': [int(row[2]) for row in sales_data]
            }

        return jsonify(data)

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/analytics/top-products')
@login_required
def top_products():
    """Get top selling products"""
    try:
        limit = request.args.get('limit', 10, type=int)

        top_products = db.session.query(
            Product.name,
            Category.name.label('category'),
            func.sum(OrderItem.quantity).label('units_sold'),
            func.sum(OrderItem.total_price).label('revenue'),
            func.avg(OrderItem.unit_price).label('avg_price')
        ).join(OrderItem).join(Category)\
         .group_by(Product.id, Category.name)\
         .order_by(desc(func.sum(OrderItem.total_price)))\
         .limit(limit).all()

        return jsonify({
            'products': [
                {
                    'name': product[0],
                    'category': product[1],
                    'units_sold': int(product[2]),
                    'revenue': float(product[3]),
                    'avg_price': float(product[4])
                }
                for product in top_products
            ]
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/analytics/customer-segments')
@login_required
def customer_segments():
    """Get customer segmentation data"""
    try:
        # Customer value segments
        customer_stats = db.session.query(
            Customer.id,
            Customer.name,
            func.count(Order.id).label('order_count'),
            func.sum(Order.total_amount).label('total_spent'),
            func.avg(Order.total_amount).label('avg_order_value')
        ).outerjoin(Order).group_by(Customer.id, Customer.name).all()

        # Segment customers based on spending
        segments = {'high_value': 0, 'medium_value': 0, 'low_value': 0, 'new_customers': 0}

        for customer in customer_stats:
            total_spent = float(customer[3] or 0)
            order_count = int(customer[2] or 0)

            if order_count == 0:
                segments['new_customers'] += 1
            elif total_spent > 1000:
                segments['high_value'] += 1
            elif total_spent > 300:
                segments['medium_value'] += 1
            else:
                segments['low_value'] += 1

        return jsonify({
            'segments': segments,
            'labels': ['High Value', 'Medium Value', 'Low Value', 'New Customers'],
            'data': [segments['high_value'], segments['medium_value'],
                    segments['low_value'], segments['new_customers']]
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/orders')
@login_required
def get_orders():
    """Get orders with pagination and filtering"""
    try:
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        status_filter = request.args.get('status', '')
        date_from = request.args.get('date_from')
        date_to = request.args.get('date_to')

        query = Order.query.join(Customer)

        if status_filter:
            query = query.filter(Order.status == status_filter)

        if date_from:
            query = query.filter(Order.order_date >= datetime.strptime(date_from, '%Y-%m-%d'))

        if date_to:
            query = query.filter(Order.order_date <= datetime.strptime(date_to, '%Y-%m-%d'))

        orders = query.order_by(desc(Order.order_date)).paginate(
            page=page, per_page=per_page, error_out=False
        )

        return jsonify({
            'orders': [
                {
                    'id': order.id,
                    'order_number': order.order_number,
                    'customer_name': order.customer.name,
                    'customer_email': order.customer.email,
                    'total_amount': float(order.total_amount),
                    'status': order.status,
                    'order_date': order.order_date.isoformat(),
                    'item_count': len(order.order_items)
                }
                for order in orders.items
            ],
            'pagination': {
                'page': page,
                'pages': orders.pages,
                'per_page': per_page,
                'total': orders.total
            }
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/orders/<int:order_id>')
@login_required
def get_order_details(order_id):
    """Get detailed order information"""
    try:
        order = Order.query.get_or_404(order_id)

        return jsonify({
            'order': {
                'id': order.id,
                'order_number': order.order_number,
                'customer': {
                    'id': order.customer.id,
                    'name': order.customer.name,
                    'email': order.customer.email,
                    'phone': order.customer.phone
                },
                'total_amount': float(order.total_amount),
                'status': order.status,
                'payment_method': order.payment_method,
                'shipping_address': order.shipping_address,
                'order_date': order.order_date.isoformat(),
                'items': [
                    {
                        'id': item.id,
                        'product_name': item.product.name,
                        'product_sku': item.product.sku,
                        'quantity': item.quantity,
                        'unit_price': float(item.unit_price),
                        'total_price': float(item.total_price)
                    }
                    for item in order.order_items
                ]
            }
        })

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/reports/export/<report_type>')
@login_required
def export_report(report_type):
    """Export various reports as CSV/Excel"""
    try:
        if report_type == 'sales_summary':
            # Create sales summary report
            output = io.StringIO()
            writer = csv.writer(output)

            writer.writerow(['Order Number', 'Customer', 'Product', 'Category',
                           'Quantity', 'Unit Price', 'Total', 'Order Date', 'Status'])

            orders_data = db.session.query(
                Order.order_number,
                Customer.name,
                Product.name,
                Category.name,
                OrderItem.quantity,
                OrderItem.unit_price,
                OrderItem.total_price,
                Order.order_date,
                Order.status
            ).join(OrderItem).join(Product).join(Category).join(Customer).all()

            for row in orders_data:
                writer.writerow([
                    row[0], row[1], row[2], row[3], row[4],
                    float(row[5]), float(row[6]),
                    row[7].strftime('%Y-%m-%d'), row[8]
                ])

            output.seek(0)
            return send_file(
                io.BytesIO(output.getvalue().encode()),
                mimetype='text/csv',
                as_attachment=True,
                download_name='sales_summary.csv'
            )

        elif report_type == 'product_performance':
            # Product performance report
            output = io.StringIO()
            writer = csv.writer(output)

            writer.writerow(['Product Name', 'SKU', 'Category', 'Units Sold',
                           'Revenue', 'Avg Price', 'Current Stock'])

            products_data = db.session.query(
                Product.name,
                Product.sku,
                Category.name,
                func.coalesce(func.sum(OrderItem.quantity), 0),
                func.coalesce(func.sum(OrderItem.total_price), 0),
                func.coalesce(func.avg(OrderItem.unit_price), Product.price),
                Product.stock_quantity
            ).outerjoin(OrderItem).join(Category)\
             .group_by(Product.id, Category.name).all()

            for row in products_data:
                writer.writerow([
                    row[0], row[1], row[2], int(row[3]),
                    float(row[4]), float(row[5]), row[6]
                ])

            output.seek(0)
            return send_file(
                io.BytesIO(output.getvalue().encode()),
                mimetype='text/csv',
                as_attachment=True,
                download_name='product_performance.csv'
            )

        elif report_type == 'customer_analytics':
            # Customer analytics report
            output = io.StringIO()
            writer = csv.writer(output)

            writer.writerow(['Customer Name', 'Email', 'Total Orders',
                           'Total Spent', 'Avg Order Value', 'Join Date',
                           'Last Order Date'])

            customers_data = db.session.query(
                Customer.name,
                Customer.email,
                func.count(Order.id),
                func.coalesce(func.sum(Order.total_amount), 0),
                func.coalesce(func.avg(Order.total_amount), 0),
                Customer.created_at,
                func.max(Order.order_date)
            ).outerjoin(Order).group_by(Customer.id).all()

            for row in customers_data:
                writer.writerow([
                    row[0], row[1], int(row[2]), float(row[3]),
                    float(row[4]), row[5].strftime('%Y-%m-%d'),
                    row[6].strftime('%Y-%m-%d') if row[6] else 'No orders'
                ])

            output.seek(0)
            return send_file(
                io.BytesIO(output.getvalue().encode()),
                mimetype='text/csv',
                as_attachment=True,
                download_name='customer_analytics.csv'
            )

        else:
            return jsonify({'error': 'Invalid report type'}), 400

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/search')
@login_required
def global_search():
    """Global search across products, customers, and orders"""
    try:
        query = request.args.get('q', '').strip()
        if not query:
            return jsonify({'results': []})

        results = []

        # Search products
        products = Product.query.filter(
            Product.name.contains(query)
        ).limit(5).all()

        for product in products:
            results.append({
                'type': 'product',
                'id': product.id,
                'title': product.name,
                'subtitle': f"SKU: {product.sku} - ${product.price}",
                'url': f'/products/{product.id}'
            })

        # Search customers
        customers = Customer.query.filter(
            Customer.name.contains(query) |
            Customer.email.contains(query)
        ).limit(5).all()

        for customer in customers:
            results.append({
                'type': 'customer',
                'id': customer.id,
                'title': customer.name,
                'subtitle': customer.email,
                'url': f'/customers/{customer.id}'
            })

        # Search orders
        orders = Order.query.filter(
            Order.order_number.contains(query)
        ).limit(5).all()

        for order in orders:
            results.append({
                'type': 'order',
                'id': order.id,
                'title': f"Order {order.order_number}",
                'subtitle': f"${order.total_amount} - {order.status}",
                'url': f'/orders/{order.id}'
            })

        return jsonify({'results': results})

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@api.route('/dashboard-stats')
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

@api.route('/upload', methods=['POST'])
@login_required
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
        file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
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

@api.route('/products')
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

@api.route('/customers')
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

@api.route('/reports/sales-summary')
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
