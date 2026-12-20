# User guide

1. **Projects**: upload a `.zip` of your source code. It is extracted safely and analysed, never executed. You can delete a project, re-analyse it, or start or stop live watching.
2. **Dashboard**: shows project, function, class and endpoint counts, generated documents, drift issues and recent activity.
3. **Code Analysis**: shows the file tree, modules, functions and classes with their signatures, documentation coverage, and internal and external dependencies. Click a file to view its source.
4. **Documentation**: choose the mode (docgen / static) and the document kinds, then click *Generate*. You can preview each document, download it or export everything as a ZIP. *Preview apply* shows a diff against the files in the project; *Apply* writes README.md and openapi.* and makes a backup first.
5. **API Explorer**: lists the detected endpoints with their parameters and responses, and shows the generated OpenAPI spec in Swagger UI.
6. **Architecture**: an interactive module graph (React Flow) and a Mermaid diagram.
7. **Drift Detection**: lists issues by severity with expected and found values and a suggested fix. You can re-run the detection, view its history, or propose documentation updates.
8. **Modèle IA entraîné**: shows whether the DocGen weights are present, sets the default generation mode, and has a playground that documents a Python function with DocGen (invented parameters or exceptions are rejected). It also keeps a run log.
9. **History**: every action, with its timestamp.
10. **Settings**: generation mode (docgen / static) and the maximum number of model calls per generation. `docgen` uses the Transformer trained from scratch (`models/docgen/`, see [docgen-pipeline.md](docgen-pipeline.md)); it is available once `python -m training.docgen.train` has produced a model.

**Limits:** the supported languages are Python, JavaScript, TypeScript and Java; DocGen only describes Python code, other languages keep the static descriptions. ROUGE-L and BLEU measure word overlap with the original docstring, not technical correctness. On CPU each description takes a fraction of a second to a few seconds: use *Appels au modèle max par génération* to bound generation time.
