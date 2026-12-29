
from flask import Flask, render_template, request, send_file
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table,
    TableStyle, Image, KeepTogether, HRFlowable
)
from PIL import Image as PILImage, UnidentifiedImageError
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename
from email_validator import validate_email, EmailNotValidError
from io import BytesIO
from xml.sax.saxutils import escape
import os
import re


# ============================================================
# 1. FLASK CONFIGURATION
# ============================================================

app = Flask(__name__)

app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "development-only-change-before-deployment"
)

app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

MAX_TEXT_LENGTH = 5000
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}


# ============================================================
# 2. RESUME FORM DATA
# ============================================================

TEXT_FIELDS = [
    "name",
    "email",
    "phone",
    "location",
    "linkedin",
    "github",
    "portfolio",
    "summary",
    "skills",
    "languages",
    "certificates",
    "awards",
    "interests"
]


def clean_text(value, limit=MAX_TEXT_LENGTH):
    """Clean and limit submitted text."""
    return (value or "").strip()[:limit]


def get_resume_data():
    """Collect all submitted resume information."""

    data = {}

    for field in TEXT_FIELDS:
        data[field] = clean_text(
            request.form.get(field),
            2000 if field == "summary" else 1000
        )

    # Collect multiple education entries.
    data["education"] = []

    education_names = request.form.getlist("edu_institution[]")
    education_degrees = request.form.getlist("edu_degree[]")
    education_dates = request.form.getlist("edu_dates[]")
    education_details = request.form.getlist("edu_details[]")

    for i in range(len(education_names)):
        entry = {
            "institution": clean_text(education_names[i], 200),
            "degree": clean_text(
                education_degrees[i] if i < len(education_degrees) else "",
                200
            ),
            "dates": clean_text(
                education_dates[i] if i < len(education_dates) else "",
                100
            ),
            "details": clean_text(
                education_details[i] if i < len(education_details) else "",
                1000
            )
        }

        if any(entry.values()):
            data["education"].append(entry)

    # Collect multiple work experience entries.
    data["experience"] = []

    job_titles = request.form.getlist("job_title[]")
    companies = request.form.getlist("company[]")
    job_dates = request.form.getlist("job_dates[]")
    job_descriptions = request.form.getlist("job_description[]")

    for i in range(len(job_titles)):
        entry = {
            "title": clean_text(job_titles[i], 200),
            "company": clean_text(
                companies[i] if i < len(companies) else "",
                200
            ),
            "dates": clean_text(
                job_dates[i] if i < len(job_dates) else "",
                100
            ),
            "description": clean_text(
                job_descriptions[i] if i < len(job_descriptions) else "",
                1500
            )
        }

        if any(entry.values()):
            data["experience"].append(entry)

    # Collect multiple projects.
    data["projects"] = []

    project_names = request.form.getlist("project_name[]")
    project_technologies = request.form.getlist("project_technologies[]")
    project_descriptions = request.form.getlist("project_description[]")
    project_links = request.form.getlist("project_link[]")

    for i in range(len(project_names)):
        entry = {
            "name": clean_text(project_names[i], 200),
            "technologies": clean_text(
                project_technologies[i]
                if i < len(project_technologies) else "",
                300
            ),
            "description": clean_text(
                project_descriptions[i]
                if i < len(project_descriptions) else "",
                1500
            ),
            "link": clean_text(
                project_links[i] if i < len(project_links) else "",
                500
            )
        }

        if any(entry.values()):
            data["projects"].append(entry)

    return data


# ============================================================
# 3. PROFILE PHOTO PROCESSING
# ============================================================

def process_photo(uploaded_file):

    if not uploaded_file or not uploaded_file.filename:
        return None

    extension = os.path.splitext(uploaded_file.filename)[1].lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise ValueError("Please upload a JPG or PNG image.")

    try:
        uploaded_file.stream.seek(0)

        image = PILImage.open(uploaded_file.stream)

        if image.format not in {"JPEG", "PNG"}:
            raise ValueError("Only JPG and PNG images are supported.")

        image.verify()

        uploaded_file.stream.seek(0)
        image = PILImage.open(uploaded_file.stream)

        # Correct orientation from phone photographs.
        from PIL import ImageOps
        image = ImageOps.exif_transpose(image)

        image = image.convert("RGB")
        image.thumbnail((600, 600))

        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=88)
        buffer.seek(0)

        return buffer

    except (UnidentifiedImageError, OSError):
        raise ValueError("The uploaded file is not a valid image.")


