from flask import Flask, render_template, send_from_directory, abort, redirect, url_for, request, flash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import os
import json
import sqlite3

app = Flask(__name__)
app.secret_key = 'coregrid_secret_2026'

UPLOAD_FOLDER = 'downloads'
ALLOWED_EXTENSIONS = {'apk', 'exe', 'msi', 'zip'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

APPS_FILE = 'apps.json'

# Загрузка/сохранение приложений
def load_apps():
    if os.path.exists(APPS_FILE):
        with open(APPS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}

def save_apps(apps):
    with open(APPS_FILE, 'w', encoding='utf-8') as f:
        json.dump(apps, f, ensure_ascii=False, indent=2)

APPS = load_apps()

# Авторизация
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

DB = 'users.db'

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute('''CREATE TABLE IF NOT EXISTS users
                    (id INTEGER PRIMARY KEY, email TEXT UNIQUE, password TEXT)''')
    conn.commit()
    conn.close()

class User(UserMixin):
    def __init__(self, id, email):
        self.id = id
        self.email = email

@login_manager.user_loader
def load_user(user_id):
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    if user:
        return User(user['id'], user['email'])
    return None

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# === СТРАНИЦЫ ===

@app.route('/')
def index():
    apps = load_apps()
    android_apps = {k: v for k, v in apps.items() if v.get('platform') == 'android'}
    windows_apps = {k: v for k, v in apps.items() if v.get('platform') == 'windows'}
    return render_template('index.html', android_apps=android_apps, windows_apps=windows_apps)

@app.route('/app/<app_id>')
def app_page(app_id):
    apps = load_apps()
    if app_id not in apps:
        abort(404)
    return render_template('app.html', app=apps[app_id], app_id=app_id)

@app.route('/download/<app_id>/<filename>')
def download(app_id, filename):
    file_path = os.path.join('downloads', app_id, filename)
    if not os.path.exists(file_path):
        abort(404)
    return send_from_directory(os.path.join('downloads', app_id), filename, as_attachment=True)

# === АВТОРИЗАЦИЯ ===

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        conn = get_db()
        user = conn.execute('SELECT * FROM users WHERE email = ?', (email,)).fetchone()
        conn.close()
        if user and check_password_hash(user['password'], password):
            login_user(User(user['id'], user['email']))
            return redirect(url_for('admin'))
        flash('Неверный email или пароль')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('index'))

# === АДМИНКА ===

@app.route('/admin')
@login_required
def admin():
    apps = load_apps()
    return render_template('admin.html', apps=apps)

@app.route('/admin/create_app', methods=['POST'])
@login_required
def create_app():
    app_id = request.form['app_id']
    name = request.form['name']
    description = request.form['description']
    icon = request.form['icon']
    platform = request.form['platform']

    apps = load_apps()
    if app_id in apps:
        flash('Такое ID уже существует')
        return redirect(url_for('admin'))

    apps[app_id] = {
        'name': name,
        'description': description,
        'icon': icon,
        'platform': platform,
        'versions': []
    }
    save_apps(apps)

    # Создаём папку для файлов
    os.makedirs(os.path.join('downloads', app_id), exist_ok=True)

    flash(f'Приложение "{name}" создано')
    return redirect(url_for('admin'))

@app.route('/admin/add_version', methods=['POST'])
@login_required
def add_version():
    app_id = request.form['app_id']
    apps = load_apps()
    if app_id not in apps:
        flash('Приложение не найдено')
        return redirect(url_for('admin'))

    version = request.form['version']
    date = request.form['date']
    changes = request.form['changes']
    file = request.files['file']

    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        folder = os.path.join(app.config['UPLOAD_FOLDER'], app_id)
        os.makedirs(folder, exist_ok=True)
        file.save(os.path.join(folder, filename))

        apps[app_id]['versions'].insert(0, {
            'version': version,
            'date': date,
            'changes': changes,
            'file': filename
        })
        save_apps(apps)
        flash(f'Версия {version} добавлена')
    else:
        flash('Неверный файл')

    return redirect(url_for('admin'))

@app.route('/admin/delete_version/<app_id>/<int:idx>')
@login_required
def delete_version(app_id, idx):
    apps = load_apps()
    if app_id in apps and idx < len(apps[app_id]['versions']):
        apps[app_id]['versions'].pop(idx)
        save_apps(apps)
        flash('Версия удалена')
    return redirect(url_for('admin'))

@app.route('/admin/delete_app/<app_id>')
@login_required
def delete_app(app_id):
    apps = load_apps()
    if app_id in apps:
        del apps[app_id]
        save_apps(apps)
        flash('Приложение удалено')
    return redirect(url_for('admin'))

# === СОЗДАНИЕ АДМИНА (один раз) ===

@app.route('/setup_admin')
def setup_admin():
    email = request.args.get('email')
    password = request.args.get('pass')
    if not email or not password:
        return 'Укажи ?email=...&pass=...'
    conn = get_db()
    try:
        conn.execute('INSERT INTO users (email, password) VALUES (?, ?)',
                     (email, generate_password_hash(password)))
        conn.commit()
        return f'Админ создан: {email}'
    except sqlite3.IntegrityError:
        return 'Такой email уже есть'
    finally:
        conn.close()

if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
