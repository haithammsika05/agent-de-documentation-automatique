import { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import "./App.css";

const aiStyles = `
.ai-assistant-panel { margin-top: 22px; }
.ai-input-grid { display: grid; grid-template-columns: minmax(130px, 190px) 1fr; gap: 16px; margin-top: 18px; }
.ai-field { display: flex; flex-direction: column; gap: 8px; min-width: 0; }
.ai-field .field-label { font-size: 12px; font-weight: 700; letter-spacing: .04em; }
.ai-code-input { width: 100%; min-height: 190px; resize: vertical; box-sizing: border-box; border: 1px solid rgba(130,140,170,.28); border-radius: 12px; padding: 14px; background: rgba(10,15,30,.55); color: inherit; font: 13px/1.6 Consolas, monospace; outline: none; }
.ai-code-input:focus, .ai-field select:focus { border-color: #8b7cf6; }
.ai-actions { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; margin-top: 14px; }
.ai-actions small { color: var(--muted, #9299ad); font-size: 12px; }
.ai-generate-button { cursor: pointer; }
.ai-generate-button:disabled { opacity: .55; cursor: not-allowed; }
.ai-result { margin-top: 22px; padding-top: 18px; border-top: 1px solid rgba(130,140,170,.2); }
.ai-explanation { text-align: left; white-space: normal; overflow-wrap: anywhere; max-height: 560px; overflow: auto; padding: 22px; border-radius: 12px; background: rgba(10,15,30,.72); color: inherit; font: 14px/1.8 Inter, Arial, sans-serif; }
.ai-explanation h1, .ai-explanation h2, .ai-explanation h3, .ai-explanation h4 { color: #a99aff; margin: 20px 0 12px; line-height: 1.35; }
.ai-explanation p { margin: 10px 0; }
.ai-explanation ul, .ai-explanation ol { padding-left: 25px; margin: 10px 0; }
.ai-explanation li { margin: 6px 0; }
.ai-explanation pre { overflow-x: auto; padding: 15px; border-radius: 10px; background: #080d1b; }
.ai-explanation code { font-family: Consolas, monospace; }
.ai-explanation :not(pre) > code { padding: 2px 5px; border-radius: 5px; background: rgba(169,154,255,.13); }
.ai-explanation blockquote { margin: 14px 0; padding: 8px 14px; border-left: 3px solid #a99aff; color: #b9c2d8; background: rgba(169,154,255,.06); }
@media (max-width: 700px) { .ai-input-grid { grid-template-columns: 1fr; } }
`;



const API = "http://127.0.0.1:8000";

function Icon({ name }) {
  const shapes = {
    upload: <><path d="M12 16V4m-5 5 5-5 5 5M4 20h16" /></>,
    scan: <><path d="M4 8V4h4m8 0h4v4m0 8v4h-4m-8 0H4v-4" /><path d="M7 12h10M12 7v10" /></>,
    api: <><path d="m8 7-5 5 5 5m8-10 5 5-5 5M14 4l-4 16" /></>,
    file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8M8 17h8" /></>,
    pdf: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6" /><path d="M8 17v-6h2a1.5 1.5 0 0 1 0 3H8m6 3v-6h1a3 3 0 0 1 0 6z" /></>,
    download: <><path d="M12 3v12m-5-5 5 5 5-5M5 17v4h14v-4" /></>,
    check: <path d="m5 12 4 4L19 6" />,
    code: <><path d="m8 7-5 5 5 5m8-10 5 5-5 5M14 4l-4 16" /></>,
    alert: <><path d="M12 3 2.8 19a2 2 0 0 0 1.7 3h15a2 2 0 0 0 1.7-3zM12 9v5m0 3h.01" /></>,
    spark: <><path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" /></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5" /><path d="M5.6 9A7 7 0 0 1 18 6l2 6M4 12l2 6a7 7 0 0 0 12.4-3" /></>,
  };
  return <svg className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{shapes[name] || shapes.file}</svg>;
}

function errorText(value) {
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map(x => typeof x === "string" ? x : `${Array.isArray(x.loc) ? x.loc.join(" → ") + " : " : ""}${x.msg || JSON.stringify(x)}`).join("\\n");
  return value?.detail || value?.message || value?.msg || JSON.stringify(value) || "Erreur inconnue.";
}

async function parseResponse(response) {
  const type = response.headers.get("content-type") || "";
  const data = type.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) throw new Error(errorText(data?.detail || data));
  return data;
}

