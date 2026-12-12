"""Learning materials: upload, view, download, edit, delete."""
import re

from flask import Blueprint, abort, flash, redirect, render_template, request, send_from_directory, url_for, g

import config
from db import execute, query_all, query_one
from helpers import delete_upload, load_course, login_required, require_manage, require_view, save_upload

bp = Blueprint("materials", __name__, url_prefix="/courses/<int:course_id>/materials")

TYPES = ["lesson", "reading", "slides", "video", "other"]


def get_material_or_404(course_id, material_id):
    material = query_one("SELECT * FROM materials WHERE id = %s AND course_id = %s", (material_id, course_id))
    if material is None:
        abort(404)
    return material


def check_material_form(form):
    errors = []
    if not form.get("title", "").strip():
        errors.append("Title is required.")
    if form.get("type") not in TYPES:
        errors.append("Please choose a type.")
    link = form.get("link", "").strip()
    if link and not re.match(r"^https?://", link):
        errors.append("Link must start with http:// or https://")
    return errors


@bp.route("/")
@login_required
def index(course_id):
    course, access = load_course(course_id)
    require_view(access)

    type_filter = request.args.get("type", "")
    if type_filter in TYPES:
        materials = query_all(
            """SELECT m.*, u.name AS uploader FROM materials m LEFT JOIN users u ON u.id = m.uploaded_by
               WHERE m.course_id = %s AND m.type = %s ORDER BY m.created_at DESC""",
            (course_id, type_filter),
        )
    else:
        materials = query_all(
            """SELECT m.*, u.name AS uploader FROM materials m LEFT JOIN users u ON u.id = m.uploaded_by
               WHERE m.course_id = %s ORDER BY m.created_at DESC""",
            (course_id,),
        )

    return render_template("materials/index.html", tab="materials", materials=materials, types=TYPES, type_filter=type_filter)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create(course_id):
    course, access = load_course(course_id)
    require_manage(access)
    form = {"type": "lesson"}
    errors = []

    if request.method == "POST":
        form = request.form
        errors = check_material_form(form)
        file = request.files.get("file")
        has_file = file is not None and file.filename != ""
        if not has_file and not form.get("link", "").strip():
            errors.append("Please attach a file or provide a link.")

        if not errors:
            file_name, original_name, upload_error = save_upload(file)
            if upload_error:
                errors.append(upload_error)
            else:
                execute(
                    """INSERT INTO materials (course_id, title, description, type, link, file_name, original_name, uploaded_by)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (course_id, form["title"].strip(), form.get("description", "").strip(), form["type"],
                     form.get("link", "").strip(), file_name, original_name, g.user["id"]),
                )
                flash("Material uploaded.", "success")
                return redirect(url_for("materials.index", course_id=course_id))

    return render_template("materials/form.html", tab="materials", form=form, errors=errors, types=TYPES, material=None)


@bp.route("/<int:material_id>/edit", methods=["GET", "POST"])
@login_required
def edit(course_id, material_id):
    course, access = load_course(course_id)
    require_manage(access)
    material = get_material_or_404(course_id, material_id)
    errors = []

    if request.method == "POST":
        form = request.form
        errors = check_material_form(form)

        if not errors:
            # A new file replaces the old one
            file_name = material["file_name"]
            original_name = material["original_name"]
            new_name, new_original, upload_error = save_upload(request.files.get("file"))
            if upload_error:
                errors.append(upload_error)
            elif new_name:
                delete_upload(file_name)
                file_name, original_name = new_name, new_original

        if not errors:
            execute(
                """UPDATE materials SET title = %s, description = %s, type = %s, link = %s,
                          file_name = %s, original_name = %s
                   WHERE id = %s""",
                (form["title"].strip(), form.get("description", "").strip(), form["type"],
                 form.get("link", "").strip(), file_name, original_name, material_id),
            )
            flash("Material updated.", "success")
            return redirect(url_for("materials.index", course_id=course_id))
    else:
        form = material

    return render_template("materials/form.html", tab="materials", form=form, errors=errors, types=TYPES, material=material)


@bp.route("/<int:material_id>/delete", methods=["POST"])
@login_required
def delete(course_id, material_id):
    course, access = load_course(course_id)
    require_manage(access)
    material = get_material_or_404(course_id, material_id)

    delete_upload(material["file_name"])
    execute("DELETE FROM materials WHERE id = %s", (material_id,))
    flash("Material deleted.", "success")
    return redirect(url_for("materials.index", course_id=course_id))


@bp.route("/<int:material_id>/download")
@login_required
def download(course_id, material_id):
    """Downloads the file. Add ?view=1 to open it in the browser instead (PDF, images, text)."""
    course, access = load_course(course_id)
    require_view(access)
    material = get_material_or_404(course_id, material_id)
    if not material["file_name"]:
        abort(404)

    open_in_browser = request.args.get("view") == "1"
    return send_from_directory(
        config.UPLOAD_FOLDER,
        material["file_name"],
        as_attachment=not open_in_browser,
        download_name=material["original_name"],
    )