# ============================================================
# 4. SAFE PARAGRAPH FORMATTING
# ============================================================

def make_paragraph(text, style):

    safe_text = escape(str(text or ""))
    safe_text = safe_text.replace("\n", "<br/>")

    return Paragraph(safe_text, style)


def add_section(story, title, accent, heading_style):

    story.append(Spacer(1, 5))
    story.append(Paragraph(escape(title.upper()), heading_style))
    story.append(
        HRFlowable(
            width="100%",
            thickness=1.2,
            color=accent,
            spaceAfter=8
        )
    )


def add_bullet_list(story, value, style):

    items = [
        item.strip()
        for item in (value or "").splitlines()
        if item.strip()
    ]

    for item in items:
        story.append(
            make_paragraph("•  " + item, style)
        )
        story.append(Spacer(1, 3))


# ============================================================
# 5. GENERATE PROFESSIONAL PDF
# ============================================================

def generate_pdf(data, photo_buffer=None):

    pdf_buffer = BytesIO()

    document = SimpleDocTemplate(
        pdf_buffer,
        pagesize=A4,
        rightMargin=17 * mm,
        leftMargin=17 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"{data['name']} - Resume",
        author=data["name"]
    )

    # ResumeCraft colour palette.
    plum = colors.HexColor("#542344")
    marigold = colors.HexColor("#E5A928")
    silver = colors.HexColor("#AEB3BC")
    dark = colors.HexColor("#29252C")
    muted = colors.HexColor("#69646D")
    light = colors.HexColor("#F7F5F7")

    styles = getSampleStyleSheet()

    name_style = ParagraphStyle(
        "ResumeName",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=25,
        leading=30,
        textColor=plum,
        spaceAfter=4
    )

    contact_style = ParagraphStyle(
        "ResumeContact",
        fontName="Helvetica",
        fontSize=8.5,
        leading=13,
        textColor=muted
    )

    heading_style = ParagraphStyle(
        "ResumeHeading",
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=15,
        textColor=plum,
        spaceBefore=5,
        spaceAfter=4
    )

    body_style = ParagraphStyle(
        "ResumeBody",
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=dark,
        alignment=TA_LEFT,
        spaceAfter=4
    )

    detail_style = ParagraphStyle(
        "ResumeDetail",
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=muted
    )

    item_title_style = ParagraphStyle(
        "ResumeItemTitle",
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=13,
        textColor=dark,
        spaceAfter=2
    )

    story = []

    # --------------------------------------------------------
    # HEADER
    # --------------------------------------------------------

    header_content = [
        Paragraph(
            escape(data["name"] or "My Resume"),
            name_style
        )
    ]

    contact_parts = [
        data["email"],
        data["phone"],
        data["location"]
    ]

    contact_line = "  |  ".join(
        escape(item) for item in contact_parts if item
    )

    if contact_line:
        header_content.append(
            Paragraph(contact_line, contact_style)
        )

    links = [
        data["linkedin"],
        data["github"],
        data["portfolio"]
    ]

    link_line = "  |  ".join(
        escape(item) for item in links if item
    )

    if link_line:
        header_content.append(
            Paragraph(link_line, contact_style)
        )

    if photo_buffer:
        photo_buffer.seek(0)

        profile_photo = Image(
            photo_buffer,
            width=27 * mm,
            height=27 * mm,
            kind="proportional"
        )

        profile_photo.hAlign = "RIGHT"

        header_table = Table(
            [[header_content, profile_photo]],
            colWidths=[document.width - 32 * mm, 32 * mm]
        )
    else:
        header_table = Table(
            [[header_content]],
            colWidths=[document.width]
        )

    header_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), light),
            ("BOX", (0, 0), (-1, -1), 0.6, silver),
            ("LINEBELOW", (0, 0), (-1, -1), 3, marigold),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 12),
            ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ("TOPPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10)
        ])
    )

    story.append(header_table)
    story.append(Spacer(1, 12))

    # --------------------------------------------------------
    # PROFESSIONAL SUMMARY
    # --------------------------------------------------------

    if data["summary"]:
        add_section(story, "Professional Summary", marigold, heading_style)
        story.append(make_paragraph(data["summary"], body_style))

    # --------------------------------------------------------
    # EDUCATION
    # --------------------------------------------------------

    if data["education"]:
        add_section(story, "Education", marigold, heading_style)

        for item in data["education"]:

            block = []

            title = item["degree"] or item["institution"]

            if title:
                block.append(
                    Paragraph(escape(title), item_title_style)
                )

            if item["institution"] and item["degree"]:
                block.append(
                    make_paragraph(item["institution"], detail_style)
                )

            if item["dates"]:
                block.append(
                    make_paragraph(item["dates"], detail_style)
                )

            if item["details"]:
                block.append(
                    make_paragraph(item["details"], body_style)
                )

            story.append(KeepTogether(block))
            story.append(Spacer(1, 6))

    # --------------------------------------------------------
    # EXPERIENCE
    # --------------------------------------------------------

    if data["experience"]:
        add_section(story, "Experience", marigold, heading_style)

        for item in data["experience"]:

            block = []

            title = item["title"] or item["company"]

            if title:
                block.append(
                    Paragraph(escape(title), item_title_style)
                )

            if item["company"]:
                block.append(
                    make_paragraph(item["company"], detail_style)
                )

            if item["dates"]:
                block.append(
                    make_paragraph(item["dates"], detail_style)
                )

            if item["description"]:
                block.append(
                    make_paragraph(item["description"], body_style)
                )

            story.append(KeepTogether(block))
            story.append(Spacer(1, 6))

    # --------------------------------------------------------
    # PROJECTS
    # --------------------------------------------------------

    if data["projects"]:
        add_section(story, "Projects", marigold, heading_style)

        for item in data["projects"]:

            block = []

            if item["name"]:
                block.append(
                    Paragraph(escape(item["name"]), item_title_style)
                )

            if item["technologies"]:
                block.append(
                    make_paragraph(
                        "Technologies: " + item["technologies"],
                        detail_style
                    )
                )

            if item["description"]:
                block.append(
                    make_paragraph(item["description"], body_style)
                )

            if item["link"]:
                block.append(
                    make_paragraph("Project link: " + item["link"], detail_style)
                )

            story.append(KeepTogether(block))
            story.append(Spacer(1, 7))

    # --------------------------------------------------------
    # SKILLS
    # --------------------------------------------------------

    if data["skills"]:
        add_section(story, "Technical Skills", marigold, heading_style)
        add_bullet_list(story, data["skills"], body_style)

    # --------------------------------------------------------
    # CERTIFICATIONS
    # --------------------------------------------------------

    if data["certificates"]:
        add_section(story, "Certifications", marigold, heading_style)
        add_bullet_list(story, data["certificates"], body_style)

    # --------------------------------------------------------
    # ACHIEVEMENTS
    # --------------------------------------------------------

    if data["awards"]:
        add_section(story, "Achievements", marigold, heading_style)
        add_bullet_list(story, data["awards"], body_style)

    # --------------------------------------------------------
    # LANGUAGES
    # --------------------------------------------------------

    if data["languages"]:
        add_section(story, "Languages", marigold, heading_style)
        add_bullet_list(story, data["languages"], body_style)

    # --------------------------------------------------------
    # INTERESTS
    # --------------------------------------------------------

    if data["interests"]:
        add_section(story, "Interests", marigold, heading_style)
        add_bullet_list(story, data["interests"], body_style)

    document.build(story)

    pdf_buffer.seek(0)

    return pdf_buffer


