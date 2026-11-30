from pathlib import Path
import shutil

path = Path("src/App.jsx")
source = path.read_text(encoding="utf-8")

# Sauvegarde de sécurité
backup = Path("src/App.jsx.backup")
shutil.copy2(path, backup)

replacements = [
    (
        '  const [aiExplanation, setAiExplanation] = useState("");',
        '''  const [aiExplanation, setAiExplanation] = useState("");
  const [aiDocMaxItems, setAiDocMaxItems] = useState(5);
  const [aiDocumentation, setAiDocumentation] = useState(null);'''
    ),
    (
        '  async function downloadFile(endpoint, filename, expectedType) {',
        '''  async function generateAiDocumentation() {
    const data = await post(
      "/api/ai/generate-documentation",
      {
        project_path: projectPath.trim(),
        max_items: Number(aiDocMaxItems)
      },
      "Génération de la documentation IA"
    );

    if (data) setAiDocumentation(data);
  }

  async function downloadFile(endpoint, filename, expectedType) {'''
    ),
    (
        '          <section className="panel results-panel">',
        '''          <section className="panel tools-panel ai-assistant-panel">
            <div className="section-top">
              <div>
                <div className="panel-kicker">DOCUMENTATION AUTOMATIQUE • OLLAMA</div>
                <h2>Documentation intelligente du projet</h2>
                <p className="muted">
                  Analysez les fonctions et classes Python et générez
                  automatiquement AI_DOCUMENTATION.md.
                </p>
              </div>
              <span className="connection"><i /> QWEN 2.5:3B</span>
            </div>

            <div className="ai-actions">
              <label className="ai-field">
                <span className="field-label">Nombre d'éléments à analyser (1 à 40)</span>
                <input
                  className="path-input"
                  type="number"
                  min="1"
                  max="40"
                  value={aiDocMaxItems}
                  onChange={e => setAiDocMaxItems(
                    Math.min(40, Math.max(1, Number(e.target.value) || 1))
                  )}
                  disabled={busy}
                />
              </label>

              <button
                className="download-btn ai-generate-button"
                onClick={generateAiDocumentation}
                disabled={busy || !hasProject}
              >
                <Icon name="spark" />
                {busy && activeAction === "Génération de la documentation IA"
                  ? "Analyse en cours..."
                  : "Générer AI_DOCUMENTATION.md"}
              </button>
            </div>

            {aiDocumentation && (
              <div className="ai-result">
                <div className="routes-heading">
                  <div>
                    <div className="panel-kicker">RÉSULTAT DE L'ANALYSE IA</div>
                    <h3>Documentation générée avec succès</h3>
                  </div>
                  <span>Ollama local</span>
                </div>

                <div className="stats-grid">
                  <div className="stat-card">
                    <span>Fichiers parcourus</span>
                    <strong>{aiDocumentation.result?.scanned_files ?? 0}</strong>
                  </div>
                  <div className="stat-card">
                    <span>Éléments analysés</span>
                    <strong>{aiDocumentation.result?.items_analyzed ?? 0}</strong>
                  </div>
                  <div className="stat-card">
                    <span>Analyses réussies</span>
                    <strong className="stat-green">
                      {aiDocumentation.result?.successful_items ?? 0}
                    </strong>
                  </div>
                  <div className="stat-card">
                    <span>Analyses échouées</span>
                    <strong>{aiDocumentation.result?.failed_items ?? 0}</strong>
                  </div>
                </div>

                <button
                  className="download-btn"
                  onClick={() => downloadFile(
                    "/api/ai/download-documentation",
                    "AI_DOCUMENTATION.md",
                    "text"
                  )}
                  disabled={busy}
                >
                  <Icon name="download" />
                  Télécharger AI_DOCUMENTATION.md
                </button>
              </div>
            )}
          </section>

          <section className="panel results-panel">'''
    )
]

for old, new in replacements:
    count = source.count(old)
    if count != 1:
        raise SystemExit(
            f"Modification annulée : élément attendu une fois, trouvé {count} fois : {old[:80]}"
        )
    source = source.replace(old, new, 1)

path.write_text(source, encoding="utf-8")
print("App.jsx modifié avec succès.")
print("Sauvegarde créée : src/App.jsx.backup")
print("Nouvelle fonctionnalité : génération et téléchargement IA.")
