from flask import Flask, render_template, request, redirect, url_for, session, flash, g
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from sqlalchemy import create_engine, Column, Integer, String, Numeric, Text
from sqlalchemy.orm import DeclarativeBase, Session as OrmSession
import sqlite3, re, os

# SQLAlchemy base model
class Base(DeclarativeBase): pass

# Product database model
class ProductORM(Base):
    __tablename__ = "products"
    id          = Column(Integer, primary_key=True)
    name        = Column(String, nullable=False)
    description = Column(Text)
    stock_level = Column(Integer, nullable=False, default=0)
    cost        = Column(Numeric(10, 2), nullable=False)
    image       = Column(String)

app = Flask(__name__)
app.secret_key = 'primebiga_secret_key'
DATABASE   = os.path.join(os.path.dirname(__file__), 'database.db')
ORM_ENGINE = create_engine(f"sqlite:///{DATABASE}", echo=False)

# Open raw SQLite connection, reuse within request
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db

# Close connection after each request
@app.teardown_appcontext
def close_db(e): (db := g.pop('db', None)) and db.close()

# Run a SELECT query
def query(sql, args=(), one=False):
    rows = get_db().execute(sql, args).fetchall()
    return (rows[0] if rows else None) if one else rows

# Run an INSERT/UPDATE/DELETE and commit
def execute(sql, args=()):
    db = get_db(); db.execute(sql, args); db.commit()

# Validate password strength rules
def validate_password(pw):
    checks = [
        (len(pw) >= 8,              "at least 8 characters"),
        (re.search(r'[A-Z]', pw),   "one uppercase letter"),
        (re.search(r'[a-z]', pw),   "one lowercase letter"),
        (re.search(r'\d', pw),      "one number"),
        (re.search(r'[!@#$%^&*(),.?":{}|<>_\-]', pw), "one special character"),
    ]
    return [msg for ok, msg in checks if not ok]

# Redirect unauthenticated users to login
def login_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if 'user_id' not in session: flash('Please log in.'); return redirect(url_for('login'))
        return f(*a, **kw)
    return dec

# Restrict route to admin users only
def admin_required(f):
    @wraps(f)
    def dec(*a, **kw):
        if 'user_id' not in session: flash('Please log in.'); return redirect(url_for('login'))
        if session.get('role') != 1: flash('Admin access required.'); return redirect(url_for('products'))
        return f(*a, **kw)
    return dec

# Inject cart item count into every template
@app.context_processor
def inject_cart_count():
    count = 0
    if 'user_id' in session:
        try:
            row = query('SELECT SUM(quantity) FROM cart WHERE user_id=?', (session['user_id'],), one=True)
            count = row[0] or 0
        except: pass
    return dict(cart_count=count)

# Redirect root to products
@app.route('/')
def index(): return redirect(url_for('products'))

# List all products via ORM
@app.route('/products')
def products():
    with OrmSession(ORM_ENGINE) as s:
        all_products = [
            {'id': p.id, 'name': p.name, 'description': p.description,
             'cost': float(p.cost), 'stock_level': p.stock_level, 'image': p.image}
            for p in s.query(ProductORM).all()
        ]
    return render_template('products.html', products=all_products)

# Authenticate user and start session
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        u = query('SELECT * FROM users WHERE username=?', (request.form.get('username','').strip(),), one=True)
        if u and check_password_hash(u['password'], request.form.get('password','')):
            session.update({'user_id': u['id'], 'username': u['username'], 'role': u['role']})
            return redirect(url_for('products'))
        flash('Invalid username or password.')
    return render_template('login.html')

# Create a new user account
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username, email, address = (request.form.get(k,'').strip() for k in ('username','email','address'))
        password, confirm = request.form.get('password',''), request.form.get('confirm_password','')
        if not username or not password: flash('Username and password are required.')
        elif password != confirm: flash('Passwords do not match.')
        elif errs := validate_password(password): flash('Password must contain: ' + ', '.join(errs) + '.')
        elif query('SELECT id FROM users WHERE username=?', (username,), one=True): flash('Username already taken.')
        else:
            execute('INSERT INTO users (username,password,role,email,address) VALUES (?,?,0,?,?)',
                    (username, generate_password_hash(password, method='pbkdf2:sha256'), email or None, address or None))
            flash('Account created. Please log in.')
            return redirect(url_for('login'))
    return render_template('register.html')

# Clear session and redirect to login
@app.route('/logout')
def logout(): session.clear(); return redirect(url_for('login'))

# Show cart items and total for current user
@app.route('/cart')
@login_required
def cart():
    items = query('''SELECT cart.id, products.name, products.cost, cart.quantity,
                     (products.cost*cart.quantity) AS line_total, products.stock_level
                     FROM cart JOIN products ON cart.product_id=products.id
                     WHERE cart.user_id=?''', (session['user_id'],))
    return render_template('cart.html', cart_items=items, total=sum(r['line_total'] for r in items))

