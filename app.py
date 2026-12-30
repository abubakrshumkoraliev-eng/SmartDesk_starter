import os
from datetime import datetime, timezone, timedelta
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, flash, abort, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY")
if not app.config["SECRET_KEY"]:
    # For local development only. Set SECRET_KEY on hosting before production.
    app.config["SECRET_KEY"] = "dev-only-change-this-before-deploying"
app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get(
    "DATABASE_URL", "sqlite:///smartdesk.db"
).replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "0") == "1"

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
csrf = CSRFProtect(app)


class Tenant(db.Model):
    __tablename__ = "tenants"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    users = db.relationship("User", backref="tenant", lazy=True)
    customers = db.relationship("Customer", backref="tenant", lazy=True)
    orders = db.relationship("Order", backref="tenant", lazy=True)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="owner")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Customer(db.Model):
    __tablename__ = "customers"
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), nullable=False, index=True)
    name = db.Column(db.String(160), nullable=False)
    phone = db.Column(db.String(50), default="")
    note = db.Column(db.String(500), default="")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class Order(db.Model):
    __tablename__ = "orders"
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey("tenants.id"), nullable=False, index=True)
    customer_name = db.Column(db.String(160), nullable=False)
    product = db.Column(db.String(160), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    amount = db.Column(db.Numeric(12, 2), nullable=False, default=0)
    status = db.Column(db.String(30), nullable=False, default="new")
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class LoginAttempt(db.Model):
    """Muvaffaqiyatsiz kirishlar. Bazada turadi, shuning uchun barcha worker'lar ko'radi."""
    __tablename__ = "login_attempts"
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(320), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, index=True)


MAX_LOGIN_ATTEMPTS = 5
LOGIN_WINDOW = timedelta(minutes=15)


def csv_safe(value):
    # Excel formula sifatida o'qimasligi uchun oldiga apostrof qo'yiladi.
    if value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def tenant_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.tenant_id:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


