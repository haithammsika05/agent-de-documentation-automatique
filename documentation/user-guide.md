# User guide

1. **Projects**: upload a `.zip` of your source code. It is extracted safely and analysed, never executed. You can delete a project, re-analyse it, or start or stop live watching.
2. **Dashboard**: shows project, function, class and endpoint counts, generated documents, drift issues and recent activity.
3. **Code Analysis**: shows the file tree, modules, functions and classes with their signatures, documentation coverage, and internal and external dependencies. Click a file to view its source.
4. **Documentation**: choose the mode (docgen / finetuned / local_base / static) and the document kinds, then click *Generate*. You can preview each document, download it or export everything as a ZIP. *Preview apply* shows a diff against the files in the project; *Apply* writes README.md and openapi.* and makes a backup first.
5. **API Explorer**: lists the detected endpoints with their parameters and responses, and shows the generated OpenAPI spec in Swagger UI.
6. **Architecture**: an interactive module graph (React Flow) and a Mermaid diagram.
7. **Drift Detection**: lists issues by severity with expected and found values and a suggested fix. You can re-run the detection, view its history, or propose documentation updates.
8. **Modèles entraînés**: lists the models trained in this project (DocGen from scratch, Qwen 0.5B + LoRA, original Qwen) with whether their weights are present, sets the default generation mode, and has a playground that documents a Python function with the chosen model (invented parameters or exceptions are rejected). It also keeps a run log. No Ollama is used.
9. **Dataset & Entraînement**: CodeSearchNet-Python status (downloaded, preprocessed, number of train / validation / test examples, invalid and duplicate counts) with a *Download & preprocess* button; training controls (number of examples, epochs, dry run, start, stop), live progress, current epoch, training and validation loss with a loss chart; status of the original and fine-tuned models and the choice of the model used for documentation; the original-vs-fine-tuned evaluation table and an *Evaluate* button.
10. **History**: every action, with its timestamp.
11. **Settings**: generation mode (docgen / finetuned / local_base / static) and the maximum number of model calls per generation. `docgen` uses the Transformer trained from scratch (`models/docgen/`, see [docgen-pipeline.md](docgen-pipeline.md)); it is available once `python -m training.docgen.train` has produced a model.

**Limits:** the supported languages are Python, JavaScript, TypeScript and Java; the local models (fine-tuned Qwen and DocGen) only describe Python code, other languages keep the static descriptions. ROUGE-L and BLEU measure word overlap with the original docstring, not technical correctness. On CPU each local description takes a few seconds: use *Appels LLM max par génération* to bound generation time.
