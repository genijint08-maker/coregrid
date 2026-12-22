#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Core Grid — Flask сервер
Управление приложениями и версиями через админку
"""

import os
import json
import uuid
from functools import wraps
from flask import (Flask, render_template, request, redirect, url_for,
                   send_from_directory, flash, session)
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'coregrid-secret-key-change-me-2026'

# Пути
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
APPS_FILE = os.path.join(BASE_DIR, 'apps.json')
DOWNLOADS_DIR = os.path.join(BASE_DIR, 'downloads')
UPLOADS_DIR = os.path.join(DOWNLOADS_DIR)  # файлы хранятся в downloads/

# Разрешённые расширения
ALLOWED_EXTENSIONS = {'apk', 'exe', 'dmg', 'appimage', 'deb', 'rpm', 'zip', 'tar.gz'}

# Админ (в реальном проекте — база данных)
ADMIN_EMAIL = 'admin@coregrid.ru'
ADMIN_PASSWORD = 'admin123'


# ============================================================
# УТИЛИТЫ
# ============================================================
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def load_apps():
    if not os.path.exists(APPS_FILE):
        return {}
    with open(APPS_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_apps(apps):
    with open(APPS_FILE, 'w', encoding='utf-8') as f:
        json.dump(apps, f, ensure_ascii=False, indent=2)


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def get_platform_apps(apps, platform):
    return {k: v for k, v in apps.items() if v.get('platform') == platform}


# ============================================================
# ГЛАВНАЯ СТРАНИЦА
# ============================================================
@app.route('/')
def index():
    apps = load_apps()
    
    # Группируем по платформам
    android_apps = get_platform_apps(apps, 'android')
    windows_apps = get_platform_apps(apps, 'windows')
    macos_apps = get_platform_apps(apps, 'macos')
    linux_apps = get_platform_apps(apps, 'linux')
    
    return render_template('index.html',
                          android_apps=android_apps,
                          windows_apps=windows_apps,
                          macos_apps=macos_apps,
                          linux_apps=linux_apps,
                          apps=apps)


# ============================================================
# СТРАНИЦА ПРИЛОЖЕНИЯ
# ============================================================
@app.route('/app/<app_id>')
def app_page(app_id):
    apps = load_apps()
    if app_id not in apps:
        flash('Приложение не найдено')
        return redirect(url_for('index'))
    return render_template('app.html', app_id=app_id, app=apps[app_id])


# ============================================================
# СКАЧИВАНИЕ ФАЙЛА
# ============================================================
@app.route('/download/<app_id>/<filename>')
def download(app_id, filename):
    apps = load_apps()
    if app_id not in apps:
        flash('Приложение не найдено')
        return redirect(url_for('index'))
    
    # Безопасность: проверяем, что файл реально существует в версиях
    app = apps[app_id]
    file_exists = any(v.get('file') == filename for v in app.get('versions', []))
    if not file_exists:
        flash('Файл не найден')
        return redirect(url_for('index'))
    
    # Ищем файл в папке downloads/{app_id}/
    app_dir = os.path.join(DOWNLOADS_DIR, app_id)
    file_path = os.path.join(app_dir, filename)
    
    if os.path.exists(file_path):
        return send_from_directory(app_dir, filename, as_attachment=True)
    
    # Если нет — ищем в корне downloads/
    if os.path.exists(os.path.join(DOWNLOADS_DIR, filename)):
        return send_from_directory(DOWNLOADS_DIR, filename, as_attachment=True)
    
    flash('Файл не найден на сервере')
    return redirect(url_for('index'))


# ============================================================
# АВТОРИЗАЦИЯ
# ============================================================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '')
        password = request.form.get('password', '')
        
        if email == ADMIN_EMAIL and password == ADMIN_PASSWORD:
            session['logged_in'] = True
            session['email'] = email
            flash('Вход выполнен')
            return redirect(url_for('admin'))
        else:
            flash('Неверный email или пароль')
    
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    session.pop('email', None)
    flash('Вы вышли из системы')
    return redirect(url_for('index'))


# ============================================================
# АДМИНКА
# ============================================================
@app.route('/admin')
@login_required
def admin():
    apps = load_apps()
    return render_template('admin.html', apps=apps)


@app.route('/admin/create_app', methods=['POST'])
@login_required
def create_app():
    name = request.form.get('name', '').strip()
    platform = request.form.get('platform', 'android')
    icon = request.form.get('icon', '🔊')
    description = request.form.get('description', '').strip()
    
    if not name:
        flash('Название обязательно')
        return redirect(url_for('admin'))
    
    apps = load_apps()
    app_id = str(uuid.uuid4())[:8]
    apps[app_id] = {
        'name': name,
        'platform': platform,
        'icon': icon,
        'description': description,
        'versions': []
    }
    save_apps(apps)
    flash(f'Приложение "{name}" создано')
    return redirect(url_for('admin'))


@app.route('/admin/delete_app/<app_id>')
@login_required
def delete_app(app_id):
    apps = load_apps()
    if app_id in apps:
        name = apps[app_id]['name']
        del apps[app_id]
        save_apps(apps)
        flash(f'Приложение "{name}" удалено')
    return redirect(url_for('admin'))


@app.route('/admin/add_version', methods=['POST'])
@login_required
def add_version():
    app_id = request.form.get('app_id', '')
    version = request.form.get('version', '').strip()
    date = request.form.get('date', '').strip()
    changes = request.form.get('changes', '').strip()
    file = request.files.get('file')
    
    if not app_id or not version:
        flash('ID приложения и версия обязательны')
        return redirect(url_for('admin'))
    
    apps = load_apps()
    if app_id not in apps:
        flash('Приложение не найдено')
        return redirect(url_for('admin'))
    
    # Загрузка файла
    filename = ''
    if file and file.filename and allowed_file(file.filename):
        # Создаём папку для приложения
        app_dir = os.path.join(DOWNLOADS_DIR, app_id)
        os.makedirs(app_dir, exist_ok=True)
        
        # Сохраняем файл
        filename = secure_filename(file.filename)
        file_path = os.path.join(app_dir, filename)
        file.save(file_path)
    else:
        # Если файл не загружен — используем имя из формы
        filename = request.form.get('filename', '').strip()
    
    if not filename:
        flash('Файл обязателен')
        return redirect(url_for('admin'))
    
    # Добавляем версию
    apps[app_id]['versions'].append({
        'version': version,
        'date': date,
        'changes': changes,
        'file': filename
    })
    save_apps(apps)
    flash(f'Версия {version} добавлена')
    return redirect(url_for('admin'))


@app.route('/admin/delete_version/<app_id>/<int:version_idx>')
@login_required
def delete_version(app_id, version_idx):
    apps = load_apps()
    if app_id in apps and 0 <= version_idx < len(apps[app_id]['versions']):
        version = apps[app_id]['versions'][version_idx]
        del apps[app_id]['versions'][version_idx]
        save_apps(apps)
        flash(f'Версия {version["version"]} удалена')
    return redirect(url_for('admin'))


# ============================================================
# ЗАПУСК
# ============================================================
if __name__ == '__main__':
    # Создаём папки если нет
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)
    os.makedirs(os.path.join(DOWNLOADS_DIR, 'bassbooster'), exist_ok=True)
    os.makedirs(os.path.join(DOWNLOADS_DIR, 'bassbooster_win'), exist_ok=True)
    
    # Создаём apps.json если нет
    if not os.path.exists(APPS_FILE):
        initial_apps = {
            "123342": {
                "name": "Bass Booster 200",
                "description": "Усилитель басов и эквалайзер. Живые обои, 5 полос, управление из шторки.",
                "icon": "🔊",
                "platform": "android",
                "versions": [
                    {"version": "4.007", "date": "2026-12-22", "changes": "Можно ставить видео на заставку", "file": "4.07.apk"},
                    {"version": "3.5", "date": "2026-12-20", "changes": "Фон из галереи, пресет Обычный", "file": "3.5.apk"}
                ]
            },
            "123343": {
                "name": "Bass Booster 200",
                "description": "Первая версия для Windows. Полный аналог Android-приложения.",
                "icon": "🔊",
                "platform": "windows",
                "versions": [
                    {"version": "4.007", "date": "2026-12-22", "changes": "🎉 Первая Windows-версия!", "file": "BassBooster200.exe"}
                ]
            }
        }
        save_apps(initial_apps)
    
    print("=" * 50)
    print("Core Grid сервер запущен!")
    print("Открой: http://localhost:5000")
    print("Админка: http://localhost:5000/admin")
    print("Логин: admin@coregrid.ru / admin123")
    print("=" * 50)
    
    app.run(debug=True, host='0.0.0.0', port=5000)
