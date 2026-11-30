
import httpx

OLLAMA_URL = "http://localhost:11434/api/generate"
MODEL_NAME = "qwen2.5:3b"


async def explain_code(code: str, language: str = "python") -> str:
    prompt = f"""
Tu es un assistant expert en génie logiciel et en documentation technique.

Analyse le code fourni sans l'exécuter.
N'invente pas de comportements qui ne sont pas présents dans le code.
Si une information ne peut pas être déterminée, indique-le clairement.
Distingue les faits vérifiables des hypothèses.

Langage : {language}

Code à analyser :
```{language}
{code}
```

Rédige une documentation en français avec les sections :
1. Rôle général du code
2. Explication du fonctionnement
3. Fonctions, classes et paramètres
4. Valeurs de retour et exceptions éventuelles
5. Exemple d'utilisation, uniquement si pertinent
6. Remarques et limites identifiées
"""

    payload = {
        "model": MODEL_NAME,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.2
        }
    }

    async with httpx.AsyncClient(timeout=180.0) as client:
        response = await client.post(OLLAMA_URL, json=payload)
        response.raise_for_status()
        data = response.json()

    return data.get("response", "").strip()
