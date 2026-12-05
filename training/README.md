# Fine-tuning LoRA, Export GGUF et Modelfile Ollama

> **Architecture IA :** l'entraînement LoRA est réalisé hors-ligne avec **Unsloth** ou **PEFT/TRL**, tandis que **Ollama** exécute le modèle quantifié au format GGUF en inférence locale.

## 1. Pré-requis (environnement GPU)
```bash
pip install -r training/requirements.txt
```

## 2. Vérification sans GPU (dry-run)
```bash
python -m training.train_lora --dry-run
```

## 3. Entraînement LoRA (Unsloth / PEFT)
```bash
python -m training.train_lora --config training/config.yaml
```

## 4. Export GGUF et création du modèle Ollama
```bash
python -m training.export_gguf --config training/config.yaml
ollama create autodoc-coder -f training/Modelfile
```
Ensuite, configurez `LLM_MODEL=autodoc-coder` dans `backend/.env`.