@app.route("/")
def home():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        shop_name = request.form.get("shop_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not all([name, shop_name, email, password]):
            flash("Barcha maydonlarni to‘ldiring.", "error")
        elif len(password) < 10:
            flash("Parol kamida 10 ta belgidan iborat bo‘lsin.", "error")
        elif User.query.filter_by(email=email).first():
            flash("Bu email allaqachon ro‘yxatdan o‘tgan.", "error")
        else:
            tenant = Tenant(name=shop_name)
            db.session.add(tenant)
            db.session.flush()
            user = User(tenant_id=tenant.id, name=name, email=email, role="owner")
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("SmartDesk hisobingiz yaratildi.", "success")
            return redirect(url_for("dashboard"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        key = f"{request.remote_addr}|{email[:255]}"
        LoginAttempt.query.filter(LoginAttempt.created_at < now - LOGIN_WINDOW).delete()
        db.session.commit()
        if LoginAttempt.query.filter_by(key=key).count() >= MAX_LOGIN_ATTEMPTS:
            flash("Urinishlar juda ko‘p. 15 daqiqadan keyin qayta urinib ko‘ring.", "error")
            return render_template("login.html"), 429
        user = User.query.filter_by(email=email).first()
        if user and user.check_password(password):
            LoginAttempt.query.filter_by(key=key).delete()
            db.session.commit()
            login_user(user)
            return redirect(url_for("dashboard"))
        db.session.add(LoginAttempt(key=key, created_at=now))
        db.session.commit()
        flash("Email yoki parol noto‘g‘ri.", "error")
    return render_template("login.html")


@app.post("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("login"))


@app.route("/dashboard")
@tenant_required
def dashboard():
    tid = current_user.tenant_id
    customer_count = Customer.query.filter_by(tenant_id=tid).count()
    order_count = Order.query.filter_by(tenant_id=tid).count()
    # Balans faqat bekor qilinmagan buyurtmalar summasidan hisoblanadi.
    total_sales = db.session.query(func.coalesce(func.sum(Order.amount), 0)).filter(
        Order.tenant_id == tid,
        Order.status != "cancelled"
    ).scalar()

    recent_orders = Order.query.filter_by(tenant_id=tid).order_by(
        Order.created_at.desc()
    ).limit(10).all()

    # Oxirgi 7 kun uchun tushum va buyurtmalar soni.
    today = datetime.now(timezone.utc).date()
    chart_labels = []
    chart_sales = []
    chart_orders = []
    for days_ago in range(6, -1, -1):
        day = today - timedelta(days=days_ago)
        start = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
        end = start + timedelta(days=1)
        day_orders = Order.query.filter(
            Order.tenant_id == tid,
            Order.created_at >= start,
            Order.created_at < end,
            Order.status != "cancelled"
        ).all()
        chart_labels.append(day.strftime("%d.%m"))
        chart_sales.append(round(sum(float(order.amount) for order in day_orders), 2))
        chart_orders.append(len(day_orders))

    return render_template(
        "dashboard.html",
        customer_count=customer_count,
        order_count=order_count,
        total_sales=total_sales,
        recent_orders=recent_orders,
        chart_labels=chart_labels,
        chart_sales=chart_sales,
        chart_orders=chart_orders
    )


@app.route("/customers", methods=["GET", "POST"])
@tenant_required
def customers_page():
    tid = current_user.tenant_id
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        note = request.form.get("note", "").strip()
        if not name:
            flash("Mijoz ismini kiriting.", "error")
        else:
            db.session.add(Customer(tenant_id=tid, name=name, phone=phone, note=note))
            db.session.commit()
            flash("Mijoz qo‘shildi.", "success")
        return redirect(url_for("customers_page"))
    customers = Customer.query.filter_by(tenant_id=tid).order_by(Customer.created_at.desc()).all()
    return render_template("customers.html", customers=customers)


@app.post("/customers/<int:customer_id>/delete")
@tenant_required
def delete_customer(customer_id):
    customer = Customer.query.filter_by(id=customer_id, tenant_id=current_user.tenant_id).first_or_404()
    db.session.delete(customer)
    db.session.commit()
    flash("Mijoz o‘chirildi.", "success")
    return redirect(url_for("customers_page"))


@app.route("/orders", methods=["GET", "POST"])
@tenant_required
def orders_page():
    tid = current_user.tenant_id
    if request.method == "POST":
        customer_name = request.form.get("customer_name", "").strip()
        product = request.form.get("product", "").strip()
        status = request.form.get("status", "new")
        try:
            quantity = max(1, int(request.form.get("quantity", "1")))
            amount = max(0, float(request.form.get("amount", "0")))
        except (ValueError, TypeError):
            flash("Miqdor va summa raqam bo‘lishi kerak.", "error")
            return redirect(url_for("orders_page"))
        if not customer_name or not product:
            flash("Mijoz va mahsulotni kiriting.", "error")
        elif status not in {"new", "processing", "completed", "cancelled"}:
            flash("Buyurtma holati noto‘g‘ri.", "error")
        else:
            db.session.add(Order(tenant_id=tid, customer_name=customer_name,
                                 product=product, quantity=quantity, amount=amount, status=status))
            db.session.commit()
            flash("Buyurtma qo‘shildi.", "success")
        return redirect(url_for("orders_page"))
    orders = Order.query.filter_by(tenant_id=tid).order_by(Order.created_at.desc()).all()
    return render_template("orders.html", orders=orders)


@app.post("/orders/<int:order_id>/status")
@tenant_required
def update_order_status(order_id):
    order = Order.query.filter_by(id=order_id, tenant_id=current_user.tenant_id).first_or_404()
    status = request.form.get("status", "")
    if status not in {"new", "processing", "completed", "cancelled"}:
        abort(400)
    order.status = status
    db.session.commit()
    flash("Buyurtma holati yangilandi.", "success")
    return redirect(url_for("orders_page"))


@app.get("/export/orders.csv")
@tenant_required
def export_orders():
    import csv
    import io
    from flask import Response
    rows = Order.query.filter_by(tenant_id=current_user.tenant_id).order_by(Order.created_at.desc()).all()
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["ID", "Mijoz", "Mahsulot", "Miqdor", "Summa", "Holat", "Sana"])
    for o in rows:
        writer.writerow([o.id, csv_safe(o.customer_name), csv_safe(o.product), o.quantity, str(o.amount), o.status, o.created_at.isoformat()])
    return Response("\ufeff" + output.getvalue(), mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": "attachment; filename=smartdesk_orders.csv"})


@app.get("/health")
def health():
    return jsonify(status="ok")


@app.errorhandler(403)
def forbidden(_):
    return render_template("error.html", code=403, message="Bu sahifaga ruxsatingiz yo‘q."), 403


@app.errorhandler(404)
def not_found(_):
    return render_template("error.html", code=404, message="Sahifa yoki ma’lumot topilmadi."), 404


with app.app_context():
    db.create_all()


if __name__ == "__main__":
    # Development only. Production hosting should run: gunicorn app:app
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
