import os

from google import genai


def main() -> None:
    model_id = os.environ["GEMINI_MODEL"]

    prompt = """
    Explain the difference between a product defect
    and an automation execution failure in the
    context of regression testing.

    Use no more than 100 words.
    """
    with genai.Client(api_key=os.environ["GEMINI_API_KEY"]) as client:
        response = client.models.generate_content(
            model=model_id,
            contents=prompt,
        )
        print(response.text)


if __name__ == "__main__":
    main()
