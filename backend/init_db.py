# init_db.py - Database Initialization and Sample Data
from app import app, db
from models import User, Customer, Category, Product, Order, OrderItem
from datetime import datetime, timedelta
import random
from faker import Faker

fake = Faker()

def create_sample_data():
    """Create sample data for testing"""
    with app.app_context():
        print("Creating sample data...")
        
        # Create categories
        categories_data = [
            {'name': 'Electronics', 'description': 'Electronic devices and accessories'},
            {'name': 'Fashion', 'description': 'Clothing and fashion accessories'},
            {'name': 'Home & Garden', 'description': 'Home improvement and garden items'},
            {'name': 'Sports', 'description': 'Sports and fitness equipment'},
            {'name': 'Books', 'description': 'Books and educational materials'},
        ]
        
        categories = []
        for cat_data in categories_data:
            category = Category.query.filter_by(name=cat_data['name']).first()
            if not category:
                category = Category(**cat_data)
                db.session.add(category)
                categories.append(category)
        
        db.session.commit()
        print(f"Created {len(categories)} categories")
        
        # Create products
        products_data = [
            {'name': 'Wireless Headphones', 'price': 199.99, 'category': 'Electronics', 'stock': 50},
            {'name': 'Gaming Mouse', 'price': 79.99, 'category': 'Electronics', 'stock': 30},
            {'name': 'Mechanical Keyboard', 'price': 149.99, 'category': 'Electronics', 'stock': 25},
            {'name': 'Smartphone Case', 'price': 29.99, 'category': 'Electronics', 'stock': 100},
            {'name': 'Designer T-Shirt', 'price': 49.99, 'category': 'Fashion', 'stock': 75},
            {'name': 'Jeans', 'price': 89.99, 'category': 'Fashion', 'stock': 40},
            {'name': 'Sneakers', 'price': 129.99, 'category': 'Fashion', 'stock': 60},
            {'name': 'Coffee Maker', 'price': 249.99, 'category': 'Home & Garden', 'stock': 20},
            {'name': 'Garden Tools Set', 'price': 79.99, 'category': 'Home & Garden', 'stock': 35},
            {'name': 'Yoga Mat', 'price': 39.99, 'category': 'Sports', 'stock': 80},
            {'name': 'Dumbbells Set', 'price': 199.99, 'category': 'Sports', 'stock': 15},
            {'name': 'Programming Guide', 'price': 59.99, 'category': 'Books', 'stock': 50},
        ]
        
        products = []
        for prod_data in products_data:
            category = Category.query.filter_by(name=prod_data['category']).first()
            if category:
                product = Product.query.filter_by(name=prod_data['name']).first()
                if not product:
                    product = Product(
                        name=prod_data['name'],
                        price=prod_data['price'],
                        cost=prod_data['price'] * 0.6,  # 40% margin
                        stock_quantity=prod_data['stock'],
                        category_id=category.id,
                        sku=f"SKU-{prod_data['name'][:3].upper()}-{len(products) + 1:03d}",
                        description=f"High-quality {prod_data['name'].lower()}"
                    )
                    db.session.add(product)
                    products.append(product)
        
        db.session.commit()
        print(f"Created {len(products)} products")
        
        # Create customers
        customers = []
        for i in range(50):
            customer = Customer(
                name=fake.name(),
                email=fake.unique.email(),
                phone=fake.phone_number(),
                address=fake.address(),
                city=fake.city(),
                country=fake.country()
            )
            customers.append(customer)
            db.session.add(customer)
        
        db.session.commit()
        print(f"Created {len(customers)} customers")
        
        # Create orders and order items
        all_products = Product.query.all()
        orders_created = 0
        
        # Generate orders for the past 6 months
        start_date = datetime.now() - timedelta(days=180)
        
        for i in range(200):  # Create 200 orders
            # Random customer
            customer = random.choice(customers)
            
            # Random order date in the past 6 months
            days_ago = random.randint(0, 180)
            order_date = start_date + timedelta(days=days_ago)
            
            order = Order(
                order_number=f"ORD-{datetime.now().year}-{i+1:04d}",
                customer_id=customer.id,
                order_date=order_date,
                total_amount=0,  # Will calculate after adding items
                status=random.choice(['completed', 'shipped', 'processing', 'delivered']),
                payment_method=random.choice(['credit_card', 'paypal', 'bank_transfer'])
            )
            db.session.add(order)
            db.session.flush()  # Get the order ID
            
            # Add 1-4 items to each order
            num_items = random.randint(1, 4)
            total_amount = 0
            
            selected_products = random.sample(all_products, min(num_items, len(all_products)))
            
            for product in selected_products:
                quantity = random.randint(1, 3)
                unit_price = product.price
                total_price = quantity * unit_price
                
                order_item = OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    quantity=quantity,
                    unit_price=unit_price,
                    total_price=total_price
                )
                db.session.add(order_item)
                total_amount += total_price
            
            order.total_amount = total_amount
            orders_created += 1
        
        db.session.commit()
        print(f"Created {orders_created} orders with items")
        
        print("Sample data creation completed!")

def reset_database():
    """Reset the database (WARNING: This will delete all data!)"""
    with app.app_context():
        print("WARNING: This will delete all existing data!")
        response = input("Are you sure you want to continue? (yes/no): ")
        if response.lower() != 'yes':
            print("Operation cancelled.")
            return
        
        print("Dropping all tables...")
        db.drop_all()
        print("Creating all tables...")
        db.create_all()
        
        # Create admin user
        admin = User(
            username='admin',
            email='admin@example.com',
            role='admin'
        )
        admin.set_password('password123')
        db.session.add(admin)
        db.session.commit()
        
        print("Admin user created: admin@example.com / password123")
        print("Database reset completed!")

if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == '--reset':
        reset_database()
        create_sample_data()
    elif len(sys.argv) > 1 and sys.argv[1] == '--sample':
        create_sample_data()
    else:
        print("Usage:")
        print("  python init_db.py --reset    # Reset database and create sample data")
        print("  python init_db.py --sample   # Create sample data only")
        
        # Just create tables and admin user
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
            else:
                print("Admin user already exists")
        
        print("Database initialized!")