
import os
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# --------------------------------------------------
# OUTILS GENERAUX
# --------------------------------------------------

def get_value(data, *keys, default=None):
    for key in keys:
        if isinstance(data, dict) and key in data:
            return data[key]
    return default


def safe_text(value):
    return escape(str(value if value is not None else ""))


def as_list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    if value is None:
        return []
    return [value]


def draw_page_number(canvas, document):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748b"))

    canvas.drawString(
        1.5 * cm,
        1 * cm,
        "DocuGenius AI - Rapport technique"
    )

    canvas.drawRightString(
        A4[0] - 1.5 * cm,
        1 * cm,
        f"Page {document.page}"
    )

    canvas.restoreState()


# --------------------------------------------------
# IDENTIFICATION DU PROJET
# --------------------------------------------------

def get_project_root(files):
    paths = []

    for item in files:
        if not isinstance(item, dict):
            continue

        filename = get_value(item, "file", "fichier")

        if filename:
            paths.append(Path(filename).resolve())

    if not paths:
        return None

    try:
        common = Path(os.path.commonpath([str(p) for p in paths]))

        if common.is_file():
            common = common.parent

        return common

    except (ValueError, OSError):
        return paths[0].parent


def get_project_name(analysis, project_root):
    original_name = get_value(
        analysis,
        "project_name",
        "nom_du_projet",
        default="Projet analysé"
    )

    if project_root:
        folder_name = project_root.name

        # Évite d'utiliser un UUID comme nom du projet.
        if folder_name and folder_name != original_name:
            return folder_name

    return original_name


# --------------------------------------------------
# ARBORESCENCE
# --------------------------------------------------

def build_project_tree(files, project_root):
    tree = ["Racine du projet/"]

    directories = set()
    filenames = set()

    for item in files:
        if not isinstance(item, dict):
            continue

        filename = get_value(item, "file", "fichier")

        if not filename:
            continue

        path = Path(filename)

        try:
            relative = path.relative_to(project_root)
        except (ValueError, TypeError):
            relative = Path(path.name)

        parent = relative.parent

        if str(parent) != ".":
            parts = parent.parts

            for index in range(1, len(parts) + 1):
                directories.add("/".join(parts[:index]))

        filenames.add(str(relative).replace("\\", "/"))

    for directory in sorted(directories):
        depth = directory.count("/") + 1
        tree.append("    " * depth + directory.split("/")[-1] + "/")

    for filename in sorted(filenames):
        depth = filename.count("/") + 1
        tree.append("    " * depth + Path(filename).name)

    return tree


# --------------------------------------------------
# DEPENDANCES
# --------------------------------------------------

def detect_dependencies(project_root, files):
    dependencies = set()
    dependency_file_found = False

    if project_root:
        requirements = project_root / "requirements.txt"

        if requirements.is_file():
            dependency_file_found = True

            try:
                for line in requirements.read_text(
                    encoding="utf-8-sig"
                ).splitlines():
                    line = line.strip()

                    if line and not line.startswith("#"):
                        dependencies.add(line)

            except OSError:
                pass

        pyproject = project_root / "pyproject.toml"

        if pyproject.is_file():
            dependency_file_found = True

            try:
                for line in pyproject.read_text(
                    encoding="utf-8-sig"
                ).splitlines():
                    line = line.strip()

                    if line.startswith('"') or line.startswith("'"):
                        dependencies.add(line.strip(",").strip('"').strip("'"))

            except OSError:
                pass

    imported_modules = set()

    for item in files:
        if not isinstance(item, dict):
            continue

        for imported in as_list(
            get_value(item, "imports", default=[])
        ):
            if isinstance(imported, str):
                imported_modules.add(imported.split(".")[0])

    return (
        sorted(dependencies),
        sorted(imported_modules),
        dependency_file_found
    )


# --------------------------------------------------
# ANALYSE DES TESTS
# --------------------------------------------------

def detect_test_files(files):
    test_files = []

    for item in files:
        if not isinstance(item, dict):
            continue

        filename = str(
            get_value(item, "file", "fichier", default="")
        )

        name = Path(filename).name.lower()

        if name.startswith("test_") or name.endswith("_test.py"):
            test_files.append(filename)

    return test_files


# --------------------------------------------------
# GENERATION PDF
# --------------------------------------------------

