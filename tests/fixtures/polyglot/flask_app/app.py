from flask import Blueprint, Flask, abort, jsonify, request

app = Flask(__name__)
bp = Blueprint("notes", __name__, url_prefix="/api/notes")
NOTES = {}


@bp.route("/", methods=["GET"])
def list_notes():
    """Return all notes, optionally filtered by tag."""
    tag = request.args.get("tag")
    return jsonify([n for n in NOTES.values() if tag is None or tag in n["tags"]])


@bp.route("/<int:note_id>", methods=["GET", "DELETE"])
def note_detail(note_id):
    if note_id not in NOTES:
        abort(404)
    if request.method == "DELETE":
        NOTES.pop(note_id)
        return "", 204
    return jsonify(NOTES[note_id])


@bp.post("/")
def create_note():
    data = request.get_json()
    if not data.get("title"):
        return jsonify({"error": "title is required"}), 400
    note_id = len(NOTES) + 1
    NOTES[note_id] = {"id": note_id, "title": data["title"], "tags": data.get("tags", [])}
    return jsonify(NOTES[note_id]), 201


app.register_blueprint(bp)
