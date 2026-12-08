
from flask import (
    Flask, render_template, request,
    redirect, url_for, session, flash
)
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from functools import wraps
from sqlalchemy import inspect, text
import os
import uuid

app = Flask(__name__)
    
app.config['SECRET_KEY'] = os.environ.get(
    'SECRET_KEY', 'change-this-development-key'
)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///marketplace.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join(
    app.root_path, 'static', 'uploads'
)
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}
CATEGORIES = [
    'Fruits',
    'Vegetables',
    'Grains',
    'Commercial Products'
]


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)

    products = db.relationship(
        'Product', backref='farmer', lazy=True
    )


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product_name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Float, nullable=False)
    image = db.Column(db.String(255), nullable=False)
    category = db.Column(
        db.String(40), nullable=False, default='Vegetables'
    )
    farmer_id = db.Column(
        db.Integer, db.ForeignKey('user.id'), nullable=False
    )


def allowed_file(filename):
    return (
        '.' in filename and
        filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
    )


def login_required(role=None):
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):

            if 'user_id' not in session:
                flash('Please login first.')
                return redirect(url_for('login'))

            if role and session.get('role') != role:
                flash('You are not authorized to access this page.')
                return redirect(url_for('index'))

            return func(*args, **kwargs)

        return wrapper
    return decorator


@app.route('/')
def index():
    products = Product.query.order_by(
        Product.id.desc()
    ).limit(5).all()

    return render_template('index.html', products=products)

# ---------------- PRODUCT DETAILS PAGE ----------------

@app.route('/product/<int:product_id>')
def product_detail(product_id):

    product = Product.query.get_or_404(product_id)

    return render_template(
        'product_detail.html',
        product=product
    )



@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        name = request.form['name'].strip()
        email = request.form['email'].strip().lower()
        phone = request.form['phone'].strip()
        password = request.form['password']

        role = 'farmer'

        if not all([name, email, phone, password]):
            flash('Please fill in all fields.')
            return redirect(url_for('register'))

        if len(password) < 8:
            flash('Password must contain at least 8 characters.')
            return redirect(url_for('register'))

        if User.query.filter_by(email=email).first():
            flash('Email already registered.')
            return redirect(url_for('register'))

        user = User(
            name=name,
            email=email,
            phone=phone,
            password=generate_password_hash(password),
            role=role
        )

        db.session.add(user)
        db.session.commit()

        flash('Registration successful! Please login.')
        return redirect(url_for('login'))

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form['email'].strip().lower()
        password = request.form['password']

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):

            session.clear()
            session['user_id'] = user.id
            session['name'] = user.name
            session['role'] = user.role

            flash('Login successful!')

            if user.role == 'farmer':
                return redirect(url_for('farmer_dashboard'))

            return redirect(url_for('products'))

        flash('Invalid email or password.')

    return render_template('login.html')


@app.route('/farmer/dashboard')
@login_required('farmer')
def farmer_dashboard():

    farmer_products = Product.query.filter_by(
        farmer_id=session['user_id']
    ).all()

    return render_template(
        'farmer_dashboard.html',
        products=farmer_products
    )


@app.route('/add_product', methods=['GET', 'POST'])
@login_required('farmer')
def add_product():

    if request.method == 'POST':

        product_name = request.form['product_name'].strip()
        description = request.form.get('description', '')
        price = request.form['price']
        quantity = request.form['quantity']
        category = request.form.get('category', '')
        image = request.files.get('image')

        if not all([product_name, price, quantity, image]):
            flash('Please complete all required fields.')
            return redirect(url_for('add_product'))

        if category not in CATEGORIES:
            flash('Please select a valid category.')
            return redirect(url_for('add_product'))

        try:
            price = float(price)
            quantity = float(quantity)

            if price <= 0 or quantity <= 0:
                raise ValueError()

        except ValueError:
            flash('Enter a valid positive price and quantity.')
            return redirect(url_for('add_product'))

        if not image or not image.filename or not allowed_file(image.filename):
            flash('Upload a valid JPG, PNG or WEBP image.')
            return redirect(url_for('add_product'))

        extension = image.filename.rsplit('.', 1)[1].lower()

        filename = secure_filename(
            f"{uuid.uuid4().hex}.{extension}"
        )

        image.save(os.path.join(
            app.config['UPLOAD_FOLDER'], filename
        ))

        product = Product(
            product_name=product_name,
            description=description,
            price=price,
            quantity=quantity,
            image=filename,
            category=category,
            farmer_id=session['user_id']
        )

        db.session.add(product)
        db.session.commit()

        flash('Product added successfully!')
        return redirect(url_for('farmer_dashboard'))

    return render_template('add_product.html')


@app.route('/delete_product/<int:product_id>', methods=['POST'])
@login_required('farmer')
def delete_product(product_id):

    product = Product.query.filter_by(
        id=product_id,
        farmer_id=session['user_id']
    ).first_or_404()

    image_path = os.path.join(
        app.config['UPLOAD_FOLDER'],
        product.image
    )

    if os.path.exists(image_path):
        os.remove(image_path)

    db.session.delete(product)
    db.session.commit()

    flash('Product deleted successfully!')

    return redirect(url_for('farmer_dashboard'))


@app.route('/products')
def products():

    search = request.args.get('search', '').strip()
    category = request.args.get('category', '').strip()

    query = Product.query

    if search:
        query = query.filter(
            Product.product_name.ilike(f'%{search}%')
        )

    if category in CATEGORIES:
        query = query.filter_by(category=category)
    else:
        category = ''

    available_products = query.order_by(
        Product.id.desc()
    ).all()

    return render_template(
        'products.html',
        products=available_products,
        search=search,
        category=category
    )


@app.route('/logout')
def logout():
    session.clear()
    flash('You have logged out successfully!')
    return redirect(url_for('index'))


with app.app_context():

    db.create_all()

    # Update existing database without deleting data.
    inspector = inspect(db.engine)

    if 'product' in inspector.get_table_names():

        columns = {
            column['name']
            for column in inspector.get_columns('product')
        }

        if 'category' not in columns:

            db.session.execute(text(
                "ALTER TABLE product ADD COLUMN category "
                "VARCHAR(40) NOT NULL DEFAULT 'Vegetables'"
            ))

            db.session.commit()


if __name__ == '__main__':
    app.run(debug=True)
