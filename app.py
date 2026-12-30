from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory
import json, os, uuid

app = Flask(__name__)
app.secret_key = 'coregrid_secret_2026'

APPS_FILE = 'apps.json'
UPLOAD_FOLDER = 'downloads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def load_apps():
    if not os.path.exists(APPS_FILE):
        return {}
    with open(APPS_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)

def save_apps(a):
    with open(APPS_FILE, 'w', encoding='utf-8') as f:
        json.dump(a, f, ensure_ascii=False, indent=2)

@app.route('/')
def index():
    apps = load_apps()
    apps_list = []
    for app_id, app in apps.items():
        if app.get('platform') not in ('android', 'windows'):
            continue
        apps_list.append({
            "id": app_id,
            "name": app.get("name", ""),
            "icon": app.get("icon", "🔊"),
            "platform": app.get("platform", "android"),
            "desc": app.get("description", ""),
            "versions": [
                {"v": v.get("version",""), "d": v.get("date",""), "c": v.get("changes",""), "f": v.get("file","")}
                for v in app.get("versions", [])
            ]
        })
    return render_template('index.html', apps_json=json.dumps(apps_list, ensure_ascii=False))

@app.route('/download/<path:filename>')
def download(filename):
    return send_from_directory(UPLOAD_FOLDER, filename, as_attachment=True)

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        if request.form['password'] == 'coregrid2026':
            session['logged_in'] = True
            return redirect(url_for('admin'))
        return render_template('login.html', error='Неверный пароль')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('index'))

@app.route('/admin', methods=['GET','POST'])
def admin():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    apps = load_apps()
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add_app':
            app_id = str(uuid.uuid4().hex[:6])
            apps[app_id] = {
                "name": request.form['name'],
                "description": request.form['description'],
                "icon": request.form.get('icon','🔊'),
                "platform": request.form['platform'],
                "versions": []
            }
            save_apps(apps)
        elif action == 'add_version':
            app_id = request.form['app_id']
            if app_id in apps:
                apps[app_id].setdefault('versions', []).append({
                    "version": request.form['version'],
                    "date": request.form['date'],
                    "changes": request.form['changes'],
                    "file": ""
                })
                save_apps(apps)
        elif action == 'upload_file':
            app_id = request.form['app_id']
            ver_idx = int(request.form['ver_idx'])
            f = request.files['file']
            if f and app_id in apps:
                filename = f.filename
                f.save(os.path.join(UPLOAD_FOLDER, filename))
                apps[app_id]['versions'][ver_idx]['file'] = filename
                save_apps(apps)
        elif action == 'delete_app':
            apps.pop(request.form['app_id'], None)
            save_apps(apps)
        elif action == 'delete_version':
            app_id = request.form['app_id']
            ver_idx = int(request.form['ver_idx'])
            if app_id in apps and 'versions' in apps[app_id]:
                apps[app_id]['versions'].pop(ver_idx, None)
                save_apps(apps)
        return redirect(url_for('admin'))
    return render_template('admin.html', apps=apps)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
