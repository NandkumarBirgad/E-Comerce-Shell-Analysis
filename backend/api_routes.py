# api_routes.py - Additional API Routes
from flask import Blueprint, request, jsonify, send_file
from flask_login import login_required, current_user
from models import db, Product, Category, Customer, Order, OrderItem
from sqlalchemy import func, desc, extract
import io
import csv
import json
from datetime import datetime, timedelta
import pandas as pd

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