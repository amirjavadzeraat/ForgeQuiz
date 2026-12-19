import os
from datetime import datetime
from flask import Flask, render_template, redirect, url_for, request, flash, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key-in-production")
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(app.instance_path, "forgequiz.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
os.makedirs(app.instance_path, exist_ok=True)

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "برای ادامه، ابتدا وارد حساب خود شوید."

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(30), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    quizzes = db.relationship("Quiz", backref="creator", lazy=True)
    attempts = db.relationship("Attempt", backref="player", lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Quiz(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(240), default="")
    category = db.Column(db.String(40), default="عمومی")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    creator_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    questions = db.relationship("Question", backref="quiz", cascade="all, delete-orphan", lazy=True)

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    text = db.Column(db.String(300), nullable=False)
    options = db.Column(db.JSON, nullable=False)
    correct_index = db.Column(db.Integer, nullable=False)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quiz.id"), nullable=False)

class Attempt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    score = db.Column(db.Integer, nullable=False)
    total = db.Column(db.Integer, nullable=False)
    completed_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quiz.id"), nullable=False)
    quiz = db.relationship("Quiz", backref=db.backref("attempts", lazy=True))

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

@app.context_processor
def inject_stats():
    return {"quiz_count": Quiz.query.count(), "user_count": User.query.count()}

@app.route("/")
def index():
    quizzes = Quiz.query.order_by(Quiz.created_at.desc()).limit(8).all()
    top_users = leaderboard_data()
    return render_template("index.html", quizzes=quizzes, top_users=top_users)

@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if len(username) < 3 or len(password) < 8 or "@" not in email:
            flash("نام کاربری باید حداقل ۳ حرف و رمز عبور حداقل ۸ کاراکتر باشد.", "error")
        elif User.query.filter((User.username == username) | (User.email == email)).first():
            flash("این نام کاربری یا ایمیل قبلاً ثبت شده است.", "error")
        else:
            user = User(username=username, email=email)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("حساب شما با موفقیت ساخته شد.", "success")
            return redirect(url_for("dashboard"))
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        identity = request.form.get("identity", "").strip()
        user = User.query.filter((User.username == identity) | (User.email == identity.lower())).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user, remember=True)
            return redirect(url_for("dashboard"))
        flash("اطلاعات ورود صحیح نیست.", "error")
    return render_template("auth.html", mode="login")

@app.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    my_quizzes = Quiz.query.filter_by(creator_id=current_user.id).order_by(Quiz.created_at.desc()).all()
    my_attempts = Attempt.query.filter_by(user_id=current_user.id).order_by(Attempt.completed_at.desc()).limit(6).all()
    return render_template("dashboard.html", my_quizzes=my_quizzes, my_attempts=my_attempts)

@app.route("/create", methods=["GET", "POST"])
@login_required
def create_quiz():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "عمومی").strip()
        texts = request.form.getlist("question[]")
        options = [request.form.getlist(f"option_{i}[]") for i in range(len(texts))]
        corrects = request.form.getlist("correct[]")
        valid = title and len(texts) >= 1 and len(texts) == len(options) == len(corrects)
        if valid:
            quiz = Quiz(title=title, description=description, category=category, creator_id=current_user.id)
            for i, text in enumerate(texts):
                cleaned = [x.strip() for x in options[i] if x.strip()]
                try:
                    correct = int(corrects[i])
                except ValueError:
                    correct = -1
                if not text.strip() or len(cleaned) != 4 or correct not in range(4):
                    valid = False
                    break
                quiz.questions.append(Question(text=text.strip(), options=cleaned, correct_index=correct))
        if not valid:
            flash("لطفاً عنوان و حداقل یک سؤال معتبر با دقیقاً ۴ گزینه وارد کنید.", "error")
        else:
            db.session.add(quiz)
            db.session.commit()
            flash("آزمون شما منتشر شد!", "success")
            return redirect(url_for("quiz_detail", quiz_id=quiz.id))
    return render_template("create.html")

@app.route("/quiz/<int:quiz_id>")
def quiz_detail(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    return render_template("quiz.html", quiz=quiz)

@app.route("/quiz/<int:quiz_id>/play", methods=["GET", "POST"])
@login_required
def play_quiz(quiz_id):
    quiz = db.get_or_404(Quiz, quiz_id)
    if not quiz.questions:
        flash("این آزمون هنوز سؤالی ندارد.", "error")
        return redirect(url_for("quiz_detail", quiz_id=quiz.id))
    if request.method == "POST":
        score = 0
        for question in quiz.questions:
            try:
                answer = int(request.form.get(f"q_{question.id}", -1))
            except ValueError:
                answer = -1
            if answer == question.correct_index:
                score += 1
        attempt = Attempt(score=score, total=len(quiz.questions), user_id=current_user.id, quiz_id=quiz.id)
        db.session.add(attempt)
        db.session.commit()
        return redirect(url_for("result", attempt_id=attempt.id))
    return render_template("play.html", quiz=quiz)

@app.route("/result/<int:attempt_id>")
@login_required
def result(attempt_id):
    attempt = db.get_or_404(Attempt, attempt_id)
    if attempt.user_id != current_user.id:
        abort(403)
    percent = round(attempt.score / attempt.total * 100) if attempt.total else 0
    return render_template("result.html", attempt=attempt, percent=percent)

def leaderboard_data():
    rows = db.session.query(
        User.username, db.func.sum(Attempt.score).label("points"),
        db.func.count(Attempt.id).label("played")
    ).join(Attempt, Attempt.user_id == User.id).group_by(User.id).order_by(db.desc("points")).limit(10).all()
    return rows

@app.route("/leaderboard")
def leaderboard():
    return render_template("leaderboard.html", leaders=leaderboard_data())

@app.cli.command("seed")
def seed():
    """Add sample quizzes for a fresh demo."""
    if Quiz.query.first():
        print("Sample data already exists.")
        return
    user = User(username="demo", email="demo@example.com")
    user.set_password("demo12345")
    db.session.add(user)
    db.session.flush()
    quiz = Quiz(title="چالش دانش عمومی", description="دانشت رو در چند سؤال کوتاه محک بزن.", category="دانش عمومی", creator_id=user.id)
    quiz.questions = [
        Question(text="کدام سیاره به سیاره سرخ معروف است؟", options=["زهره", "مریخ", "مشتری", "عطارد"], correct_index=1),
        Question(text="زبان اصلی اجرای Flask چیست؟", options=["Java", "C++", "Python", "PHP"], correct_index=2),
        Question(text="عدد بعدی در دنباله ۲، ۴، ۸، ۱۶ چیست؟", options=["۲۰", "۲۴", "۳۰", "۳۲"], correct_index=3),
    ]
    db.session.add(quiz)
    db.session.commit()
    print("Demo user: demo / demo12345")

with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