def save_pdf_report(
    analysis: dict,
    api_analysis: dict,
    output_path: str
) -> str:

    output = Path(output_path).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    files = as_list(
        get_value(analysis, "files", "fichiers", default=[])
    )

    routes = as_list(
        get_value(api_analysis, "routes", default=[])
    )

    project_root = get_project_root(files)
    project_name = get_project_name(analysis, project_root)

    dependencies, imports, dependency_file_found = (
        detect_dependencies(project_root, files)
    )

    test_files = detect_test_files(files)

    total_files = get_value(
        analysis,
        "total_files",
        "total_python_files",
        default=len(files)
    )

    successful = get_value(
        analysis,
        "successful_files",
        "fichiers_réussis",
        default=0
    )

    errors = get_value(
        analysis,
        "error_files",
        "fichiers_erreur",
        default=0
    )

    functions = get_value(
        analysis,
        "total_functions",
        "total_functions_detected",
        default=None
    )

    if functions is None:
        functions = sum(
            len(as_list(get_value(
                item, "functions", "fonctions", default=[]
            )))
            for item in files if isinstance(item, dict)
        )

    classes = get_value(
        analysis,
        "total_classes",
        default=None
    )

    if classes is None:
        classes = sum(
            len(as_list(get_value(
                item, "classes", default=[]
            )))
            for item in files if isinstance(item, dict)
        )

    success_rate = (
        round(successful / total_files * 100, 2)
        if total_files else 0
    )

    # --------------------------------------------------
    # STYLES
    # --------------------------------------------------

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="CoverTitleDG",
        parent=styles["Title"],
        fontSize=30,
        leading=38,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#172554"),
        spaceAfter=18
    ))

    styles.add(ParagraphStyle(
        name="CoverSubtitleDG",
        parent=styles["Normal"],
        fontSize=13,
        leading=20,
        alignment=TA_CENTER,
        textColor=colors.HexColor("#64748b")
    ))

    styles.add(ParagraphStyle(
        name="SectionDG",
        parent=styles["Heading1"],
        fontSize=17,
        leading=22,
        textColor=colors.HexColor("#1d4ed8"),
        spaceBefore=12,
        spaceAfter=14
    ))

    styles.add(ParagraphStyle(
        name="SubsectionDG",
        parent=styles["Heading2"],
        fontSize=12,
        leading=16,
        textColor=colors.HexColor("#1e40af"),
        spaceBefore=10,
        spaceAfter=6
    ))

    styles.add(ParagraphStyle(
        name="SmallDG",
        parent=styles["BodyText"],
        fontSize=8,
        leading=11
    ))

    styles.add(ParagraphStyle(
        name="BodyDG",
        parent=styles["BodyText"],
        fontSize=9,
        leading=14,
        spaceAfter=6
    ))

    styles.add(ParagraphStyle(
        name="TreeDG",
        parent=styles["Code"],
        fontName="Courier",
        fontSize=8,
        leading=12,
        textColor=colors.HexColor("#334155")
    ))

    # --------------------------------------------------
    # DOCUMENT
    # --------------------------------------------------

    story = []

    # PAGE 1 : COUVERTURE

    story.extend([
        Spacer(1, 4 * cm),

        Paragraph(
            "DocuGenius AI",
            styles["CoverTitleDG"]
        ),

        Paragraph(
            "RAPPORT AUTOMATIQUE D'ANALYSE<br/>"
            "ET DE DOCUMENTATION LOGICIELLE",
            styles["CoverSubtitleDG"]
        ),

        Spacer(1, 2.5 * cm),

        Paragraph(
            f"<b>Projet analysé :</b> {safe_text(project_name)}",
            styles["Heading2"]
        ),

        Spacer(1, 0.5 * cm),

        Paragraph(
            f"<b>Date de génération :</b> "
            f"{datetime.now().strftime('%d/%m/%Y à %H:%M')}",
            styles["BodyDG"]
        ),

        Spacer(1, 4 * cm),

        Paragraph(
            "Document généré automatiquement "
            "par la plateforme DocuGenius AI.",
            styles["CoverSubtitleDG"]
        ),

        PageBreak()
    ])

    # PAGE 2 : SOMMAIRE

    story.append(
        Paragraph("Sommaire", styles["SectionDG"])
    )

    sections = [
        ["01", "Résumé de l'analyse"],
        ["02", "Architecture et arborescence"],
        ["03", "Fichiers analysés"],
        ["04", "Fonctions, classes et méthodes"],
        ["05", "Documentation des API"],
        ["06", "Dépendances et bibliothèques"],
        ["07", "Tests détectés et qualité"],
        ["08", "Conclusion et limites"]
    ]

    toc_table = Table(
        [["N°", "Section"]] + sections,
        colWidths=[2 * cm, 14 * cm]
    )

    toc_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172554")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f8fafc")),
        ("PADDING", (0, 0), (-1, -1), 10),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    story.extend([
        toc_table,
        PageBreak()
    ])

    # SECTION 1 : RESUME

    story.append(
        Paragraph("1. Résumé de l'analyse", styles["SectionDG"])
    )

    metrics = [
        ["Indicateur", "Résultat"],
        ["Nom du projet", safe_text(project_name)],
        ["Fichiers Python", str(total_files)],
        ["Fichiers analysés avec succès", str(successful)],
        ["Fichiers en erreur", str(errors)],
        ["Taux de réussite", f"{success_rate} %"],
        ["Fonctions détectées", str(functions)],
        ["Classes détectées", str(classes)],
        ["Endpoints API détectés", str(len(routes))],
        ["Fichiers de tests détectés", str(len(test_files))]
    ]

    metrics_table = Table(
        metrics,
        colWidths=[9 * cm, 8 * cm]
    )

    metrics_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172554")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#f8fafc")),
        ("PADDING", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE")
    ]))

    story.extend([
        metrics_table,
        Spacer(1, 0.5 * cm),
        Paragraph(
            "Ce tableau présente les principaux indicateurs "
            "issus de l'analyse statique du projet.",
            styles["BodyDG"]
        ),
        PageBreak()
    ])

    # SECTION 2 : ARCHITECTURE

    story.append(
        Paragraph("2. Architecture et arborescence", styles["SectionDG"])
    )

    story.append(
        Paragraph(
            "Cette section présente la structure des fichiers "
            "Python détectés pendant l'analyse.",
            styles["BodyDG"]
        )
    )

    tree = build_project_tree(files, project_root)

    for line in tree:
        story.append(
            Paragraph(safe_text(line), styles["TreeDG"])
        )

    if not tree:
        story.append(
            Paragraph(
                "Arborescence indisponible.",
                styles["BodyDG"]
            )
        )

    story.append(PageBreak())

    # SECTION 3 : FICHIERS

    story.append(
        Paragraph("3. Fichiers analysés", styles["SectionDG"])
    )

    file_rows = [["Fichier", "Lignes", "Statut"]]

    for item in files:
        if not isinstance(item, dict):
            continue

        filename = get_value(
            item, "file", "fichier", default="Inconnu"
        )

        lines = get_value(
            item, "lines", "lignes", default=0
        )

        status = get_value(
            item, "status", "statut", default="Analysé"
        )

        file_rows.append([
            Paragraph(
                safe_text(Path(str(filename)).name),
                styles["SmallDG"]
            ),
            str(lines),
            safe_text(status)
        ])

    if len(file_rows) == 1:
        file_rows.append(["Aucun fichier disponible", "", ""])

    file_table = Table(
        file_rows,
        colWidths=[10 * cm, 2 * cm, 5 * cm],
        repeatRows=1
    )

    file_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dbeafe")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("PADDING", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP")
    ]))

    story.extend([
        file_table,
        PageBreak()
    ])

    # SECTION 4 : FONCTIONS ET CLASSES

    story.append(
        Paragraph(
            "4. Fonctions, classes et méthodes",
            styles["SectionDG"]
        )
    )

    found_details = False

    for item in files:
        if not isinstance(item, dict):
            continue

        filename = get_value(
            item, "file", "fichier", default="Fichier inconnu"
        )

        file_functions = as_list(
            get_value(item, "functions", "fonctions", default=[])
        )

        file_classes = as_list(
            get_value(item, "classes", default=[])
        )

        if not file_functions and not file_classes:
            continue

        found_details = True

        story.append(
            Paragraph(
                f"<b>Fichier :</b> {safe_text(Path(str(filename)).name)}",
                styles["SubsectionDG"]
            )
        )

        for function in file_functions:
            name = get_value(
                function, "name", "nom", default="Fonction"
            )

            line = get_value(
                function, "line", "ligne", default="?"
            )

            params = as_list(
                get_value(
                    function, "parameters", "paramètres", default=[]
                )
            )

            docstring = get_value(
                function, "docstring", default=None
            )

            story.append(
                Paragraph(
                    f"<b>Fonction :</b> {safe_text(name)}",
                    styles["BodyDG"]
                )
            )

            story.append(
                Paragraph(
                    f"Ligne : {safe_text(line)} | "
                    f"Paramètres : {safe_text(', '.join(map(str, params)) if params else 'Aucun')}",
                    styles["SmallDG"]
                )
            )

            if docstring:
                story.append(
                    Paragraph(
                        f"Description : {safe_text(docstring)}",
                        styles["SmallDG"]
                    )
                )

            story.append(Spacer(1, 5))

        for class_item in file_classes:
            class_name = get_value(
                class_item, "name", "nom", default="Classe"
            )

            class_line = get_value(
                class_item, "line", "ligne", default="?"
            )

            story.append(
                Paragraph(
                    f"<b>Classe :</b> {safe_text(class_name)}",
                    styles["BodyDG"]
                )
            )

            story.append(
                Paragraph(
                    f"Ligne : {safe_text(class_line)}",
                    styles["SmallDG"]
                )
            )

            class_doc = get_value(
                class_item, "docstring", default=None
            )

            if class_doc:
                story.append(
                    Paragraph(
                        f"Description : {safe_text(class_doc)}",
                        styles["SmallDG"]
                    )
                )

            methods = as_list(
                get_value(class_item, "methods", default=[])
            )

            for method in methods:
                method_name = get_value(
                    method, "name", "nom", default="Méthode"
                )

                method_params = as_list(
                    get_value(
                        method, "parameters", "paramètres", default=[]
                    )
                )

                story.append(
                    Paragraph(
                        f"Méthode : {safe_text(method_name)} | "
                        f"Paramètres : {safe_text(', '.join(map(str, method_params)) if method_params else 'Aucun')}",
                        styles["SmallDG"]
                    )
                )

            story.append(Spacer(1, 8))

    if not found_details:
        story.append(
            Paragraph(
                "Aucune fonction ou classe détaillée n'a été trouvée.",
                styles["BodyDG"]
            )
        )

    story.append(PageBreak())

    # SECTION 5 : API

    story.append(
        Paragraph("5. Documentation des API", styles["SectionDG"])
    )

    story.append(
        Paragraph(
            "Les routes ci-dessous ont été détectées à partir "
            "des décorateurs API présents dans les fichiers analysés.",
            styles["BodyDG"]
        )
    )

    route_rows = [[
        "Méthode",
        "Chemin",
        "Fonction",
        "Paramètres"
    ]]

    for route in routes:
        method = get_value(
            route, "method", "méthode", default=""
        )

        path = get_value(
            route, "path", "chemin", default=""
        )

        function = get_value(
            route, "function", "fonction", default=""
        )

        parameters = as_list(
            get_value(
                route, "parameters", "paramètres", default=[]
            )
        )

        route_rows.append([
            safe_text(method),
            Paragraph(safe_text(path), styles["SmallDG"]),
            Paragraph(safe_text(function), styles["SmallDG"]),
            Paragraph(
                safe_text(", ".join(map(str, parameters)) if parameters else "Aucun"),
                styles["SmallDG"]
            )
        ])

    if len(route_rows) == 1:
        route_rows.append(["Aucune route détectée", "", "", ""])

    route_table = Table(
        route_rows,
        colWidths=[2.5 * cm, 4.5 * cm, 4.5 * cm, 5.5 * cm],
        repeatRows=1
    )

    route_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dcfce7")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("PADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP")
    ]))

    story.extend([
        route_table,
        PageBreak()
    ])

    # SECTION 6 : DEPENDANCES

    story.append(
        Paragraph("6. Dépendances et bibliothèques", styles["SectionDG"])
    )

    if dependency_file_found:
        story.append(
            Paragraph(
                "Fichier de dépendances détecté.",
                styles["BodyDG"]
            )
        )
    else:
        story.append(
            Paragraph(
                "Aucun fichier requirements.txt ou pyproject.toml "
                "n'a été détecté à la racine identifiée du projet.",
                styles["BodyDG"]
            )
        )

    story.append(
        Paragraph("Dépendances déclarées", styles["SubsectionDG"])
    )

    if dependencies:
        for dependency in dependencies:
            story.append(
                Paragraph(
                    f"• {safe_text(dependency)}",
                    styles["SmallDG"]
                )
            )
    else:
        story.append(
            Paragraph(
                "Aucune dépendance déclarée détectée.",
                styles["BodyDG"]
            )
        )

    story.append(
        Paragraph("Modules importés dans les fichiers analysés", styles["SubsectionDG"])
    )

    if imports:
        story.append(
            Paragraph(
                safe_text(", ".join(imports)),
                styles["BodyDG"]
            )
        )
    else:
        story.append(
            Paragraph(
                "Aucun import exploitable détecté.",
                styles["BodyDG"]
            )
        )

    story.append(PageBreak())

    # SECTION 7 : TESTS ET QUALITE

    story.append(
        Paragraph("7. Tests détectés et qualité", styles["SectionDG"])
    )

    story.append(
        Paragraph(
            f"Nombre de fichiers de tests détectés : {len(test_files)}",
            styles["BodyDG"]
        )
    )

    if test_files:
        for filename in test_files:
            story.append(
                Paragraph(
                    f"• {safe_text(Path(filename).name)}",
                    styles["SmallDG"]
                )
            )
    else:
        story.append(
            Paragraph(
                "Aucun fichier de test Python reconnu par les règles "
                "de détection n'a été trouvé.",
                styles["BodyDG"]
            )
        )

    story.append(Spacer(1, 12))

    story.append(
        Paragraph(
            "Important : cette section indique uniquement les fichiers "
            "de tests détectés. Elle ne constitue pas un résultat "
            "d'exécution de pytest.",
            styles["BodyDG"]
        )
    )

    story.append(
        Paragraph("Indicateurs de l'analyse", styles["SubsectionDG"])
    )

    quality_rows = [
        ["Indicateur", "Résultat"],
        ["Fichiers analysés", str(total_files)],
        ["Fichiers réussis", str(successful)],
        ["Fichiers en erreur", str(errors)],
        ["Taux de réussite", f"{success_rate} %"]
    ]

    quality_table = Table(
        quality_rows,
        colWidths=[9 * cm, 8 * cm]
    )

    quality_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#172554")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("PADDING", (0, 0), (-1, -1), 8)
    ]))

    story.extend([
        quality_table,
        PageBreak()
    ])

    # SECTION 8 : CONCLUSION ET LIMITES

    story.append(
        Paragraph("8. Conclusion et limites", styles["SectionDG"])
    )

    story.append(
        Paragraph(
            f"L'analyse automatique du projet {safe_text(project_name)} "
            f"a permis d'examiner {total_files} fichiers Python, "
            f"avec {successful} fichiers analysés avec succès et "
            f"{errors} fichiers en erreur.",
            styles["BodyDG"]
        )
    )

    story.append(
        Paragraph(
            f"L'analyse a identifié {functions} fonctions, "
            f"{classes} classes et {len(routes)} endpoints API.",
            styles["BodyDG"]
        )
    )

    story.append(
        Paragraph(
            "DocuGenius AI fournit ainsi une première documentation "
            "technique structurée à partir du code source.",
            styles["BodyDG"]
        )
    )

    story.append(
        Paragraph("Limites de l'analyse", styles["SubsectionDG"])
    )

    limitations = [
        "L'analyse repose sur les fichiers et informations effectivement détectés.",
        "Les routes dynamiques ou les préfixes de route peuvent ne pas être entièrement reconstitués.",
        "Les dépendances sont limitées aux fichiers de configuration et imports reconnus.",
        "La présence de fichiers de tests ne garantit pas leur exécution ni leur réussite.",
        "La documentation générée doit être vérifiée par un développeur."
    ]

    for limitation in limitations:
        story.append(
            Paragraph(
                f"• {safe_text(limitation)}",
                styles["SmallDG"]
            )
        )

    story.append(Spacer(1, 1 * cm))

    story.append(
        Paragraph(
            "Rapport généré automatiquement par DocuGenius AI.",
            styles["CoverSubtitleDG"]
        )
    )

    # --------------------------------------------------
    # CREATION DU PDF
    # --------------------------------------------------

    document = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.7 * cm,
        title=f"Rapport DocuGenius AI - {project_name}",
        author="DocuGenius AI"
    )

    document.build(
        story,
        onFirstPage=draw_page_number,
        onLaterPages=draw_page_number
    )

    return str(output)
