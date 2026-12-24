@app.route('/')
def index():
    import json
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