export default function App() {
  const [projectPath, setProjectPath] = useState("");
  const [selectedFile, setSelectedFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [activeAction, setActiveAction] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [analysis, setAnalysis] = useState(null);
  const [apiAnalysis, setApiAnalysis] = useState(null);
  const [updateResult, setUpdateResult] = useState(null);
  const [changes, setChanges] = useState(null);
  const [artifacts, setArtifacts] = useState({ readme: null, apiDocs: null, pdf: null, architecture: null });
  const [aiCode, setAiCode] = useState("");
  const [aiLanguage, setAiLanguage] = useState("python");
  const [aiExplanation, setAiExplanation] = useState("");
  const [aiDocMaxItems, setAiDocMaxItems] = useState(5);
  const [aiDocumentation, setAiDocumentation] = useState(null);


  const hasProject = Boolean(projectPath.trim());
  const stats = analysis?.analysis || analysis?.analyse || analysis || {};
  const routes = apiAnalysis?.api_analysis?.routes || apiAnalysis?.routes || [];
  const totalRoutes = apiAnalysis?.api_analysis?.total_routes ?? apiAnalysis?.total_routes ?? routes.length;
  const projectLabel = useMemo(() => selectedFile?.name?.replace(/\\.zip$/i, "") || projectPath.replace(/[\\\\/]+$/, "").split(/[\\\\/]/).pop() || "Aucun projet importé", [selectedFile, projectPath]);

  async function post(endpoint, body, label) {
    if (!hasProject) { setError("Importez un projet ZIP avant de lancer une opération."); return null; }
    setBusy(true); setActiveAction(label); setError(""); setNotice("");
    try {
      const response = await fetch(`${API}${endpoint}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const data = await parseResponse(response);
      setNotice(data.message || `${label} terminé avec succès.`);
      return data;
    } catch (e) { setError(e.message || `Erreur pendant ${label}.`); return null; }
    finally { setBusy(false); setActiveAction(""); }
  }

  async function uploadProject(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".zip")) { setError("Le format accepté est ZIP."); event.target.value = ""; return; }
    setBusy(true); setActiveAction("Importation du projet"); setError(""); setNotice("");
    setSelectedFile(file); setAnalysis(null); setApiAnalysis(null); setUpdateResult(null); setChanges(null); setArtifacts({ readme: null, apiDocs: null, pdf: null, architecture: null });
    try {
      const form = new FormData(); form.append("file", file);
      const response = await fetch(`${API}/api/upload-project`, { method: "POST", body: form });
      const data = await parseResponse(response);
      if (!data.project_path) throw new Error("Le serveur n'a pas retourné le chemin du projet.");
      setProjectPath(data.project_path); setNotice(data.message || "Projet importé avec succès.");
    } catch (e) { setError(e.message || "Erreur pendant l'importation."); setSelectedFile(null); }
    finally { setBusy(false); setActiveAction(""); event.target.value = ""; }
  }

  async function runAnalysis() {
    const data = await post("/api/analyze", { project_path: projectPath.trim() }, "Analyse du code");
    if (data) setAnalysis(data);
  }
  async function runApiAnalysis() {
    const data = await post("/api/analyze-apis", { project_path: projectPath.trim() }, "Détection des API");
    if (data) setApiAnalysis(data);
  }
  async function generateReadme() {
    const clean = projectPath.trim().replace(/[\\\\/]+$/, "");
    const data = await post("/api/generate-readme", { project_path: projectPath.trim(), output_path: `${clean}\\\\..\\\\README_GENERATED.md` }, "Génération README");
    if (data) setArtifacts(old => ({ ...old, readme: data }));
  }
  async function generateApiDocs() {
    const data = await post("/api/generate-api-docs", { project_path: projectPath.trim() }, "Génération documentation API");
    if (data) setArtifacts(old => ({ ...old, apiDocs: data }));
  }
  async function generatePdf() {
    const data = await post("/api/generate-pdf-report", { project_path: projectPath.trim() }, "Génération rapport PDF");
    if (data) setArtifacts(old => ({ ...old, pdf: data }));
  }
  async function generateArchitecture() {
    const data = await post("/api/generate-architecture", { project_path: projectPath.trim() }, "Génération de l'architecture");
    if (data) setArtifacts(old => ({ ...old, architecture: data }));
  }
  async function detectProjectChanges() {
    const data = await post("/api/detect-changes", { project_path: projectPath.trim() }, "Détection des modifications");
    if (data) setChanges(data);
  }
  async function autoUpdateDocs() {
    const data = await post("/api/auto-update-docs", { project_path: projectPath.trim() }, "Mise à jour automatique de la documentation");
    if (data) {
      setUpdateResult(data);
      if (data.updated) {
        const paths = data.generated_files || [];
        setArtifacts(old => ({
          ...old,
          readme: paths.some(path => path.endsWith("README_GENERATED.md")) ? { readme_path: paths.find(path => path.endsWith("README_GENERATED.md")) } : old.readme,
          apiDocs: paths.some(path => path.endsWith("API_DOCUMENTATION.md")) ? { documentation_path: paths.find(path => path.endsWith("API_DOCUMENTATION.md")) } : old.apiDocs,
          architecture: paths.some(path => path.endsWith("ARCHITECTURE.md")) ? { documentation_path: paths.find(path => path.endsWith("ARCHITECTURE.md")) } : old.architecture,
          pdf: paths.some(path => path.endsWith("RAPPORT_DOCUGENIUS.pdf")) ? { report_path: paths.find(path => path.endsWith("RAPPORT_DOCUGENIUS.pdf")) } : old.pdf
        }));
      }
    }
  }
  async function explainCodeWithAI() {
    if (!aiCode.trim()) {
      setError("Collez du code à expliquer avant de lancer l'analyse IA.");
      return;
    }

    setBusy(true);
    setActiveAction("Explication du code avec Ollama");
    setError("");
    setNotice("");
    setAiExplanation("");

    try {
      const response = await fetch(`${API}/api/ai/explain-code`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code: aiCode,
          language: aiLanguage
        })
      });

      const data = await parseResponse(response);
      setAiExplanation(data.explanation || "Le modèle n'a retourné aucune explication.");
      setNotice(`Explication générée avec ${data.model || "Ollama"}.`);
    } catch (e) {
      setError(e.message || "Impossible de générer l'explication IA.");
    } finally {
      setBusy(false);
      setActiveAction("");
    }
  }

  async function generateAiDocumentation() {
    const data = await post(
      "/api/ai/generate-documentation",
      {
        project_path: projectPath.trim(),
        max_items: Number(aiDocMaxItems)
      },
      "Génération de la documentation IA"
    );

    if (data) {
      console.log("DOCUGENIUS - R?ponse compl?te :", data);
      console.log("DOCUGENIUS - Statistiques :", data.result);
      setAiDocumentation(data);
    }
  }

  async function downloadFile(endpoint, filename, expectedType) {
    setBusy(true); setActiveAction(`Téléchargement ${filename}`); setError("");
    try {
      const response = await fetch(`${API}${endpoint}`);
      if (!response.ok) await parseResponse(response);
      const blob = await response.blob();
      if (expectedType && blob.type && !blob.type.includes(expectedType)) throw new Error("Format de fichier inattendu.");
      const url = URL.createObjectURL(blob); const a = document.createElement("a");
      a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
      setNotice(`${filename} téléchargé.`);
    } catch (e) { setError(e.message || "Téléchargement impossible."); }
    finally { setBusy(false); setActiveAction(""); }
  }
  function downloadJson() {
    const blob = new Blob([JSON.stringify({ analysis, api_analysis: apiAnalysis, changes, auto_update: updateResult, artifacts }, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob); const a = document.createElement("a");
    a.href = url; a.download = "docugenius-resultats.json"; a.click(); URL.revokeObjectURL(url);
  }

  return <div className="app-shell">
    <style>{aiStyles}</style>
    <div className="ambient ambient-one" /><div className="ambient ambient-two" />
    <header className="topbar">
      <a className="brand" href="#top"><span className="brand-mark"><Icon name="code" /></span><span><strong>DocuGenius<span>AI</span></strong><small>CODE INTELLIGENCE PLATFORM</small></span></a>
      <div className="topbar-right"><span className="topbar-caption">WORKSPACE / DOCUMENTATION</span><span className="connection"><i /> API BACKEND</span></div>
    </header>
    <main id="top" className="main-wrap">
      <section className="hero">
        <div className="hero-copy">
          <div className="eyebrow"><span className="eyebrow-line" /> AUTOMATISATION • ANALYSE • DOCUMENTATION</div>
          <h1>Votre code mérite une<br /><span>documentation claire.</span></h1>
          <p>Analysez vos projets Python, détectez les endpoints API et générez une documentation technique professionnelle en quelques instants.</p>
          <div className="hero-tags"><span><Icon name="spark" /> Analyse intelligente</span><span><Icon name="check" /> Workflow simplifié</span></div>
        </div>
        <div className="hero-visual"><div className="visual-orbit orbit-a" /><div className="visual-orbit orbit-b" /><div className="visual-core"><Icon name="code" /></div><div className="floating-chip chip-top"><i /> PYTHON ANALYSIS</div><div className="floating-chip chip-bottom"><Icon name="file" /> AUTO DOCUMENTATION</div></div>
      </section>

      <section className="workspace-grid">
        <aside className="sidebar panel">
          <div className="panel-kicker">VOTRE ESPACE</div><h2>Projet source</h2><p className="muted">Importez une archive ZIP pour démarrer.</p>
          <label className={`dropzone ${selectedFile ? "has-file" : ""}`}>
            <input type="file" accept=".zip" onChange={uploadProject} disabled={busy} />
            <span className="drop-icon"><Icon name="upload" /></span>
            <strong>{selectedFile ? selectedFile.name : "Importer votre projet"}</strong>
            <span>{selectedFile ? "Archive sélectionnée" : "Cliquez pour parcourir les fichiers"}</span><small>FORMAT ZIP • LIMITE 50 MB</small>
          </label>
          <div className="project-meta"><span className="meta-label">PROJET ACTUEL</span><strong>{projectLabel}</strong><span className="path-text" title={projectPath}>{projectPath || "Aucun chemin défini"}</span></div>
          <label className="field-label" htmlFor="project-path">Chemin du projet</label>
          <input id="project-path" className="path-input" value={projectPath} onChange={e => setProjectPath(e.target.value)} placeholder="Chemin du projet importé" disabled={busy} />
          <div className="sidebar-note"><Icon name="alert" /> Le backend doit fonctionner sur 127.0.0.1:8000.</div>
        </aside>

        <div className="content-column">
          <section className="panel tools-panel">
            <div className="section-top"><div><div className="panel-kicker">CENTRE DE CONTRÔLE</div><h2>Outils de documentation</h2><p className="muted">Choisissez les opérations à effectuer sur votre projet.</p></div><span className="step-count">01 <i>/ 08</i></span></div>
            <div className="tool-grid">
              <button className="tool-card" onClick={runAnalysis} disabled={busy || !hasProject}><span className="tool-icon violet"><Icon name="scan" /></span><span className="tool-number">01</span><strong>Analyser le code</strong><small>Fichiers, fonctions, classes et structure Python.</small><span className="tool-link">Lancer l'analyse <b>↗</b></span></button>
              <button className="tool-card" onClick={runApiAnalysis} disabled={busy || !hasProject}><span className="tool-icon blue"><Icon name="api" /></span><span className="tool-number">02</span><strong>Détecter les API</strong><small>Routes, méthodes HTTP et fonctions associées.</small><span className="tool-link">Détecter les routes <b>↗</b></span></button>
              <button className="tool-card" onClick={generateReadme} disabled={busy || !hasProject}><span className="tool-icon mint"><Icon name="file" /></span><span className="tool-number">03</span><strong>Générer README</strong><small>Une présentation structurée du projet.</small><span className="tool-link">Créer le README <b>↗</b></span></button>
              <button className="tool-card" onClick={generateApiDocs} disabled={busy || !hasProject}><span className="tool-icon amber"><Icon name="code" /></span><span className="tool-number">04</span><strong>Documentation API</strong><small>Un document dédié aux endpoints détectés.</small><span className="tool-link">Documenter les API <b>↗</b></span></button>
              <button className="tool-card tool-card-featured" onClick={generatePdf} disabled={busy || !hasProject}><span className="tool-icon rose"><Icon name="pdf" /></span><span className="tool-number">05</span><strong>Rapport PDF</strong><small>Un rapport technique complet, prêt à consulter.</small><span className="tool-link">Générer le rapport <b>↗</b></span></button>
              <button className="tool-card" onClick={generateArchitecture} disabled={busy || !hasProject}><span className="tool-icon blue"><Icon name="code" /></span><span className="tool-number">06</span><strong>Architecture du projet</strong><small>Composants, modules et dépendances internes.</small><span className="tool-link">Générer l'architecture <b>↗</b></span></button>
              <button className="tool-card" onClick={detectProjectChanges} disabled={busy || !hasProject}><span className="tool-icon violet"><Icon name="scan" /></span><span className="tool-number">07</span><strong>Détecter les modifications</strong><small>Identifier les fichiers ajoutés, modifiés ou supprimés depuis le dernier scan.</small><span className="tool-link">Comparer les versions <b>↗</b></span></button>
              <button className="tool-card tool-card-featured" onClick={autoUpdateDocs} disabled={busy || !hasProject}><span className="tool-icon mint"><Icon name="refresh" /></span><span className="tool-number">08</span><strong>Actualiser la documentation</strong><small>Détecter les changements et régénérer les quatre livrables.</small><span className="tool-link">Actualiser maintenant <b>↗</b></span></button>
            </div>
            {busy && <div className="progress-row"><span className="spinner" /><div><strong>Traitement en cours</strong><small>{activeAction}…</small></div></div>}
            {error && <div className="alert alert-error"><Icon name="alert" />{error}</div>}
            {notice && !error && <div className="alert alert-success"><Icon name="check" />{notice}</div>}
          </section>

          <section className="panel tools-panel ai-assistant-panel">
            <div className="section-top">
              <div>
                <div className="panel-kicker">ASSISTANT INTELLIGENT • OLLAMA</div>
                <h2>Expliquer du code avec l'IA</h2>
                <p className="muted">Collez un extrait de code : Qwen 2.5 génère une documentation technique en français.</p>
              </div>
              <span className="connection"><i /> QWEN 2.5:3B</span>
            </div>

            <div className="ai-input-grid">
              <label className="ai-field">
                <span className="field-label">Langage</span>
                <select
                  className="path-input"
                  value={aiLanguage}
                  onChange={e => setAiLanguage(e.target.value)}
                  disabled={busy}
                >
                  <option value="python">Python</option>
                  <option value="javascript">JavaScript</option>
                  <option value="typescript">TypeScript</option>
                  <option value="java">Java</option>
                  <option value="csharp">C#</option>
                  <option value="php">PHP</option>
                  <option value="sql">SQL</option>
                </select>
              </label>
              <label className="ai-field ai-code-field">
                <span className="field-label">Code source</span>
                <textarea
                  className="ai-code-input"
                  value={aiCode}
                  onChange={e => setAiCode(e.target.value)}
                  placeholder={'def calculate_total(prices):\\n    return sum(prices)'}
                  rows={9}
                  disabled={busy}
                  spellCheck="false"
                />
              </label>
            </div>

            <div className="ai-actions">
              <button
                className="download-btn ai-generate-button"
                onClick={explainCodeWithAI}
                disabled={busy || !aiCode.trim()}
              >
                <Icon name="spark" />
                {busy && activeAction === "Explication du code avec Ollama" ? "Génération..." : "Générer l'explication IA"}
              </button>
              <small>Le code est analysé comme du texte et n'est pas exécuté.</small>
            </div>

            {aiExplanation && (
              <div className="ai-result">
                <div className="routes-heading">
                  <div>
                    <div className="panel-kicker">RÉSULTAT DE L'IA</div>
                    <h3>Documentation générée</h3>
                  </div>
                  <span>Qwen 2.5 • Ollama local</span>
                </div>
                <div className="ai-explanation">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {aiExplanation}
                  </ReactMarkdown>
                </div>
              </div>
            )}
          </section>

          <section className="panel tools-panel ai-assistant-panel">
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

          <section className="panel results-panel">
            <div className="section-top"><div><div className="panel-kicker">VUE D'ENSEMBLE</div><h2>Résultats & livrables</h2><p className="muted">Les résultats de vos opérations apparaîtront ici.</p></div><button className="export-button" onClick={downloadJson} disabled={!analysis && !apiAnalysis && !updateResult && !artifacts.readme && !artifacts.apiDocs && !artifacts.pdf && !artifacts.architecture}><Icon name="download" /> Export JSON</button></div>
            <div className="stats-grid">
              <div className="stat-card"><span>Fichiers analysés</span><strong>{stats.total_files ?? "—"}</strong><small>Projet source</small></div>
              <div className="stat-card"><span>Fichiers réussis</span><strong className="stat-green">{stats.successful_files ?? "—"}</strong><small>Sans erreur d'analyse</small></div>
              <div className="stat-card"><span>Fonctions détectées</span><strong>{stats.total_functions ?? "—"}</strong><small>Code Python</small></div>
              <div className="stat-card"><span>Routes API</span><strong>{totalRoutes || "—"}</strong><small>Endpoints repérés</small></div>
            </div>
            {changes && <div className="routes-section">
              <div className="routes-heading"><div><div className="panel-kicker">SUIVI DES MODIFICATIONS</div><h3>Changements détectés</h3></div><span>{changes.total_changes ?? 0} changement(s)</span></div>
              <div className="stats-grid">
                <div className="stat-card"><span>Ajoutés</span><strong>{changes.added?.length ?? 0}</strong><small>Fichiers Python</small></div>
                <div className="stat-card"><span>Modifiés</span><strong>{changes.modified?.length ?? 0}</strong><small>Fichiers Python</small></div>
                <div className="stat-card"><span>Supprimés</span><strong>{changes.deleted?.length ?? 0}</strong><small>Fichiers Python</small></div>
              </div>
            </div>}
            {updateResult && <div className="routes-section">
              <div className="routes-heading">
                <div><div className="panel-kicker">MISE À JOUR AUTOMATIQUE</div><h3>{updateResult.updated ? "Documentation actualisée" : "Documentation déjà à jour"}</h3></div>
                <span>{updateResult.changes?.total_changes ?? 0} changement(s)</span>
              </div>
              <div className="stats-grid">
                <div className="stat-card"><span>Ajoutés</span><strong>{updateResult.changes?.added?.length ?? 0}</strong><small>Fichiers détectés</small></div>
                <div className="stat-card"><span>Modifiés</span><strong>{updateResult.changes?.modified?.length ?? 0}</strong><small>Fichiers détectés</small></div>
                <div className="stat-card"><span>Supprimés</span><strong>{updateResult.changes?.deleted?.length ?? 0}</strong><small>Fichiers détectés</small></div>
              </div>
              {(updateResult.generated_files || []).length > 0 && <div className="table-wrap">
                <h4>Documents générés</h4>
                <table><tbody>{updateResult.generated_files.map(path => <tr key={path}><td className="route-path">{path}</td><td><span className="generated"><Icon name="check" /> GÉNÉRÉ</span></td></tr>)}</tbody></table>
              </div>}
            </div>}
            <div className="deliverables">
              <div className="deliverable-row"><span className="deliverable-icon mint"><Icon name="file" /></span><div className="deliverable-info"><strong>README_GENERATED.md</strong><small>{artifacts.readme?.readme_path || "En attente de génération"}</small></div>{artifacts.readme ? <button className="download-btn" onClick={() => downloadFile("/api/download-readme", "README_GENERATED.md", "text")} disabled={busy}><Icon name="download" /> Télécharger</button> : <span className="pending">EN ATTENTE</span>}</div>
              <div className="deliverable-row"><span className="deliverable-icon amber"><Icon name="code" /></span><div className="deliverable-info"><strong>API_DOCUMENTATION.md</strong><small>{artifacts.apiDocs?.documentation_path || "En attente de génération"}</small></div>{artifacts.apiDocs ? <span className="generated"><Icon name="check" /> GÉNÉRÉ</span> : <span className="pending">EN ATTENTE</span>}</div>
              <div className="deliverable-row"><span className="deliverable-icon rose"><Icon name="pdf" /></span><div className="deliverable-info"><strong>RAPPORT_DOCUGENIUS.pdf</strong><small>{artifacts.pdf?.report_path || "En attente de génération"}</small></div>{artifacts.pdf ? <button className="download-btn" onClick={() => downloadFile("/api/download-report", "RAPPORT_DOCUGENIUS.pdf", "pdf")} disabled={busy}><Icon name="download" /> Télécharger</button> : <span className="pending">EN ATTENTE</span>}</div>
              <div className="deliverable-row"><span className="deliverable-icon amber"><Icon name="code" /></span><div className="deliverable-info"><strong>ARCHITECTURE.md</strong><small>{artifacts.architecture?.documentation_path || "En attente de génération"}</small></div>{artifacts.architecture ? <span className="generated"><Icon name="check" /> GÉNÉRÉ</span> : <span className="pending">EN ATTENTE</span>}</div>
            </div>
            {routes.length > 0 && <div className="routes-section"><div className="routes-heading"><div><div className="panel-kicker">API SCANNER</div><h3>Endpoints détectés</h3></div><span>{routes.length} routes</span></div><div className="table-wrap"><table><thead><tr><th>MÉTHODE</th><th>CHEMIN</th><th>FONCTION</th><th>LIGNE</th></tr></thead><tbody>{routes.map((r, i) => <tr key={`${r.method}-${r.path}-${i}`}><td><span className={`method method-${String(r.method).toLowerCase()}`}>{r.method}</span></td><td className="route-path">{r.path}</td><td>{r.function}</td><td>{r.line ?? "—"}</td></tr>)}</tbody></table></div></div>}
          </section>
        </div>
      </section>
      <footer className="footer"><span>DOCUGENIUS AI</span><span>Documentation logicielle automatisée</span><span>© 2026</span></footer>
    </main>
  </div>;
}
