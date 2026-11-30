import os

from google import genai

with genai.Client(
    api_key=os.environ["GEMINI_API_KEY"]
) as client:

    for model in client.models.list():
        if "generateContent" in (model.supported_actions or []):
            print(model.name)