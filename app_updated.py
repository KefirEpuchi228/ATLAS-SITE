from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_cors import CORS
from datetime import datetime
import firebase_admin
from firebase_admin import credentials, db

app = Flask(__name__, static_folder='static', template_folder='templates')
CORS(app)

# ==================== КОНФИГУРАЦИЯ ====================

REQUIRED_SCORE = 25
TEST_DURATION = 60
FIREBASE_DB_URL = "https://kdev-579e1-default-rtdb.europe-west1.firebasedatabase.app"
FIREBASE_ENABLED = False

# ==================== FIREBASE ИНИЦИАЛИЗАЦИЯ ====================

try:
    cred = credentials.Certificate("serviceAccountKey.json")
    firebase_admin.initialize_app(cred, {
        'databaseURL': FIREBASE_DB_URL
    })
    FIREBASE_ENABLED = True
    print("✅ Firebase подключён в app.py")
except FileNotFoundError:
    print("⚠️  serviceAccountKey.json не найден.")
except Exception as e:
    print(f"⚠️  Ошибка Firebase: {e}")

# ==================== МАРШРУТЫ ====================

@app.route("/")
def index():
    """Главная страница с тестом"""
    return render_template("index.html")


@app.route("/static/<path:filename>")
def serve_static(filename: str):
    """Раздача статики (CSS/JS)"""
    return send_from_directory("static", filename)


@app.route("/api/validate-code", methods=["POST"])
def validate_code():
    """
    POST /api/validate-code
    body: { "code": "ABC123" }
    Проверяет код в Firebase
    """
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip().upper()

    if not code or len(code) != 6:
        return jsonify({"success": False, "error": "Неверный формат кода"}), 400

    if FIREBASE_ENABLED:
        try:
            ref = db.reference(f"test_codes/{code}")
            code_data = ref.get()
            
            if not code_data:
                return jsonify({"success": False, "error": "Код не найден или истёк"}), 400
            
            user_id = code_data.get("user_id", 0)
            print(f"✅ Код {code} валидирован (user_id: {user_id})")
            
            return jsonify({
                "success": True,
                "user_id": user_id,
                "code": code
            })
        except Exception as e:
            print(f"❌ Ошибка при проверке кода: {e}")
            return jsonify({"success": False, "error": "Ошибка доступа к базе"}), 500
    else:
        # Fallback если Firebase недоступен - просто принимаем код
        print(f"⚠️  Firebase недоступен, принимаю код {code} по умолчанию")
        return jsonify({
            "success": True,
            "user_id": 0,
            "code": code
        })


@app.route("/api/save-result", methods=["POST"])
def save_result():
    """
    POST /api/save-result
    body: { "code": "ABC123", "score": 30, "accuracy": 80 }
    Сохраняет результаты теста в Firebase
    """
    data = request.get_json(silent=True) or {}
    code = (data.get("code") or "").strip().upper()
    score = int(data.get("score") or 0)
    accuracy = int(data.get("accuracy") or 0)

    if not code:
        return jsonify({"success": False, "error": "Код не указан"}), 400

    passed = score >= REQUIRED_SCORE
    user_id = None

    if FIREBASE_ENABLED:
        try:
            # Получаем user_id из test_codes
            code_ref = db.reference(f"test_codes/{code}")
            code_data = code_ref.get()
            if code_data:
                user_id = code_data.get("user_id")

            # Сохраняем результат
            result_ref = db.reference(f"test_results/{code}")
            result_ref.set({
                "score": score,
                "accuracy": accuracy,
                "passed": passed,
                "user_id": user_id,
                "timestamp": datetime.now().isoformat(),
                "required_score": REQUIRED_SCORE
            })
            print(f"✅ Результат {code} сохранён: баллы={score}, точность={accuracy}%, прошёл={passed}, user_id={user_id}")
        except Exception as e:
            print(f"❌ Ошибка сохранения: {e}")
    else:
        print(f"⚠️  Результат {code}: баллы={score}, точность={accuracy}%, прошёл={passed}")

    return jsonify({
        "success": True,
        "passed": passed,
        "score": score,
        "required": REQUIRED_SCORE,
        "user_id": user_id
    })


# ==================== ЗАПУСК СЕРВЕРА ====================

if __name__ == "__main__":
    print("🚀 Запуск веб-сервера на http://localhost:5000")
    print("📝 Статические файлы: /static/")
    print("🎮 Откройте: http://localhost:5000")
    if FIREBASE_ENABLED:
        print("✅ Firebase: подключён")
    else:
        print("⚠️  Firebase: НЕ подключён")
    app.run(host="0.0.0.0", port=5000, debug=True)
