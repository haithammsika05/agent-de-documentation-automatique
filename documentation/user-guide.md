# User guide

1. **Projects**: upload a `.zip` of your source code. It is extracted safely and analysed, never executed. You can delete a project, re-analyse it, or start or stop live watching.
2. **Dashboard**: shows project, function, class and endpoint counts, generated documents, drift issues and recent activity.
3. **Code Analysis**: shows the file tree, modules, functions and classes with their signatures, documentation coverage, and internal and external dependencies. Click a file to view its source.
4. **Documentation**: choose the mode (static / ollama / local_base / finetuned) and the document kinds, then click *Generate*. You can preview each document, download it or export everything as a ZIP. *Preview apply* shows a diff against the files in the project; *Apply* writes README.md and openapi.* and makes a backup first.
5. **API Explorer**: lists the detected endpoints with their parameters and responses, and shows the generated OpenAPI spec in Swagger UI.
6. **Architecture**: an interactive module graph (React Flow) and a Mermaid diagram.
7. **Drift Detection**: lists issues by severity with expected and found values and a suggested fix. You can re-run the detection, view its history, or propose documentation updates.
8. **LLM & Ollama**: shows server status and installed models, lets you pick the model, and has a playground to test documenting a function or a free prompt (`local:base` / `local:finetuned` are accepted as model names for the function task). It also keeps a run log and shows the Modelfile.
9. **Dataset & Entraînement**: CodeSearchNet-Python status (downloaded, preprocessed, number of train / validation / test examples, invalid and duplicate counts) with a *Download & preprocess* button; training controls (number of examples, epochs, dry run, start, stop), live progress, current epoch, training and validation loss with a loss chart; status of the original and fine-tuned models and the choice of the model used for documentation; the original-vs-fine-tuned evaluation table and an *Evaluate* button.
10. **History**: every action, with its timestamp.
11. **Settings**: Ollama URL, models, generation mode (static / ollama / local_base / finetuned) and timeouts.

**Limits:** the supported languages are Python, JavaScript, TypeScript and Java; the local (fine-tuned) model only describes Python code, other languages keep the static descriptions. ROUGE-L and BLEU measure word overlap with the original docstring, not technical correctness. On CPU each local description takes a few seconds: use *Appels LLM max par génération* to bound generation time.