# ============================================================
# 6. FORM ROUTE
# ============================================================

@app.route("/", methods=["GET", "POST"])
def resume_form():

    if request.method == "POST":

        data = get_resume_data()

        if not data["name"] or not data["email"] or not data["phone"]:
            return render_template(
                "form.html",
                error="Name, email and phone number are required.",
                data=data
            )

        try:
            validate_email(
                data["email"],
                check_deliverability=False
            )

        except EmailNotValidError:
            return render_template(
                "form.html",
                error="Please enter a valid email address.",
                data=data
            )

        try:
            photo_buffer = process_photo(
                request.files.get("photo")
            )

            pdf_file = generate_pdf(data, photo_buffer)

            filename = secure_filename(data["name"]) or "resume"

            return send_file(
                pdf_file,
                mimetype="application/pdf",
                as_attachment=True,
                download_name=f"{filename}_resume.pdf"
            )

        except ValueError as error:
            return render_template(
                "form.html",
                error=str(error),
                data=data
            )

    return render_template("form.html", data={})


# ============================================================
# 7. ERROR HANDLING
# ============================================================

@app.errorhandler(RequestEntityTooLarge)
def file_too_large(error):

    return (
        "File upload is too large. Maximum request size is 5 MB.",
        413
    )


# ============================================================
# 8. RUN APPLICATION
# ============================================================

if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=os.environ.get("FLASK_DEBUG") == "1"
    )
