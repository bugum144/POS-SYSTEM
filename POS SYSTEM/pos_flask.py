from datetime import datetime, date
from collections import defaultdict
from flask import Flask, request, redirect, url_for, render_template_string, flash, g
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import sessionmaker, declarative_base, relationship, scoped_session

# --- Setup ---
app = Flask(__name__)
app.secret_key = "dev-secret"
engine = create_engine("sqlite:///pos.db", echo=False, connect_args={"check_same_thread": False})
SessionFactory = sessionmaker(bind=engine)
Base = declarative_base()

# --- Models ---
class Product(Base):
    __tablename__ = "products"
    id = Column(Integer, primary_key=True)
    sku = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    price = Column(Float, nullable=False, default=0.0)
    stock = Column(Integer, nullable=False, default=0)
    category = Column(String, default="General")

class Customer(Base):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    phone = Column(String, default="")
    email = Column(String, default="")

class Sale(Base):
    __tablename__ = "sales"
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=True)
    total = Column(Float, default=0.0)
    payment_method = Column(String, default="cash")

    customer = relationship("Customer", lazy="joined")
    items = relationship("SaleItem", back_populates="sale", cascade="all,delete-orphan", lazy="joined")

class SaleItem(Base):
    __tablename__ = "sale_items"
    id = Column(Integer, primary_key=True)
    sale_id = Column(Integer, ForeignKey("sales.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    qty = Column(Integer, default=1)
    price = Column(Float, default=0.0)

    sale = relationship("Sale", back_populates="items")
    product = relationship("Product", lazy="joined")

Base.metadata.create_all(engine)

# --- Seed demo data (once) ---
def seed():
    session = SessionFactory()
    if not session.query(Product).first():
        session.bulk_save_objects([
            Product(sku="SKU-1001", name="Cola 330ml", price=1.5, stock=100, category="Beverages"),
            Product(sku="SKU-2001", name="Burger", price=4.0, stock=50, category="Food"),
            Product(sku="SKU-3001", name="T-Shirt L", price=12.0, stock=30, category="Clothing"),
        ])
    if not session.query(Customer).first():
        session.bulk_save_objects([
            Customer(name="Walk-in", phone="", email=""),
            Customer(name="Jane Doe", phone="0123456789", email="jane@example.com"),
        ])
    session.commit()
    session.close()
seed()

# --- Flask session management ---
@app.before_request
def before_request():
    g.session = SessionFactory()

@app.teardown_request
def teardown_request(exception=None):
    session = getattr(g, 'session', None)
    if session is not None:
        session.close()

# --- Templates ---
BASE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>{{ title }}</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <style>
        body { font-family: Arial, sans-serif; margin: 0; background: var(--bg, #f4f6fa); }
        .container { display: flex; min-height: 100vh; }
        .sidebar {
            background: linear-gradient(135deg, #2d3e50 60%, #4e6fae 100%);
            color: #fff;
            width: 220px;
            min-width: 180px;
            padding: 30px 0 0 0;
            display: flex;
            flex-direction: column;
            position: fixed;
            height: 100vh;
            box-shadow: 2px 0 8px rgba(0,0,0,0.07);
            z-index: 2;
            transition: transform 0.2s;
        }
        .sidebar.hide { transform: translateX(-100%); }
        .sidebar .logo {
            font-size: 1.6em;
            font-weight: bold;
            text-align: center;
            margin-bottom: 30px;
            letter-spacing: 2px;
        }
        .sidebar nav {
            display: flex;
            flex-direction: column;
            gap: 8px;
        }
        .sidebar a {
            color: #fff;
            text-decoration: none;
            padding: 12px 32px;
            border-radius: 0 20px 20px 0;
            transition: background 0.2s;
            font-size: 1.08em;
            display: flex;
            align-items: center;
        }
        .sidebar a.active, .sidebar a:hover {
            background: rgba(255,255,255,0.12);
            font-weight: bold;
        }
        .sidebar .menu-icon {
            margin-right: 10px;
            font-size: 1.2em;
        }
        .sidebar .profile {
            margin-top: auto;
            padding: 18px 32px;
            border-top: 1px solid rgba(255,255,255,0.1);
            display: flex;
            align-items: center;
            gap: 12px;
        }
        .sidebar .profile img {
            width: 38px;
            height: 38px;
            border-radius: 50%;
            object-fit: cover;
            border: 2px solid #fff;
        }
        .sidebar .profile .name {
            font-weight: bold;
            font-size: 1.08em;
        }
        .main {
            margin-left: 220px;
            padding: 40px 24px 24px 24px;
            flex: 1;
            transition: margin-left 0.2s;
        }
        .main.full { margin-left: 0; }
        .card {
            background: #fff;
            padding: 22px;
            margin-bottom: 24px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.04);
        }
        table { border-collapse: collapse; width: 100%; }
        th, td { border: 1px solid #e3e6ee; padding: 10px; }
        th { background: #f4f6fa; }
        .grid { display: flex; gap: 24px; }
        .grid .card { flex: 1; }
        .flash { color: #e74c3c; margin-bottom: 18px; font-weight: bold; }
        button {
            background: #4e6fae;
            color: #fff;
            border: none;
            padding: 8px 18px;
            border-radius: 6px;
            cursor: pointer;
            font-size: 1em;
            margin-right: 8px;
            transition: background 0.2s;
        }
        button:hover { background: #2d3e50; }
        input, select {
            padding: 6px 10px;
            border-radius: 5px;
            border: 1px solid #cfd8dc;
            margin: 0 8px 8px 0;
        }
        .toggle-btn {
            position: fixed;
            top: 18px;
            left: 18px;
            background: #4e6fae;
            color: #fff;
            border: none;
            border-radius: 50%;
            width: 38px;
            height: 38px;
            font-size: 1.3em;
            z-index: 10;
            cursor: pointer;
            box-shadow: 0 2px 8px rgba(0,0,0,0.08);
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .theme-switch {
            margin-top: 18px;
            display: flex;
            align-items: center;
            gap: 10px;
        }
        .theme-switch label {
            font-size: 1em;
            font-weight: bold;
        }
        @media (max-width: 900px) {
            .main { margin-left: 0; padding: 18px 8px; }
            .sidebar { position: fixed; width: 220px; min-width: 0; height: 100vh; flex-direction: column; padding: 0; box-shadow: 2px 0 8px rgba(0,0,0,0.07);}
            .sidebar.hide { transform: translateX(-100%); }
            .sidebar nav { flex-direction: column; gap: 8px; }
            .sidebar a { border-radius: 0; padding: 12px 10px; font-size: 1em; justify-content: flex-start; }
            .sidebar .logo { display: block; }
            .toggle-btn { left: 12px; top: 12px; }
        }
        @media (max-width: 600px) {
            .grid { flex-direction: column; gap: 12px; }
            .card { padding: 12px; }
            th, td { padding: 6px; font-size: 0.95em; }
            button { padding: 6px 12px; font-size: 0.95em; }
        }
        /* Dark theme */
        body.dark { --bg: #232a34; }
        body.dark .card { background: #2d3e50; color: #fff; }
        body.dark th { background: #232a34; color: #fff; }
        body.dark td { background: #232a34; color: #fff; }
        body.dark .sidebar { background: linear-gradient(135deg, #232a34 60%, #4e6fae 100%); }
        body.dark .main { background: #232a34; color: #fff; }
        body.dark input, body.dark select { background: #232a34; color: #fff; border: 1px solid #4e6fae; }
        body.dark button { background: #232a34; color: #fff; }
        body.dark button:hover { background: #4e6fae; }
        body.dark .flash { color: #ffb4b4; }
    </style>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.2/css/all.min.css">
</head>
<body>
    <button class="toggle-btn" onclick="toggleSidebar()" title="Menu"><i class="fa fa-bars"></i></button>
    <div class="container">
        <div class="sidebar" id="sidebar">
            <div class="logo">POS System</div>
            <nav>
                <a href="{{ url_for('dashboard') }}" class="{{ 'active' if active=='dashboard' else '' }}">
                    <span class="menu-icon"><i class="fa fa-home"></i></span> Dashboard
                </a>
                <a href="{{ url_for('inventory') }}" class="{{ 'active' if active=='inventory' else '' }}">
                    <span class="menu-icon"><i class="fa fa-boxes"></i></span> Inventory
                </a>
                <a href="{{ url_for('sales_new') }}" class="{{ 'active' if active=='sales' else '' }}">
                    <span class="menu-icon"><i class="fa fa-shopping-cart"></i></span> Sales
                </a>
                <a href="{{ url_for('reports_daily') }}" class="{{ 'active' if active=='reports' else '' }}">
                    <span class="menu-icon"><i class="fa fa-chart-line"></i></span> Reports
                </a>
                <a href="{{ url_for('customers') }}" class="{{ 'active' if active=='customers' else '' }}">
                    <span class="menu-icon"><i class="fa fa-users"></i></span> Customers
                </a>
                <a href="{{ url_for('settings') }}" class="{{ 'active' if active=='settings' else '' }}">
                    <span class="menu-icon"><i class="fa fa-cog"></i></span> Settings
                </a>
            </nav>
            <div class="profile">
                <img src="https://i.pravatar.cc/100?u=admin" alt="Profile">
                <div>
                    <div class="name">Admin</div>
                    <div style="font-size:0.95em;">admin@pos.local</div>
                </div>
            </div>
        </div>
        <div class="main" id="main">
            {% with messages = get_flashed_messages() %}
              {% if messages %}
                <div class="flash">{{ messages[0] }}</div>
              {% endif %}
            {% endwith %}
            {{ content|safe }}
            {% if active == 'settings' %}
            <div class="card theme-switch">
                <label for="theme-toggle"><i class="fa fa-moon"></i> Theme:</label>
                <select id="theme-toggle" onchange="switchTheme(this.value)">
                    <option value="light">Light</option>
                    <option value="dark">Dark</option>
                </select>
            </div>
            <div class="card">
                <h3>Profile</h3>
                <div style="display:flex;align-items:center;gap:18px;">
                    <img src="https://i.pravatar.cc/100?u=admin" alt="Profile" style="width:60px;height:60px;border-radius:50%;border:2px solid #4e6fae;">
                    <div>
                        <div style="font-weight:bold;font-size:1.2em;">Admin</div>
                        <div style="font-size:1em;">admin@pos.local</div>
                        <div style="font-size:0.95em;color:#888;">Role: Administrator</div>
                    </div>
                </div>
                <p style="margin-top:18px;">Profile editing is not available in demo.</p>
            </div>
            {% endif %}
        </div>
    </div>
    <script>
        function toggleSidebar() {
            var sidebar = document.getElementById('sidebar');
            var main = document.getElementById('main');
            sidebar.classList.toggle('hide');
            main.classList.toggle('full');
        }
        function switchTheme(val) {
            if(val === 'dark') {
                document.body.classList.add('dark');
                localStorage.setItem('theme', 'dark');
            } else {
                document.body.classList.remove('dark');
                localStorage.setItem('theme', 'light');
            }
        }
        // Load theme from localStorage
        (function() {
            var theme = localStorage.getItem('theme') || 'light';
            if(theme === 'dark') document.body.classList.add('dark');
            window.addEventListener('DOMContentLoaded', function() {
                var sel = document.getElementById('theme-toggle');
                if(sel) sel.value = theme;
            });
        })();
    </script>
</body>
</html>
"""

def render(page_title, active, content_html):
    return render_template_string(BASE_HTML, title=page_title, active=active, content=content_html)

# --- Routes ---
@app.route("/")
def dashboard():
    s = g.session
    today = date.today()
    start = datetime(today.year, today.month, today.day)
    sales_today = s.query(Sale).filter(Sale.created_at >= start).all()
    total_sales = sum(sale.total for sale in sales_today)
    orders = len(sales_today)
    items_sold = sum(sum(item.qty for item in sale.items) for sale in sales_today)
    low_stock = s.query(Product).filter(Product.stock <= 5).count()
    content = f"""
    <div class="grid">
      <div class="card"><h3>Today’s Sales</h3><div style="font-size:28px;">${total_sales:.2f}</div></div>
      <div class="card"><h3>Orders</h3><div style="font-size:28px;">{orders}</div></div>
      <div class="card"><h3>Items Sold</h3><div style="font-size:28px;">{items_sold}</div></div>
      <div class="card"><h3>Low Stock</h3><div style="font-size:28px;">{low_stock}</div></div>
    </div>
    <div class="card">
      <h3>Quick Actions</h3>
      <a href="{url_for('sales_new')}"><button>New Sale</button></a>
      <a href="{url_for('inventory')}"><button>Add Product</button></a>
      <a href="{url_for('reports_daily')}"><button>Daily Report</button></a>
    </div>
    """
    return render("Dashboard", "dashboard", content)

@app.route("/inventory", methods=["GET", "POST"])
def inventory():
    s = g.session
    if request.method == "POST":
        sku = request.form["sku"].strip()
        name = request.form["name"].strip()
        price = float(request.form["price"])
        stock = int(request.form["stock"])
        category = request.form.get("category","General").strip()
        if s.query(Product).filter_by(sku=sku).first():
            flash("SKU already exists")
        else:
            s.add(Product(sku=sku, name=name, price=price, stock=stock, category=category))
            s.commit()
            flash("Product added")
        return redirect(url_for("inventory"))

    q = request.args.get("q","").strip()
    products = s.query(Product).filter(Product.name.ilike(f"%{q}%")).all() if q else s.query(Product).all()
    rows = "".join(
        f"<tr><td>{p.id}</td><td>{p.sku}</td><td>{p.name}</td><td>${p.price:.2f}</td><td>{p.stock}</td><td>{p.category}</td></tr>"
        for p in products
    )
    form = """
    <div class="card">
      <h3>Add Product</h3>
      <form method="post">
        SKU <input name="sku" required> Name <input name="name" required>
        Price <input name="price" type="number" step="0.01" required>
        Stock <input name="stock" type="number" required>
        Category <input name="category">
        <button type="submit">Add</button>
      </form>
    </div>
    <div class="card">
      <form method="get">
        <input name="q" placeholder="Search name..." value="{q}">
        <button type="submit">Search</button>
      </form>
    </div>
    """
    table = f"""
    <div class="card">
      <h3>Product List</h3>
      <table>
        <tr><th>ID</th><th>SKU</th><th>Name</th><th>Price</th><th>Stock</th><th>Category</th></tr>
        {rows}
      </table>
    </div>
    """
    return render("Inventory", "inventory", form + table)

@app.route("/sales/new", methods=["GET", "POST"])
def sales_new():
    s = g.session
    if request.method == "POST":
        customer_id = request.form.get("customer_id")
        payment_method = request.form.get("payment_method", "cash")
        items = []
        total = 0.0

        index = 1
        while True:
            pid = request.form.get(f"pid_{index}")
            qty = request.form.get(f"qty_{index}")
            if not pid or not qty:
                break
            product = s.get(Product, int(pid))
            q = int(qty)
            if product and q > 0:
                price = float(product.price)
                total += price * q
                items.append((product, q, price))
            index += 1

        if not items:
            flash("No items added")
            return redirect(url_for("sales_new"))

        sale = Sale(customer_id=int(customer_id) if customer_id else None, total=round(total, 2), payment_method=payment_method)
        s.add(sale)
        for product, q, price in items:
            if product.stock < q:
                s.rollback()
                flash(f"Insufficient stock for {product.name}")
                return redirect(url_for("sales_new"))
            s.add(SaleItem(sale=sale, product=product, qty=q, price=price))
            product.stock -= q
        s.commit()
        flash(f"Sale #{sale.id} completed. Total ${sale.total:.2f}")
        return redirect(url_for("sales_new"))

    products = s.query(Product).all()
    customers = s.query(Customer).all()
    product_options = "".join(f'<option value="{p.id}">{p.name} (${p.price:.2f})</option>' for p in products)
    customer_options = '<option value="">Walk-in</option>' + "".join(f'<option value="{c.id}">{c.name}</option>' for c in customers)

    form = f"""
    <div class="card">
      <h3>New Sale</h3>
      <form method="post">
        Customer <select name="customer_id">{customer_options}</select>
        Payment <select name="payment_method">
          <option value="cash">Cash</option>
          <option value="card">Card</option>
        </select>
        <hr>
        <div id="items">
          <div>
            Product <select name="pid_1">{product_options}</select>
            Qty <input name="qty_1" type="number" value="1" min="1" required>
          </div>
        </div>
        <button type="button" onclick="addItem()">Add Item</button>
        <button type="submit">Complete Sale</button>
      </form>
    </div>
    <script>
      let idx = 2;
      function addItem() {{
        let div = document.createElement('div');
        div.innerHTML = 'Product <select name="pid_' + idx + '">{product_options}</select> Qty <input name="qty_' + idx + '" type="number" value="1" min="1" required>';
        document.getElementById('items').appendChild(div);
        idx++;
      }}
    </script>
    """
    return render("Sales", "sales", form)

@app.route("/reports/daily")
def reports_daily():
    s = g.session
    sales = s.query(Sale).all()
    per_day = defaultdict(lambda: {"orders":0, "total":0.0, "items":0})
    for sale in sales:
        d = sale.created_at.date().isoformat()
        per_day[d]["orders"] += 1
        per_day[d]["total"] += sale.total
        per_day[d]["items"] += sum(i.qty for i in sale.items)
    rows = "".join(
        f"<tr><td>{d}</td><td>{v['orders']}</td><td>{v['items']}</td><td>${v['total']:.2f}</td></tr>"
        for d, v in sorted(per_day.items())
    )
    table = f"""
    <div class="card">
      <h3>Daily Sales Report</h3>
      <table>
        <tr><th>Date</th><th>Orders</th><th>Items Sold</th><th>Total</th></tr>
        {rows}
      </table>
    </div>
    """
    return render("Reports · Daily", "reports", table)

@app.route("/customers", methods=["GET", "POST"])
def customers():
    s = g.session
    if request.method == "POST":
        name = request.form["name"].strip()
        phone = request.form.get("phone","").strip()
        email = request.form.get("email","").strip()
        if name:
            s.add(Customer(name=name, phone=phone, email=email)); s.commit()
            flash("Customer added")
        return redirect(url_for("customers"))
    rows = "".join(f"<tr><td>{c.id}</td><td>{c.name}</td><td>{c.phone}</td><td>{c.email}</td></tr>" for c in s.query(Customer).all())
    form = """
    <div class="card">
      <h3>Add Customer</h3>
      <form method="post">
        Name <input name="name" required>
        Phone <input name="phone">
        Email <input name="email">
        <button type="submit">Add</button>
      </form>
    </div>
    """
    table = f"""
    <div class="card">
      <h3>Customer List</h3>
      <table>
        <tr><th>ID</th><th>Name</th><th>Phone</th><th>Email</th></tr>
        {rows}
      </table>
    </div>
    """
    return render("Customers", "customers", form + table)

@app.route("/settings")
def settings():
    content = """
    <div class="card">
      <h3>Settings</h3>
      <p>Settings page (demo).</p>
    </div>
    """
    return render("Settings", "settings", content)

if __name__ == "__main__":
    app.run(debug=True)
