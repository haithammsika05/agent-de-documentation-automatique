# User guide

1. **Projects**: upload a `.zip` of your source code. It is extracted safely and analysed, never executed. You can delete a project, re-analyse it, or start or stop live watching.
2. **Dashboard**: shows project, function, class and endpoint counts, generated documents, drift issues and recent activity.
3. **Code Analysis**: shows the file tree, modules, functions and classes with their signatures, documentation coverage, and internal and external dependencies. Click a file to view its source.
4. **Documentation**: choose the mode (static / ollama / finetuned) and the document kinds, then click *Generate*. You can preview each document, download it or export everything as a ZIP. *Preview apply* shows a diff against the files in the project; *Apply* writes README.md and openapi.* and makes a backup first.
5. **API Explorer**: lists the detected endpoints with their parameters and responses, and shows the generated OpenAPI spec in Swagger UI.
6. **Architecture**: an interactive module graph (React Flow) and a Mermaid diagram.
7. **Drift Detection**: lists issues by severity with expected and found values and a suggested fix. You can re-run the detection, view its history, or propose documentation updates.
8. **Dataset Manager**: shows statistics and the quality report. You can browse examples by stage (verified, train, validation, test, rejected, duplicates), import a JSONL file for validation, export as JSONL, Alpaca or ShareGPT, and re-run the pipeline.
9. **LLM & Ollama**: shows server status and installed models, lets you pick the model, and has a playground to test documenting a function or a free prompt. It also keeps a run log and shows the Modelfile.
10. **Fine-Tuning**: shows the hardware check, the configuration editor, the dry run, start and stop controls, live logs and checkpoints. Training is refused when resources are insufficient.
11. **AI Evaluation**: runs the static, Ollama base and fine-tuned modes on the test split. Unavailable modes are reported as *not run*. You can also enter human ratings.
12. **History**: every action, with its timestamp.
13. **Settings**: Ollama URL, models, generation mode and timeouts.

**Limits:** the supported languages are Python, JavaScript, TypeScript and Java. Text metrics such as ROUGE measure similarity to reference documentation, not technical correctness; the fact metrics (precision, recall and F1 on parameters, exceptions and endpoints) do measure correctness against the code.
