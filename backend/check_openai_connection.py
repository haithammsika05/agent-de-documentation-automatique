import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    raise ValueError("OPENAI_API_KEY introuvable dans .env")

client = OpenAI(api_key=api_key)

response = client.responses.create(
    model="gpt-5.5",
    input="Explique en une phrase le rôle de DocuGenius AI."
)

print("Connexion OpenAI réussie !")
print(response.output_text)