# Add a product to cart, checking stock
@app.route('/cart/add/<int:product_id>', methods=['POST'])
@login_required
def cart_add(product_id):
    p = query('SELECT stock_level FROM products WHERE id=?', (product_id,), one=True)
    if not p or p['stock_level'] < 1: flash('Sorry, that product is out of stock.'); return redirect(url_for('products'))
    ex = query('SELECT id,quantity FROM cart WHERE user_id=? AND product_id=?', (session['user_id'], product_id), one=True)
    if ex:
        if ex['quantity'] >= p['stock_level']: flash('Cannot add more — insufficient stock.'); return redirect(url_for('products'))
        execute('UPDATE cart SET quantity=quantity+1 WHERE id=?', (ex['id'],))
    else:
        execute('INSERT INTO cart (user_id,product_id,quantity) VALUES (?,?,1)', (session['user_id'], product_id))
    return redirect(url_for('products'))

# Remove a single cart row
@app.route('/cart/remove/<int:cart_id>', methods=['POST'])
@login_required
def cart_remove(cart_id):
    execute('DELETE FROM cart WHERE id=? AND user_id=?', (cart_id, session['user_id']))
    return redirect(url_for('cart'))

# Update quantity or remove if set to zero
@app.route('/cart/update/<int:cart_id>', methods=['POST'])
@login_required
def cart_update(cart_id):
    try:
        qty = int(request.form.get('quantity', 1))
        if qty < 1: execute('DELETE FROM cart WHERE id=? AND user_id=?', (cart_id, session['user_id']))
        else: execute('UPDATE cart SET quantity=? WHERE id=? AND user_id=?', (qty, cart_id, session['user_id']))
    except ValueError: flash('Invalid quantity.')
    return redirect(url_for('cart'))

# Show checkout summary and place order on POST
@app.route('/checkout', methods=['GET', 'POST'])
@login_required
def checkout():
    cart_items = query('''SELECT cart.id, products.id AS product_id, products.name, products.cost,
                          cart.quantity, (products.cost*cart.quantity) AS line_total, products.stock_level
                          FROM cart JOIN products ON cart.product_id=products.id
                          WHERE cart.user_id=?''', (session['user_id'],))
    if not cart_items: flash('Your cart is empty.'); return redirect(url_for('cart'))
    total = sum(r['line_total'] for r in cart_items)
    user  = query('SELECT * FROM users WHERE id=?', (session['user_id'],), one=True)
    if request.method == 'POST':
        db = get_db()
        try:
            # Validate stock before writing anything
            for item in cart_items:
                if item['quantity'] > item['stock_level']:
                    raise ValueError(f"Insufficient stock for {item['name']} (requested {item['quantity']}, available {item['stock_level']}).")
            snapshot = [{'name': r['name'], 'quantity': r['quantity'], 'cost': float(r['cost']), 'line_total': float(r['line_total'])} for r in cart_items]
            # Insert orders, decrement stock, clear cart atomically
            for item in cart_items:
                db.execute('INSERT INTO orders (user_id,product_id,quantity,unit_cost) VALUES (?,?,?,?)',
                           (session['user_id'], item['product_id'], item['quantity'], item['cost']))
                db.execute('UPDATE products SET stock_level=stock_level-? WHERE id=?', (item['quantity'], item['product_id']))
            db.execute('DELETE FROM cart WHERE user_id=?', (session['user_id'],))
            db.commit()
            session['last_order'] = {'order_items': snapshot, 'total': float(total),
                                     'username': user['username'], 'email': user['email'], 'address': user['address']}
            return redirect(url_for('receipt'))
        except ValueError as ve: db.rollback(); flash(str(ve))
        except Exception as e:   db.rollback(); flash(f'Order failed: {e}')
    return render_template('checkout.html', cart_items=cart_items, total=total, user=user)

# Show receipt once then clear from session
@app.route('/receipt')
@login_required
def receipt():
    order = session.pop('last_order', None)
    return render_template('receipt.html', order=order) if order else redirect(url_for('orders'))

# Order history for current user
@app.route('/orders')
@login_required
def orders():
    return render_template('orders.html', orders=query('''
        SELECT orders.id, products.name, orders.quantity, orders.unit_cost,
               (orders.quantity*orders.unit_cost) AS line_total, orders.date
        FROM orders JOIN products ON orders.product_id=products.id
        WHERE orders.user_id=? ORDER BY orders.date DESC''', (session['user_id'],)))

# Admin: view all product stock levels
@app.route('/stock')
@admin_required
def stock():
    return render_template('stock.html', products=query('SELECT id,name,stock_level,cost FROM products ORDER BY name'))

# Admin: update stock level for a product
@app.route('/stock/update/<int:product_id>', methods=['POST'])
@admin_required
def stock_update(product_id):
    try:
        new_stock = int(request.form.get('new_stock', 0))
        if new_stock < 0: raise ValueError
        execute('UPDATE products SET stock_level=? WHERE id=?', (new_stock, product_id))
        flash('Stock updated.')
    except ValueError: flash('Invalid stock value.')
    return redirect(url_for('stock'))

if __name__ == '__main__': app.run(debug=True)