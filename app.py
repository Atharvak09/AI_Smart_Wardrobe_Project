from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from flask_bcrypt import Bcrypt
from flask_jwt_extended import JWTManager, jwt_required, create_access_token, get_jwt_identity
from pymongo import MongoClient
import os, uuid, datetime

# Import custom modules
from utils import allowed_file
from classifier import Classifier
from recommenders import Recommenders
import wardrobe  # Make sure wardrobe.py is in the same folder

# ------------------------------
# App Configuration
# ------------------------------
app = Flask(__name__)

# Allow CORS for all domains and headers
CORS(app, resources={r"/*": {"origins": "*"}}, supports_credentials=True)

app.config["JWT_SECRET_KEY"] = "gvgv5677667"  # Change this in production
bcrypt = Bcrypt(app)
jwt = JWTManager(app)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# ------------------------------
# MongoDB Connection
# ------------------------------
client = MongoClient("mongodb://localhost:27017/")
db = client["clothing_app"]
users = db["users"]

# ------------------------------
# Load AI Models (Safe Loading)
# ------------------------------
try:
    classifier = Classifier()
    recommender = Recommenders()
    print("Models loaded successfully.")
except Exception as e:
    print(f"WARNING: Models failed to load: {e}")
    classifier = None
    recommender = None

# ------------------------------
# Authentication Routes
# ------------------------------
@app.route("/register", methods=["POST"])
def register():
    data = request.json
    email = data.get("email")
    mobile = data.get("mobile")
    password = data.get("password")

    if users.find_one({"$or": [{"email": email}, {"mobile": mobile}]}):
        return jsonify({"error": "User already exists"}), 400

    hashed = bcrypt.generate_password_hash(password).decode()
    users.insert_one({
        "email": email,
        "mobile": mobile,
        "password": hashed,
        "created": datetime.datetime.utcnow()
    })

    return jsonify({"message": "Registered successfully"})

@app.route("/login", methods=["POST"])
def login():
    data = request.json
    login_id = data.get("email_or_mobile")
    password = data.get("password")

    user = users.find_one({"$or": [{"email": login_id}, {"mobile": login_id}]})

    if not user or not bcrypt.check_password_hash(user["password"], password):
        return jsonify({"error": "Invalid credentials"}), 401

    token = create_access_token(identity=str(user["_id"]))
    return jsonify({"token": token})

# ------------------------------
# Prediction Routes
# ------------------------------
@app.route("/predict", methods=["POST"])
@jwt_required()
def predict():
    if 'file' not in request.files:
        return jsonify({"error": "No file part"}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400

    filename = uuid.uuid4().hex + ".jpg"
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    file.save(filepath)

    if classifier:
        try:
            predicted_class, confidence = classifier.predict_image(filepath)
            return jsonify({
                "predicted_class": predicted_class,
                "confidence": confidence,
                "image_path": f"/uploads/{filename}"
            })
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    else:
        return jsonify({"error": "Model not loaded"}), 500

@app.route("/predict-by-path", methods=["POST"])
@jwt_required()
def predict_by_path():
    data = request.get_json()
    file_path = data.get("file_path", "").lstrip("/")

    if not os.path.exists(file_path):
        return jsonify({"error": "File not found"}), 404

    if classifier:
        predicted_class, confidence = classifier.predict_image(file_path)
        return jsonify({
            "predicted_class": predicted_class,
            "confidence": confidence,
            "image_path": "/" + file_path
        })
    return jsonify({"error": "Model not loaded"}), 500

@app.route("/recommend", methods=["POST"])
@jwt_required()
def recommend():
    data = request.json
    cls = data.get("predicted_class")
    if recommender:
        recs = recommender.recommend(cls)
        return jsonify({"predicted_class": cls, "recommendations": recs})
    return jsonify({"recommendations": []})

# ------------------------------
# Wardrobe Routes (THE MISSING PART)
# ------------------------------
@app.route("/wardrobe/list", methods=["GET"])
@jwt_required()
def list_wardrobes():
    user_id = get_jwt_identity()
    return wardrobe.list_wardrobes(user_id)

@app.route("/wardrobe/create", methods=["POST"])
@jwt_required()
def create_w():
    user_id = get_jwt_identity()
    return wardrobe.create_wardrobe(user_id, request.json.get("name"))

@app.route("/wardrobe/add", methods=["POST"])
@jwt_required()
def add_w():
    user_id = get_jwt_identity()
    # This was likely missing in your previous file
    return wardrobe.add_to_wardrobe(
        user_id, 
        request.json.get("wardrobe_name"), 
        request.json.get("image_path")
    )

@app.route("/wardrobe/remove", methods=["POST"])
@jwt_required()
def remove_w():
    user_id = get_jwt_identity()
    return wardrobe.remove_from_wardrobe(user_id, request.json.get("wardrobe_name"), request.json.get("image_path"))

@app.route("/wardrobe/delete", methods=["POST"])
@jwt_required()
def delete_w():
    user_id = get_jwt_identity()
    return wardrobe.delete_wardrobe(user_id, request.json.get("wardrobe_name"))

@app.route("/wardrobe/edit", methods=["POST"])
@jwt_required()
def edit_w():
    user_id = get_jwt_identity()
    return wardrobe.rename_wardrobe(user_id, request.json.get("old_name"), request.json.get("new_name"))

@app.route("/wardrobe/<name>", methods=["GET"])
@jwt_required()
def view_w(name):
    user_id = get_jwt_identity()
    return wardrobe.wardrobe_images(user_id, name)

@app.route("/debug/wardrobes", methods=["GET"])
@jwt_required()
def debug_wardrobes():
    user_id = get_jwt_identity()
    return wardrobe.list_wardrobes(user_id)

# ------------------------------
# Static File Serving
# ------------------------------
@app.route("/uploads/<path:filename>")
def serve_upload(filename):
    return send_from_directory("uploads", filename)

@app.route("/wardrobes/<path:path>")
def serve_wardrobe(path):
    return send_from_directory("wardrobes", path)

if __name__ == "__main__":
    app.run(debug=True, port=5000)